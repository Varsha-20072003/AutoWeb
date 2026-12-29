import { createHash, randomUUID } from 'node:crypto';
import { closeSync, existsSync, fsyncSync, mkdirSync, openSync, readFileSync, readdirSync, renameSync, unlinkSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { check } from '../engine/transport.mjs';

function canonical(value) {
  if (typeof value === 'number') {
    check(Number.isFinite(value) && (!Number.isInteger(value) || Number.isSafeInteger(value)),
      'Precision','Use strings for large integers and exact decimals');
  }
  if (Array.isArray(value)) return value.map(canonical);
  if (value && typeof value === 'object') {
    check([Object.prototype,null].includes(Object.getPrototypeOf(value)), 'Checkpoint','Expected plain JSON data');
    return Object.fromEntries(Object.keys(value).sort().map(k=>[k,canonical(value[k])]));
  }
  check(value === null || ['string','boolean','number'].includes(typeof value),'Checkpoint','Expected JSON data');
  return value;
}
const digest = value => createHash('sha256').update(JSON.stringify(canonical(value))).digest('hex');
const load = file => JSON.parse(readFileSync(file,'utf8'));

function save(file, entry) {
  const temp = file + '.' + randomUUID();
  const fd = openSync(temp, 'wx', 0o600);
  try {
    try {
      writeFileSync(fd, JSON.stringify(entry));
      fsyncSync(fd);
    } finally { closeSync(fd); }
    renameSync(temp, file);
  } finally { if (existsSync(temp)) unlinkSync(temp); }
}

function lock(dir) {
  const file = join(dir,'.owner');
  if (existsSync(file)) {
    const pid = Number(readFileSync(file,'ascii'));
    check(Number.isSafeInteger(pid) && pid>0,'Checkpoint','Invalid checkpoint lock');
    let stale=false;
    try { process.kill(pid,0); } catch (e) { stale = e.code === 'ESRCH'; }
    check(stale,'Checkpoint','Another process owns this batch');
    unlinkSync(file);
  }
  writeFileSync(file,String(process.pid),{flag:'wx',mode:0o600});
  return () => unlinkSync(file);
}

function metadata(file) {
  const meta = load(file);
  check(meta.version===2 && meta.mode==='live','Checkpoint',
    'Legacy checkpoint may contain previews. Reconcile prior results before choosing a new directory');
  check(Array.isArray(meta.records) && meta.records.every(t=>/^[a-f0-9]{64}$/.test(t)),
    'Checkpoint','Invalid checkpoint index');
  return meta;
}

// A missing file is not evidence that a write never ran. Pending is an explicit
// on-disk state. Keep the input fingerprint in the batch index for reconciliation.
function missing(meta,token) {
  return meta.readOnly ? {state:'pending'} :
    {state:'started',input:meta.inputs?.[token],history:[],error:'MissingRecord'};
}

export class Journal {
  constructor(items, {checkpoint, key, revision='1', readOnly=false}, preview=false) {
    check(typeof checkpoint === 'string' && checkpoint && typeof key === 'string' && key &&
      typeof readOnly === 'boolean' && typeof revision==='string' && revision,
      'Checkpoint','Supply a checkpoint directory, revision and unique key field');
    this.readOnly = readOnly;
    this.preview = preview;
    const dir = resolve(checkpoint);
    const keys = new Set();
    this.pending = [];
    this.results = Array(items.length).fill(null);
    this.entries = items.map(item=>{
      const id = item?.[key];
      check((typeof id === 'string' && id.trim() || Number.isSafeInteger(id)) && !keys.has(id),
        'Checkpoint','Every row needs a unique, nonempty string or integer ID');
      keys.add(id);
      const token = digest(id);
      return {token, file:join(dir,token+'.json'), input:digest(item)};
    });
    if (preview) {
      this.pending = items.map((_,i)=>i);
      return;
    }
    mkdirSync(dir,{recursive:true,mode:0o700});
    this.unlock = lock(dir);
    try {
      const config = join(dir,'batch.json');
      check(existsSync(config) || !readdirSync(dir).some(name=>/^[a-f0-9]{64}\.json$/.test(name)),
        'Checkpoint','Missing batch index. Review existing records before continuing');
      const meta = existsSync(config) ? metadata(config) : {version:2,mode:'live',key,revision,readOnly,records:[]};
      check(meta.key===key && meta.revision===revision && meta.readOnly===readOnly,
        'Checkpoint','Batch settings changed. Review the previous batch first');
      const known=new Set(meta.records);
      meta.inputs ??= {};
      const fresh=[];
      this.entries.forEach(({file,input,token},index)=>{
        const exists=existsSync(file);
        const previous=exists ? load(file) : known.has(token) ? missing(meta,token) : null;
        if (previous) {
          check((previous.input===input || (!exists && !previous.input)) &&
            (!meta.inputs[token] || meta.inputs[token]===input),
            'Checkpoint','Input changed for a saved ID. Review the record before continuing');
          if (previous.state==='done') this.results[index]={ok:true,value:previous.value,resumed:true};
          else if (!readOnly && !['prevented','pending'].includes(previous.state)) {
            this.results[index]={ok:false,error:'ReviewRequired',previous:previous.error ?? 'Interrupted'};
          }
        } else if (!readOnly) fresh.push({file,input});
        meta.inputs[token]=input;
        known.add(token);
        if (!this.results[index]) this.pending.push(index);
      });
      meta.records=[...known];
      // The index is durable before any job may start. Failure to write a pending
      // marker leaves the record under review, never eligible for a silent replay.
      save(config,meta);
      for (const {file,input} of fresh) {
        writeFileSync(file,JSON.stringify({input,state:'pending',history:[]}),{flag:'wx',mode:0o600});
      }
    } catch (error) { this.close(); throw error; }
  }

  begin(index) {
    if (this.preview) return;
    const entry = this.entries[index];
    const {file,input} = entry;
    const prior = existsSync(file) ? load(file) : null;
    check(!entry.started && !this.results[index] && (this.readOnly ||
      prior?.input===input && ['pending','prevented'].includes(prior.state)),
      'Checkpoint','Missing record or already claimed');
    entry.history = prior?.history ?? [];
    const started = {input,state:'started',history:entry.history};
    if (prior) save(file,started);
    else {
      const fd = openSync(file,'wx',0o600);
      try { writeFileSync(fd,JSON.stringify(started)); fsyncSync(fd); }
      finally { closeSync(fd); }
    }
    entry.started = true;
  }

  finish(index, result) {
    const {file,input,history,started} = this.entries[index];
    if (started) {
      const entry = result.ok ? {state:'done',value:canonical(result.value ?? null)} :
        {state:'failed',error:result.error};
      save(file,{input,history,...entry});
    }
    this.results[index] = result;
  }

  close() { this.unlock?.(); this.unlock = undefined; }
}

// Offline review uses opaque IDs. Never execute a job while reconciling it.
export function recovery(checkpoint, decision) {
  const dir = resolve(checkpoint);
  const unlock = lock(dir);
  try {
    const meta = metadata(join(dir,'batch.json'));
    const counts = {pending:0,confirmed:0,review:0,retryable:0};
    const records = [];
    const target = decision ? digest(decision.id) : null;
    const lookup=decision && Object.keys(decision).length===1 && Object.hasOwn(decision,'id');
    if (decision) check(meta.records.includes(target),'Review','Unknown record ID');
    if (decision && !lookup) {
      check(['confirmed','prevented'].includes(decision.outcome) &&
        typeof decision.receipt==='string' && decision.receipt.trim() && decision.receipt.length<=128,
        'Review','Supply a known ID, confirmed or prevented, and a short reference');
    }
    for (const token of meta.records) {
      check(/^[a-f0-9]{64}$/.test(token),'Checkpoint','Invalid checkpoint reference');
      const file = join(dir,token+'.json');
      const entry = existsSync(file) ? load(file) : missing(meta,token);
      if (target===token && !lookup) {
        check(['started','failed'].includes(entry.state),'Review','Only uncertain or failed records can be reconciled');
        check(entry.input,'Review','Reopen the original batch before reconciling a missing legacy record');
        entry.history.push({outcome:decision.outcome,receipt:decision.receipt,at:new Date().toISOString()});
        entry.state = decision.outcome==='confirmed' ? 'done' : 'prevented';
        if (entry.state==='done') entry.value=canonical(decision.value ?? null);
        save(file,entry);
      }
      const status = entry.state==='done' ? 'confirmed' : entry.state==='pending' ? 'pending' :
        entry.state==='prevented' || meta.readOnly ? 'retryable' : 'review';
      counts[status]++;
      if (!lookup || target===token) records.push({token,status});
    }
    return {revision:meta.revision,counts,records};
  } finally { unlock(); }
}

export async function batch(browser, items, job, options) {
  const journal = new Journal(items, options, browser.policy.dryRun);
  try {
    await browser.run(journal.pending, async (page,index,_,signal)=>{
      journal.begin(index);
      return job(page,items[index],index,signal);
    }, {...options,onResult:(n,result)=>journal.finish(journal.pending[n],result)});
    return journal.results;
  } finally { journal.close(); }
}

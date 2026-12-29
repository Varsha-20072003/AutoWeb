import { createHash, randomUUID } from 'node:crypto';
import { closeSync, existsSync, fsyncSync, mkdirSync, openSync, readFileSync, renameSync, unlinkSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { check } from '../engine/transport.mjs';

function digest(value) {
  return createHash('sha256').update(JSON.stringify(value)).digest('hex');
}

function save(file, entry) {
  const temp = file + '.' + randomUUID();
  const fd = openSync(temp, 'wx', 0o600);
  try {
    writeFileSync(fd, JSON.stringify(entry));
    fsyncSync(fd);
  } finally { closeSync(fd); }
  renameSync(temp, file);
}

// One directory per workflow. Only an explicit read-only declaration allows replay.
export class Journal {
  constructor(items, {checkpoint, key, revision='1', readOnly=false}) {
    check(typeof checkpoint === 'string' && checkpoint && typeof key === 'string' && key &&
      typeof readOnly === 'boolean', 'Checkpoint', 'Supply a checkpoint directory and unique key field');
    this.readOnly = readOnly;
    this.dir = resolve(checkpoint);
    mkdirSync(this.dir, {recursive:true, mode:0o700});
    this.lock = join(this.dir, '.owner');
    if (existsSync(this.lock)) {
      const pid = Number(readFileSync(this.lock, 'ascii'));
      check(Number.isSafeInteger(pid) && pid > 0, 'Checkpoint', 'Invalid checkpoint lock');
      let stale = false;
      try { process.kill(pid,0); } catch (err) { stale = err.code === 'ESRCH'; }
      check(stale, 'Checkpoint', 'Another process owns this batch');
      unlinkSync(this.lock);
    }
    writeFileSync(this.lock, String(process.pid), {flag:'wx',mode:0o600});
    try {
      const config = join(this.dir,'batch.json');
      const meta = {version:1,key,revision,readOnly};
      if (existsSync(config)) {
        check(readFileSync(config,'utf8') === JSON.stringify(meta),'Checkpoint','Batch settings changed. Choose a new directory');
      } else save(config,meta);
      const keys = new Set();
      this.pending = [];
      this.results = Array(items.length).fill(null);
      this.entries = items.map((item,index) => {
        const id = item?.[key];
        check((typeof id === 'string' && id || Number.isSafeInteger(id)) && !keys.has(id),
          'Checkpoint','Every row needs a unique, nonempty string or integer ID');
        keys.add(id);
        const file = join(this.dir,digest(id)+'.json');
        const input = digest(item);
        if (existsSync(file)) {
          const previous = JSON.parse(readFileSync(file,'utf8'));
          check(previous.input === input,'Checkpoint','Input changed for a saved ID. Review the record before continuing');
          if (previous.state === 'done') {
            this.results[index] = {ok:true,value:previous.value,resumed:true};
          } else if (!readOnly) {
            this.results[index] = {ok:false,error:'ReviewRequired',previous:previous.error ?? 'Interrupted'};
          }
        }
        if (!this.results[index]) this.pending.push(index);
        return {file,input};
      });
    } catch (error) {
      this.close();
      throw error;
    }
  }

  begin(index) {
    const {file,input} = this.entries[index];
    const started = {input,state:'started'};
    if (this.readOnly) save(file,started);
    else {
      // An exclusive claim also prevents duplicate writes across racing restarts.
      const fd = openSync(file, 'wx', 0o600);
      try { writeFileSync(fd,JSON.stringify(started)); fsyncSync(fd); }
      finally { closeSync(fd); }
    }
  }

  finish(index, result) {
    const {file,input} = this.entries[index];
    save(file, result.ok ? {input,state:'done',value:result.value} : {input,state:'failed',error:result.error});
    this.results[index] = result;
  }

  close() {
    if (this.lock) unlinkSync(this.lock);
    this.lock = null;
  }
}

export async function batch(browser, items, job, options) {
  const journal = new Journal(items, options);
  try {
    const outcomes = await browser.run(journal.pending, async (page, index, _, signal) => {
      journal.begin(index);
      return job(page, items[index], index, signal);
    }, {...options, onResult:(n,result) => journal.finish(journal.pending[n], result)});
    check(outcomes.length === journal.pending.length, 'Checkpoint','Incomplete batch');
    return journal.results;
  } finally { journal.close(); }
}

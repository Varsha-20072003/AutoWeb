import { createReadStream } from 'node:fs';
import { open, readFile, rename, unlink } from 'node:fs/promises';
import { randomUUID } from 'node:crypto';
import { createInterface } from 'node:readline';
import { check } from '../engine/transport.mjs';

function precise(_key,value) {
  if (typeof value==='number')
    check(Number.isFinite(value) && (!Number.isInteger(value) || Number.isSafeInteger(value)),
      'Precision','Use strings for large integers and exact decimals');
  return value;
}

function jsonValue(key,value) {
  check(!['undefined','function','symbol','bigint'].includes(typeof value),
    'Data','Expected a JSON value. Use null for an empty field');
  if (value && typeof value==='object') {
    check(Array.isArray(value) || [Object.prototype,null].includes(Object.getPrototypeOf(value)),
      'Data','Expected a plain JSON object or array');
  }
  return precise(key,value);
}

async function sheet(path, options) {
  const { execFile } = await import('node:child_process');
  const { fileURLToPath } = await import('node:url');
  const script = fileURLToPath(new URL('./sheets.py',import.meta.url));
  const input = JSON.stringify({path,...options},jsonValue);
  const python = process.env.AUTOWEB_PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
  return new Promise((resolve,reject) => {
    const child = execFile(python, [script],
      { windowsHide:true, maxBuffer:64*1024*1024 }, (error, output) => {
        if (error) return reject(error);
        try { resolve(output ? JSON.parse(output,precise) : undefined); } catch (e) { reject(e); }
      });
    child.stdin.on('error', reject);
    child.stdin.end(input);
  });
}

export const writeWorkbook = (path,sheets) => sheet(path,{sheets});

function names(fields) {
  check(fields.length && fields.every(f=>typeof f==='string' && f.trim()) &&
    new Set(fields).size===fields.length,'Data','Expected unique, nonempty column names');
}

export function mapper(columns,required=[]) {
  check(Array.isArray(required),'Options','Supply required column names as an array');
  if (required.length) names(required);
  if (columns!=null) {
    check(typeof columns==='object' && !Array.isArray(columns),'Options','Supply a column mapping');
    names(Object.keys(columns));
    names(Object.values(columns));
  }
  return row=>{
    check(row && typeof row==='object' && !Array.isArray(row),'Data','Expected a record');
    const missing=required.filter(k=>!Object.hasOwn(row,k) || !String(row[k] ?? '').trim()).length;
    if (!columns) return {row,missing};
    const pairs=Object.entries(columns).map(([k,name])=>{
      check(Object.hasOwn(row,k),'Data','Missing mapped column');
      return [name,row[k]];
    });
    return {row:Object.fromEntries(pairs),missing};
  };
}

async function* csvRows(input) {
  let row=[], field='', state='start', cr=false, first=true;
  for await (const chunk of input) {
    for (const c of chunk) {
      if (first) {
        first=false;
        if (c==='\ufeff') continue;
      }
      const skip=cr && c==='\n';
      cr=false;
      if (skip) continue;
      if (state==='quoted') {
        if (c==='"') state='end';
        else field+=c;
      } else if (c==='"' && (state==='start' || state==='end')) {
        if (state==='end') field+='"';
        state='quoted';
      } else if (c===',' || c==='\n' || c==='\r') {
        if (row.length || state!=='start' || c===',') row.push(field);
        field='';
        state='start';
        if (c!==',') {
          cr=c==='\r';
          if (row.length) yield row;
          row=[];
        }
      } else {
        check(c!=='"' && state!=='end','CSV','Invalid CSV quoting');
        field+=c;
        state='text';
      }
    }
  }
  check(state!=='quoted','CSV','Unclosed CSV field');
  if (state!=='start' || row.length) yield [...row,field];
}

export async function* readRows(path) {
  check(/\.(csv|jsonl)$/i.test(path),'Options','Streaming requires CSV or JSONL');
  const input=createReadStream(path,{encoding:'utf8'});
  try {
    if (/\.csv$/i.test(path)) {
      let fields;
      for await (const row of csvRows(input)) {
        if (!fields) { names(row); fields=row; continue; }
        check(row.length===fields.length,'CSV','Invalid table width');
        yield Object.fromEntries(fields.map((f,i)=>[f,row[i]]));
      }
    } else {
      const lines=createInterface({input,crlfDelay:Infinity});
      for await (const line of lines) {
        if (!line.trim()) continue;
        const row=JSON.parse(line.replace(/^\ufeff/,''),precise);
        check(row && typeof row==='object' && !Array.isArray(row),'Data','Expected a JSON object per line');
        yield row;
      }
    }
  } finally { input.destroy(); }
}

export async function readData(path,{sheet:name}={}) {
  check(name==null || /\.xlsx$/i.test(path),'Options','Only workbooks support named sheets');
  if (/\.(xlsx|sqlite3?)$/i.test(path)) return sheet(path,{sheet:name ?? null});
  if (/\.(csv|jsonl)$/i.test(path)) {
    const rows=[];
    for await (const row of readRows(path)) rows.push(row);
    return rows;
  }
  return JSON.parse((await readFile(path,'utf8')).replace(/^\ufeff/,''),precise);
}

async function atomic(path,fn) {
  const temp=path+'.'+randomUUID()+'.tmp';
  const file=await open(temp,'wx',0o600);
  try {
    let result;
    try {
      result=await fn(file);
      await file.sync();
    } finally { await file.close(); }
    await rename(temp,path);
    return result;
  } catch (error) {
    await unlink(temp).catch(()=>{});
    throw error;
  }
}

export async function writeRows(path, rows, {columns,required,key,expectedRows,safeCsv=false}={}) {
  check(/\.(csv|jsonl)$/i.test(path),'Options','Streaming requires CSV or JSONL');
  check(expectedRows==null || Number.isSafeInteger(expectedRows) && expectedRows>=0,'Options','Invalid expected row count');
  const csv=/\.csv$/i.test(path), seen=new Set(), project=mapper(columns,required);
  const protect=s=>safeCsv && typeof s==='string' && /^\s*[=+\-@]/.test(s) ? "'"+s : s;
  const line=values=>values.map(v=>{
    check(v===null || ['string','number','boolean'].includes(typeof v),'Data','Expected a scalar CSV field');
    return '"'+String(precise(null,v) ?? '').replaceAll('"','""')+'"';
  }).join(',')+'\r\n';
  return atomic(path,async file=>{
    let count=0,fields,buffer='';
    for await (const record of rows) {
      const {row,missing}=project(record);
      check(!missing,'Data','Required value missing');
      if (key!=null) {
        const id=record[key];
        check(Object.hasOwn(record,key) && (typeof id==='string' && id.trim() || Number.isSafeInteger(id)) &&
          !seen.has(id),'Data','Missing, invalid or duplicate ID');
        seen.add(id);
      }
      if (csv) {
        if (!fields) {
          fields=Object.keys(row);
          names(fields);
          const headers=fields.map(protect);
          names(headers);
          buffer+=line(headers);
        }
        check(Object.keys(row).length===fields.length && fields.every(k=>Object.hasOwn(row,k)),'CSV','Column mismatch');
        buffer+=line(fields.map(k=>protect(row[k])));
      } else buffer+=JSON.stringify(row,jsonValue)+'\n';
      count++;
      if (buffer.length>=65536) { await file.writeFile(buffer); buffer=''; }
    }
    check(expectedRows==null || expectedRows===count,'Incomplete','Unexpected row count');
    if (buffer) await file.writeFile(buffer);
    return count;
  });
}

export async function writeData(path, data, options) {
  if (/\.(xlsx|sqlite3?)$/i.test(path)) return sheet(path,{data});
  if (/\.jsonl$/i.test(path)) return writeRows(path,data,options);
  if (/\.csv$/i.test(path)) {
    const fields=[...new Set(data.flatMap(Object.keys))];
    function* expanded() {
      for (const row of data) yield Object.fromEntries(fields.map(f=>[f,Object.hasOwn(row,f)?row[f]:null]));
    }
    return writeRows(path,expanded(),options);
  }
  return atomic(path,file=>file.writeFile(JSON.stringify(data,jsonValue,2)));
}

export async function collect(table, { next, limit = 20, timeout, checkpoint,approval } = {}) {
  check(Number.isInteger(limit) && limit > 0, 'Options', 'Supply a positive page limit');
  const rows = [];
  for (let i = 0; i < limit; i++) {
    const batch = await table.rows();
    rows.push(...batch);
    if (checkpoint) await writeData(checkpoint, rows);
    if (i + 1 === limit || !next || table.page.browser.policy.dryRun || !await next.read('canAdvance')) break;
    await next.click({approval});
    await table.page.until(async () => JSON.stringify(await table.rows()) !== JSON.stringify(batch), timeout);
  }
  return rows;
}

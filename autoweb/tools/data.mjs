import { readFile, writeFile, rename } from 'node:fs/promises';
import { randomUUID } from 'node:crypto';
import { check } from '../engine/transport.mjs';

async function sheet(path, data) {
  const { execFile } = await import('node:child_process');
  const { fileURLToPath } = await import('node:url');
  const script = fileURLToPath(new URL('./sheets.py',import.meta.url));
  const input = JSON.stringify({path,data});
  return new Promise((resolve,reject) => {
    const child = execFile(process.platform === 'win32' ? 'python' : 'python3', [script],
      { windowsHide:true, maxBuffer:64*1024*1024 }, (error, output) => {
        if (error) return reject(error);
        try { resolve(output ? JSON.parse(output) : undefined); } catch (e) { reject(e); }
      });
    child.stdin.on('error', reject);
    child.stdin.end(input);
  });
}

export async function readData(path) {
  if (/\.(xlsx|sqlite3?)$/i.test(path)) return sheet(path);
  const text = (await readFile(path, 'utf8')).replace(/^\uFEFF/, '');
  if (!path.endsWith('.csv')) return JSON.parse(text);
  const rows = [];
  let row = [], field = '', quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (c === '"') {
      if (quoted && text[i+1] === '"') { field += '"'; i++; }
      else quoted = !quoted;
    } else if (!quoted && (c === ',' || c === '\n' || c === '\r')) {
      row.push(field);
      field = '';
      if (c !== ',') {
        if (c === '\r' && text[i+1] === '\n') i++;
        rows.push(row);
        row = [];
      }
    } else field += c;
  }
  check(!quoted, 'CSV', 'Unclosed CSV field');
  if (field || row.length || text.endsWith('"')) rows.push([...row, field]);
  const headers = rows.shift() ?? [];
  check(new Set(headers).size === headers.length && rows.every(r => r.length === headers.length), 'CSV', 'Invalid table');
  return rows.map(r => Object.fromEntries(headers.map((h,i) => [h, r[i]])));
}

export async function writeData(path, data) {
  if (/\.(xlsx|sqlite3?)$/i.test(path)) return sheet(path, data);
  let text = JSON.stringify(data, null, 2);
  if (path.endsWith('.csv')) {
    const fields = [...new Set(data.flatMap(Object.keys))];
    const quote = s => '"' + String(s ?? '').replaceAll('"', '""') + '"';
    text = [fields, ...data.map(row => fields.map(f => row[f]))].map(r => r.map(quote).join(',')).join('\r\n');
  }
  const temp = path + '.' + randomUUID() + '.tmp';
  await writeFile(temp, text, { flag: 'wx', mode: 0o600 });
  await rename(temp, path);
}

export async function collect(table, { next, limit = 20, timeout, checkpoint } = {}) {
  check(Number.isInteger(limit) && limit > 0, 'Options', 'Supply a positive page limit');
  const rows = [];
  for (let i = 0; i < limit; i++) {
    const batch = await table.rows();
    rows.push(...batch);
    if (checkpoint) await writeData(checkpoint, rows);
    if (i + 1 === limit || !next || !await next.count() || await next.attribute('disabled') !== null) break;
    await next.click();
    await table.page.until(async () => JSON.stringify(await table.rows()) !== JSON.stringify(batch), timeout);
  }
  return rows;
}

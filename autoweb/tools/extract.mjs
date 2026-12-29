import { mapper } from './data.mjs';
import { pause } from '../engine/operation.mjs';
import { check } from '../engine/transport.mjs';

function readFields(fields, selector, origin) {
  if (location.origin !== origin) return {error:'Origin changed during extraction'};
  function one(root, specs) {
    return Object.fromEntries(Object.entries(specs).map(([name, field]) => {
      const rule = typeof field === 'string' ? {css:field} : field;
      const nodes = [...root.querySelectorAll(rule.css)];
      function read(node) {
        if (rule.fields) return one(node, rule.fields);
        if (rule.attr) return node.getAttribute(rule.attr);
        return (node.innerText ?? node.textContent).trim();
      }
      return [name, rule.all ? nodes.map(read) : nodes.length ? read(nodes[0]) : null];
    }));
  }
  return { value: selector ? [...document.querySelectorAll(selector)].map(n=>one(n,fields)) : one(document,fields) };
}

export async function extract(page, fields, root) {
  if (root) await page.until(async () => (await page.locator(root).count()) > 0);
  const result = await page.evaluate(readFields, [fields, root, await page.origin()]);
  check(!result.error, 'Origin', result.error);
  return result.value;
}

// Expand each spanning cell into the logical grid before combining header levels.
function grid(selector, origin) {
  if (location.origin !== origin) return {error:'Page changed origin'};
  const visible = el => el.checkVisibility({visibilityProperty:true, opacityProperty:true});
  const candidates = [...document.querySelectorAll(selector || 'table,[role=table],[role=grid]')].filter(visible);
  if (!candidates.length) return {wait:true};
  if (candidates.length !== 1) return {error:'Expected one visible table or grid. Supply a unique table selector'};
  const el = candidates[0];
  const rows = el.rows ? [...el.rows] : [...el.querySelectorAll('[role=row]')];
  const matrix = [];
  let depth = 0;
  for (let i=0; i<rows.length; i++) {
    const row = rows[i];
    const cells = row.cells ? [...row.cells] : [...row.querySelectorAll('[role=columnheader],[role=gridcell],[role=cell],[role=rowheader]')];
    if (i === depth && (row.closest('thead') || (cells.length && cells.every(c=>c.matches('th,[role=columnheader]'))))) depth++;
    const line = matrix[i] ??= [];
    let col = 0;
    for (const cell of cells) {
      while (line[col] !== undefined) col++;
      const value = cell.innerText.trim();
      const width = cell.colSpan || 1;
      const height = cell.rowSpan === 0 ? rows.length - i : cell.rowSpan || 1;
      if (col + width > 4096 || width * height > 100000) return {error:'Unsupported cell span'};
      for (let y=i; y<Math.min(rows.length,i+height); y++) {
        matrix[y] ??= [];
        for (let x=col; x<col+width; x++) matrix[y][x] = value;
      }
      col += width;
    }
  }
  if (!matrix.length) return {value:[]};
  const headers = Array.from({length:matrix[0].length}, (_,i) =>
    [...new Set(matrix.slice(0, depth).map(row=>row[i]).filter(Boolean))].join(' / ') || 'column'+(i+1));
  if (headers.length !== new Set(headers).size || matrix.some(row=>row.length !== headers.length))
    return {error:'Expected unique headers and consistent row widths'};
  return {value:matrix.slice(depth).map(row=>Object.fromEntries(headers.map((h,i)=>[h,row[i]])))};
}

function advance(selector) {
  const el = selector === true ? document.scrollingElement : document.querySelector(selector);
  if (!el) return null;
  el.scrollBy({top:Math.max(1,Math.floor(el.clientHeight * 0.8)),behavior:'instant'});
  return {top:el.scrollTop, end:el.scrollTop+el.clientHeight>=el.scrollHeight-1};
}

export async function harvest(page, {table, root, fields, next, scroll, key, limit=20, settle=350,
  expectedRows, columns, required, report=false, validate=false, approval} = {}) {
  check(Number.isInteger(limit) && limit>0 && limit<=10000 && settle>0 && settle<=60000,
    'Options','Choose a positive page limit and settling time');
  check(!(next && scroll) && (!fields || root), 'Options','Choose next or scroll. Supply root for field extraction');
  check(expectedRows==null || Number.isSafeInteger(expectedRows) && expectedRows>=0,'Options','Invalid expected count');
  const project=mapper(columns,required);
  const origin = await page.origin();

  async function snapshot() {
    if (fields) return extract(page, fields, root);
    let result;
    await page.until(async()=>{
      result = await page.evaluate(grid, [table, origin]);
      return !result.wait;
    });
    check(!result.error, 'Table', result.error);
    return result.value;
  }
  const records = new Map();
  const summary = {pages:0,sourceRows:0,collected:0,duplicates:0,conflicts:0,missing:0,stop:'end',complete:false};
  let batch = await snapshot();
  for (let i=0; i<limit; i++) {
    summary.pages++;
    summary.sourceRows+=batch.length;
    for (const source of batch) {
      const id=key ? source[key] : source;
      check(!key || Object.hasOwn(source,key) &&
        (typeof id==='string' && id.trim() || Number.isSafeInteger(id)), 'Table','Missing or invalid unique key');
      const {row,missing}=project(source);
      summary.missing+=missing;
      const token=JSON.stringify(id);
      if (records.has(token)) {
        summary.duplicates++;
        if (JSON.stringify(records.get(token))!==JSON.stringify(row)) summary.conflicts++;
      } else records.set(token,row);
    }
    if (!next && !scroll) break;
    const button = next && page.locator(next);
    if (button && (!await button.count() || await button.attribute('disabled') !== null ||
        await button.attribute('aria-disabled') === 'true')) break;
    if (page.browser.policy.dryRun) { summary.stop='preview'; break; }
    if (i+1 === limit) { summary.stop='limit'; break; }
    const last = JSON.stringify(batch);
    check(await page.origin() === origin, 'Origin','Page changed during extraction');
    if (next) {
      await button.click({approval});
      try {
        await page.until(async () => {
          batch = await snapshot();
          return batch.length && JSON.stringify(batch) !== last;
        });
      } catch (error) {
        if (error.code!=='Timeout' || !report || validate || expectedRows!=null) throw error;
        summary.stop='timeout';
        break;
      }
    } else {
      const position = await page.evaluate(advance,[scroll]);
      check(position, 'Table','Scroll container was not found');
      await pause(settle,page.signal);
      batch = await snapshot();
      if (position.end && JSON.stringify(batch) === last) break;
    }
  }
  summary.collected=records.size;
  summary.complete=summary.stop==='end' && !summary.missing && !summary.conflicts &&
    (expectedRows==null || expectedRows===summary.collected);
  check(expectedRows==null || summary.complete,'Incomplete','Unexpected row count, conflicting values or early stop');
  check(!validate || summary.complete && !summary.duplicates,'Incomplete','Incomplete or duplicate records');
  const rows=[...records.values()];
  return report ? {rows,summary} : rows;
}

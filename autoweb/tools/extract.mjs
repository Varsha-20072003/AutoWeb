import { setTimeout as delay } from 'node:timers/promises';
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

export async function harvest(page, {table, root, fields, next, scroll, key, limit=20, settle=350} = {}) {
  check(Number.isInteger(limit) && limit>0 && limit<=10000 && settle>0 && settle<=60000,
    'Options','Choose a positive page limit and settling time');
  check(!(next && scroll) && (!fields || root), 'Options','Choose next or scroll. Supply root for field extraction');
  const origin = await page.origin();
  if (!fields) await page.waitFor(table || 'table,[role=table],[role=grid]');
  async function snapshot() {
    if (fields) return extract(page, fields, root);
    const result = await page.evaluate(grid, [table, origin]);
    check(!result.error, 'Table', result.error);
    return result.value;
  }
  const records = new Map();
  let batch = await snapshot();
  for (let i=0; i<limit; i++) {
    for (const row of batch) {
      check(!key || Object.hasOwn(row,key) && row[key] != null, 'Table','Missing unique key');
      const id = JSON.stringify(key ? row[key] : row);
      if (!records.has(id)) records.set(id,row);
    }
    if (i+1 === limit || page.browser.policy.dryRun) break;
    const last = JSON.stringify(batch);
    if (next) {
      const button = page.locator(next);
      if (!await button.count() || await button.attribute('disabled') !== null || await button.attribute('aria-disabled') === 'true') break;
      await button.click();
      await page.until(async () => {
        batch = await snapshot();
        return batch.length && JSON.stringify(batch) !== last;
      });
    } else if (scroll) {
      check(await page.origin() === origin, 'Origin', 'Page changed during scroll');
      const position = await page.evaluate(advance,[scroll]);
      check(position, 'Table','Scroll container was not found');
      await delay(settle, null, {signal:page.signal});
      batch = await snapshot();
      if (position.end && JSON.stringify(batch) === last) break;
    } else break;
  }
  return [...records.values()];
}

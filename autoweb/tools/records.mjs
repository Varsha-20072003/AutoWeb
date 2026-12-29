import {check} from '../engine/transport.mjs';
import {mapper} from './data.mjs';

function get(row,key) {
  check(row && typeof row==='object' && !Array.isArray(row) && Object.hasOwn(row,key),'Data','Missing source column');
  return row[key];
}

function idOf(row,key) {
  const id=get(row,key);
  check(typeof id==='string' && id.trim() || Number.isSafeInteger(id),'Data','Expected a string or safe integer key');
  return id;
}

function convert(value,op) {
  if (op==='number') {
    check((typeof value==='number' || typeof value==='string' && value.trim()) &&
      Number.isFinite(Number(value)) && Math.abs(Number(value))<=Number.MAX_SAFE_INTEGER,'Data','Invalid or unsafe number');
    return Number(value);
  }
  check(typeof value==='string','Data','Expected text');
  if (op==='trim') return value.trim();
  if (op==='lower') return value.toLowerCase();
  return value.toUpperCase();
}

// One indexed left join. All configuration is data, never executable expressions.
export function prepareRows(rows,{join,where,transform={},columns,required=[],key,expectedRows}={}) {
  check(Array.isArray(rows) && rows.length<=100000,'Data','Supply up to 100000 rows');
  const seen=new Set(),index=new Map(), result=[];
  if (join!=null) {
    check(Array.isArray(join.rows) && join.rows.length<=100000 && typeof join.on==='string' &&
      join.fields && Object.keys(join.fields).length,'Data','Supply lookup rows, a key and a field map');
    for (const row of join.rows) {
      const id=idOf(row,join.right ?? join.on);
      check(!index.has(id),'Data','Lookup key is not unique');
      index.set(id,row);
    }
  }
  const ops=Object.entries(transform);
  check(ops.every(([,v])=>['trim','lower','upper','number'].includes(v)),'Data','Unknown conversion');
  if (where!=null) check(typeof where.column==='string' && Object.hasOwn(where,'equals'),'Data','Supply an equality filter');
  const project=mapper(columns,required);
  for (const source of rows) {
    check(source && typeof source==='object' && !Array.isArray(source),'Data','Expected a record');
    const row={...source};
    if (join!=null) {
      const lookup=index.get(idOf(row,join.on));
      check(lookup || !join.required,'Data','Missing lookup value');
      for (const [from,to] of Object.entries(join.fields)) {
        check(typeof to==='string' && to.trim() && !Object.hasOwn(row,to),'Data','Invalid or duplicate join column');
        Object.defineProperty(row,to,{value:lookup ? get(lookup,from) : null,enumerable:true,writable:true});
      }
    }
    for (const [field,op] of ops) row[field]=convert(get(row,field),op);
    if (where!=null && get(row,where.column)!==where.equals) continue;
    if (key!=null) {
      const id=idOf(row,key);
      check(!seen.has(id),'Data','Duplicate record ID');
      seen.add(id);
    }
    const item=project(row);
    check(!item.missing,'Data','Missing required value');
    result.push(item.row);
  }
  check(expectedRows==null || result.length===expectedRows,'Incomplete','Unexpected result count');
  return result;
}

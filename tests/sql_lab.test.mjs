import test from 'node:test';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { createServer } from 'node:http';
import { readFileSync } from 'node:fs';
import { Browser } from '../autoweb/core.mjs';
import { snapshot,watchLimit } from '../tools/sql_lab_check.mjs';

const spec=JSON.parse(readFileSync(new URL('../tools/sql_lab_controls.json',import.meta.url),'utf8'));
const browser=process.env.AUTOWEB_BROWSER ?? (process.platform==='win32'?'edge':'chromium');
const marker=(result,name)=>result.counts[Object.keys(spec.selectors).indexOf(name)];
const label=(result,name)=>result.labels[Object.keys(spec.labels).indexOf(name)];

test('SQL Lab inspection only reports allowlisted controls on the selected SQL Lab origin',async t=>{
  const server=createServer((req,res)=>{
    res.writeHead(200,{'Content-Type':'text/html; charset=utf-8'});
    res.end(`<!doctype html><title>private-title</title>
      <div class="ace_editor"><textarea class="ace_text-input">private-sql</textarea>
        <div class="ace_marker-layer" aria-hidden="true"><div class="ace_selection">highlight</div></div></div>
      <div class="ace_editor" hidden><textarea class="ace_text-input"></textarea></div>
      <button data-test="run-query" onclick="document.body.remove()">Run</button>
      <button aria-label="New tab">+</button><label>Schema</label>
      <button class="ant-dropdown-trigger">LIMIT: 10</button>
      <a href="/private-file" download>Download to CSV</a>
      <input type="password" hidden value="private-password">
      <table><tr><td><button>Run</button>private-result</td></tr></table>
      <div role="menu" hidden><div role="menuitem">10</div><div role="menuitem">100</div>
      <div role="menuitem">1&nbsp;000</div><div role="menuitem">10 000</div>
      <div role="menuitem">100,000</div><div role="menuitem">1 000 000</div>
      <div role="menuitem">2 000 000</div><div role="menuitem">99999999</div></div>`);
  });
  server.listen(0,'127.0.0.1');
  await once(server,'listening');
  t.after(()=>server.close());
  const origin='http://127.0.0.1:'+server.address().port;
  const app=await Browser.launch({browser,profile:null,headless:true,dryRun:true});
  t.after(()=>app.close());
  const p=await app.newPage();
  await p.send('Network.disable');
  await p.goto(origin+'/login');
  assert.equal(await snapshot(p,origin),null);
  await p.goto(origin+'/sqllab/?secret=private-token');
  assert.equal(await snapshot(p,'https://example.com'),null);
  await p.evaluate(()=>{document.querySelector('input').hidden=false;});
  assert.equal(await snapshot(p,origin),null);
  await p.evaluate(()=>{document.querySelector('input').hidden=true;});
  const before=await p.evaluate(()=>document.body.innerHTML);
  const initial=await snapshot(p,origin);
  assert.equal(marker(initial,'ace'),1);
  assert.equal(marker(initial,'aceInput'),1);
  assert.equal(marker(initial,'aceSelection'),1);
  assert.equal(label(initial,'run'),'button');
  assert.equal(label(initial,'csv'),'link');
  assert.equal(label(initial,'limit'),'button');
  assert.equal(initial.menu,0);
  assert.equal(await p.evaluate(()=>document.body.innerHTML),before);
  await p.evaluate(()=>{setTimeout(()=>document.querySelector('[role=menu]').hidden=false,80);});
  const opened=await watchLimit(p,origin,4000);
  assert.equal(opened.menu,1);
  assert.deepEqual(opened.options,Array(7).fill(true));
  assert.doesNotMatch(JSON.stringify([initial,opened]),/private|http|99999999/);
  await p.evaluate(()=>{
    document.body.innerHTML='<div class="monaco-editor"><textarea class="inputarea"></textarea></div>'+
      '<div class="cm-editor"><div class="cm-content" contenteditable="true">private-text</div></div>'+
      '<button>Run</button><button>Run</button>';
  });
  const other=await snapshot(p,origin);
  assert.equal(marker(other,'monacoInput'),1);
  assert.equal(marker(other,'codeMirror6Input'),1);
  assert.equal(label(other,'run'),'multiple');
});

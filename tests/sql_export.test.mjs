import test from 'node:test';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { createServer } from 'node:http';
import { readFileSync, mkdtempSync, rmSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { Browser } from '../autoweb/core.mjs';
import { runPage } from '../tools/sql_lab.mjs';

const browser=process.env.AUTOWEB_BROWSER ?? (process.platform==='win32'?'edge':'chromium');
const sql="WITH c AS (SELECT 'A; B' AS item)\nSELECT item FROM c";

async function fixture(t) {
  const dir=mkdtempSync(join(tmpdir(),'aw export '));
  const requests=[];
  const server=createServer((req,res)=>{
    if (req.url.includes('/export/')) {
      requests.push(req.url);
      res.writeHead(200,{'Content-Type':'text/csv','Content-Disposition':'attachment; filename=report.csv'});
      res.end('item\r\nA; B\r\n');
    } else {
      res.writeHead(200,{'Content-Type':'text/html'});
      res.end(readFileSync(new URL('site/sqllab.html',import.meta.url)));
    }
  }).listen(0,'127.0.0.1');
  await once(server,'listening');
  const app=await Browser.launch({browser,headless:true,profile:null,downloadDir:dir});
  t.after(async()=>{
    await app.close();
    server.close();
    rmSync(dir,{recursive:true,force:true});
  });
  const page=await app.newPage();
  const job={limit:1000,timeout:3500,sql,yes:true,url:'http://127.0.0.1:'+server.address().port+'/sqllab/'};
  const run=async (mode,extra={},confirm=assert.fail)=>{
    await page.goto(job.url+'?mode='+mode);
    return runPage(page,{...job,...extra},confirm,()=>{});
  };
  const status=async()=>(await page.send('Runtime.evaluate',{returnByValue:true,
    expression:"({job:window.job,original:document.querySelector('#original .ace_editor').textContent})"})).result.value;
  return {page,run,status,requests,target:join(dir,'result.csv')};
}

test('SQL Lab uses a fresh tab, exact selection, LIMIT before and after Run, and fresh CSV',async t=>{
  const {run,status,requests,target}=await fixture(t);
  await run('success');
  const {job,original}=await status();
  assert.equal(original,'existing SQL');
  assert.equal(job.sent,sql);
  assert.equal(job.runs,1);
  assert.equal(job.sentLimit,1000);
  assert.deepEqual(job.changes,[1000,1000]);
  assert.deepEqual(requests,['/api/v1/sqllab/export/fresh/']);
  assert.equal(readFileSync(target,'utf8'),'item\r\nA; B\r\n');
});

test('SQL Lab refuses ambiguous preparation, changed selection and cancelled submissions',async t=>{
  const {page,run,status,requests}=await fixture(t);
  for(const [mode,expected] of [['occupied',/unexpected text/],['missing',/LIMIT/],['partial',/selection/]]) {
    await assert.rejects(run(mode),expected);
    assert.equal((await status()).job.runs,0);
  }
  await run('success',{prepare:true,limit:2000000});
  assert.equal((await status()).job.limit,2000000);
  assert.equal((await status()).job.runs,0);
  await assert.rejects(run('success',{yes:false},async()=>''),/Cancelled/);
  assert.equal((await status()).job.runs,0);
  await assert.rejects(run('success',{yes:false},async()=>{
    await page.send('Runtime.evaluate',{expression:"window.job.selected=''"});
    return 'run';
  }),/selection/);
  assert.equal((await status()).job.runs,0);
  for (const [selector,reason] of [['.limitDropdown',/LIMIT/],['#run',/selection/]]) {
    await assert.rejects(run('success',{yes:false},async()=>{
      await page.evaluate(css=>{document.querySelector(css).textContent=css==='#run'?'Run':'10';},[selector]);
      return 'run';
    }),reason);
    assert.equal((await status()).job.runs,0);
  }
  await assert.rejects(run('success',{origin:'https://other.invalid'}),/site/);
  assert.deepEqual(requests,[]);
});

test('SQL Lab never retries Run or saves stale, mismatched, failed or unexpected exports',async t=>{
  const {run,status,requests,target}=await fixture(t);
  for (const [mode,expected] of [['old',/Existing/],['cross',/link/],['mismatch',/differs/],
    ['error',/query error/],['empty',/No verified CSV/],['wrong',/timed out/i]]) {
    await assert.rejects(run(mode,{timeout:1200}),expected);
    assert.equal((await status()).job.runs,1);
    assert.equal(existsSync(target),false);
  }
  assert.deepEqual(requests,['/api/v1/sqllab/export/other/']);
});

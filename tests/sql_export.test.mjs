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

async function fixture(t,site='sqllab.html') {
  const dir=mkdtempSync(join(tmpdir(),'aw export '));
  const requests=[];
  const server=createServer((req,res)=>{
    if (req.url.includes('/export/')) {
      requests.push(req.url);
      res.writeHead(200,{'Content-Type':'text/csv','Content-Disposition':'attachment; filename=report.csv'});
      res.end('item\r\nA; B\r\n');
    } else {
      res.writeHead(200,{'Content-Type':'text/html'});
      res.end(readFileSync(new URL('site/'+site,import.meta.url)));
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
  const run=async (mode,extra={},confirm=assert.fail,save=assert.fail)=>{
    await page.goto(job.url+'?mode='+mode);
    return runPage(page,{...job,...extra},confirm,()=>{},save);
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

test('SQL Lab distinguishes Ant 5 query headers from close buttons and Settings controls',async t=>{
  const {run,status,requests}=await fixture(t);
  await run('ant5');
  const {job,original}=await status();
  assert.equal(job.adds,1);
  assert.equal(job.sent,sql);
  assert.equal(job.runs,1);
  assert.equal(original,'existing SQL');
  assert.deepEqual(requests,['/api/v1/sqllab/export/fresh/']);
});

test('SQL Lab can prepare through missing old references and manual plus fallback',async t=>{
  const {page,run,status,requests}=await fixture(t);
  for (const mode of ['unlinked','resizing']) {
    await run(mode,{prepare:true});
    const {job}=await status();
    assert.equal(job.adds,1);
    assert.equal(job.unexpected,undefined);
  }
  for (const mode of ['ambiguous','success']) {
    let prompts=0;
    await run(mode,{manual:mode==='success',yes:false,prepare:true},async text=>{
      assert.match(text,/circled \+/);
      assert.equal(++prompts,1);
      assert.equal((await status()).job.adds,undefined);
      await page.evaluate(()=>document.querySelector('#editors .ant-tabs-nav-add').click());
      return '';
    });
    const {job,original}=await status();
    assert.equal(prompts,1);
    assert.equal(original,'existing SQL');
    assert.equal(job.adds,1);
    assert.equal(job.selected,sql);
    assert.equal(job.runs,0);
  }
  await assert.rejects(run('ambiguous'),/interactive mode/);
  assert.equal((await status()).job.adds,undefined);
  assert.deepEqual(requests,[]);
});

test('SQL Lab manual mode rejects a previously listed tab even if its panel just appeared',async t=>{
  const {page,run,status,requests}=await fixture(t);
  let prompts=0;
  await assert.rejects(run('old-tab',{manual:true,yes:false,prepare:true},async text=>{
    assert.match(text,/circled \+/);
    if (++prompts===1) {
      await page.evaluate(()=>document.querySelector('#editors .ant-tabs-nav-add').click());
      return '';
    }
    return 'q';
  }),/Cancelled/);
  const {job}=await status();
  assert.equal(prompts,2);
  assert.equal(job.sql,'SELECT ...');
  assert.equal(job.runs,0);
  assert.deepEqual(requests,[]);
});

const steps=['CREATE TABLE demo.a AS SELECT 1','CREATE TABLE demo.b AS SELECT 2',sql]
  .map((sql,index)=>({sql,number:index+1,kind:index<2?'create':'select'}));

test('SQL script keeps one populated tab, checks fresh stage success and exports only the last SELECT',async t=>{
  const {run,requests,target,page}=await fixture(t,'sql-script.html');
  const stages=[];
  await run('success',{steps},assert.fail,(...args)=>stages.push(args));
  const job=(await page.send('Runtime.evaluate',{expression:'window.job',returnByValue:true})).result.value;
  assert.equal(job.adds,0);
  assert.equal(job.sql,'SELECT old;\n-- original');
  assert.deepEqual(job.runs,steps.map(s=>({sql:s.sql,limit:'1000'})));
  assert.deepEqual(job.changes,[1000,1000,1000,1000]);
  assert.deepEqual(stages,[[1,'pending'],[1,'done'],[2,'pending'],[2,'done']]);
  assert.deepEqual(requests,['/api/v1/sqllab/export/fresh/']);
  assert.ok(existsSync(target));
});

test('SQL script waits for a durable checkpoint, refuses stale results and stops on a failed stage',async t=>{
  const {page,run,requests}=await fixture(t,'sql-script.html');
  for (const [mode,reason] of [['disk',/blocked/],['stale',/fresh success/],['failed',/query error/]]) {
    const events=[];
    await assert.rejects(run(mode,{steps,timeout:1200},assert.fail,(...args)=>{
      events.push(args);
      if (mode==='disk') throw Error('blocked');
    }),reason);
    const job=(await page.send('Runtime.evaluate',{expression:'window.job',returnByValue:true})).result.value;
    assert.equal(job.runs.length,mode==='disk'?0:1);
    assert.equal(job.sql,'SELECT old;\n-- original');
    assert.deepEqual(events,[[1,'pending']]);
    assert.deepEqual(requests,[]);
  }
});

test('export each SELECT uses distinct fresh links, and context mismatches stop before Run',async t=>{
  const {run,requests,target,page}=await fixture(t,'sql-script.html');
  const pair=[{number:1,kind:'select',sql:'SELECT 1'},{number:2,kind:'select',sql:'SELECT 2'}];
  await assert.rejects(run('each',{steps:pair,each:true,context:{database:'missing'}}),/does not match/);
  assert.equal((await page.send('Runtime.evaluate',{expression:'window.job.runs.length'})).result.value,0);
  await assert.rejects(run('switched',{steps:pair,each:true,context:{database:'example'}}),/changed before Run/);
  assert.equal((await page.send('Runtime.evaluate',{expression:'window.job.runs.length'})).result.value,0);
  assert.deepEqual(requests,[]);
  await run('each',{steps:pair,each:true,context:{database:'example'}});
  assert.deepEqual(requests,['/api/v1/sqllab/export/stage1/','/api/v1/sqllab/export/stage2/']);
  for (const n of [1,2]) assert.ok(existsSync(target.replace('result.csv','stage-'+n+'.csv')));
});

test('parallel SELECT groups verify editor, SQL echo, unique CSV, order and restoration',async t=>{
  const {run,page,requests}=await fixture(t,'sql-parallel.html');
  const steps=[1,2,3,4].map(number=>({number,sql:'SELECT '+number,kind:'select',group:number<=3?1:null}));
  await run('ok',{steps,parallel:3,each:true});
  const {result}=await page.send('Runtime.evaluate',{returnByValue:true,expression:
    '({job,sql:[...document.querySelectorAll(".ace_editor")].map(x=>x.env.editor.getValue())})'});
  assert.equal(result.value.job.peak,3);
  assert.deepEqual(result.value.job.starts,['1','2','3','4']);
  assert.equal(result.value.job.ends.at(-1),'4');
  assert.deepEqual(result.value.sql,['original','','']);
  assert.deepEqual(requests,steps.map(s=>'/api/v1/sqllab/export/lane'+s.number+'/'));
  await assert.rejects(run('wrong',{steps,parallel:3,each:true}),/differs/);
  assert.equal(requests.length,4);
});

test('mixed SELECT groups wait for a durable serialized CREATE before the next batch',async t=>{
  const {run,page,requests}=await fixture(t,'sql-parallel.html');
  const steps=[1,2,3,4,5].map(number=>({number,sql:'SELECT '+number,kind:'select',group:number<4?1:null}));
  steps[3]={number:4,sql:'CREATE TABLE example.demo.tmp AS SELECT 4',kind:'create'};
  const journal=[];
  await run('ok',{steps,parallel:3,each:true},assert.fail,async(n,state)=>{
    const {result}=await page.send('Runtime.evaluate',{returnByValue:true,expression:'[job.active,job.starts.length]'});
    assert.deepEqual(result.value,[0,state==='pending'?3:4]);
    journal.push([n,state]);
  });
  assert.deepEqual(journal,[[4,'pending'],[4,'done']]);
  assert.equal(requests.length,4);
});

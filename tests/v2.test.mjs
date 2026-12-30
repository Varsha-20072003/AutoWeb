import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, rmSync } from 'node:fs';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { spawnSync } from 'node:child_process';
import { Browser, generate, readData, writeData } from '../autoweb/index.mjs';
import { Journal } from '../autoweb/tools/checkpoint.mjs';
import { fixture } from './server.mjs';

const browser = process.env.AUTOWEB_BROWSER ?? (process.platform === 'win32' ? 'edge' : 'chromium');

test('AutoWeb v2 workflows',async t=>{
  const dir=mkdtempSync(join(tmpdir(),'aw-suite-'));
  const {url, server}=await fixture();
  t.after(()=>{server.close(); rmSync(dir,{recursive:true,force:true});});
  const b=await Browser.launch({browser,headless:true,profile:null,origins:[url],timeout:5000});
  t.after(()=>b.close());
  const p=await b.newPage();
  await p.goto(url);

  await t.test('find exact, nearby and ambiguous names, suggest fuzzy alternatives',async()=>{
    await p.evaluate(()=>document.body.insertAdjacentHTML('beforeend',
      '<fieldset><legend>Billing</legend><button>Send</button></fieldset><button>Send</button><button hidden>Save</button>'));
    await p.find('save').click();
    await p.find('name here').fill('Grace');
    assert.equal(await p.find('Name').value(),'Grace');
    await assert.rejects(p.find('Send').click(),{code:'Locator'});
    assert.equal(await p.find('Billing send').count(),1);
    assert.equal(await p.find('Sav').count(),0);
    assert.equal((await p.suggest('Sav'))[0].css,'button[data-testid=save]');
  });

  await t.test('record supported interactions, exclude values and private fields, then generate scripts',async()=>{
    await p.goto(url+'/?private=hidden');
    await p.evaluate(()=>document.body.insertAdjacentHTML('afterbegin',
      '<input id="password" type="password"><input data-autoweb-private id="private">'));
    const rec=await b.record(p);
    await p.locator('#password').fill('ignored');
    await p.locator('#private').fill('also-ignored');
    await p.find('Name').fill('Confidential');
    await p.find('Save').click();
    await rec.pause();
    await p.locator('#box').check();
    await rec.resume();
    await p.locator('#color').press('ArrowDown');
    await p.reload();
    await p.locator('#box').check();
    const flow=await rec.stop();
    assert.deepEqual(flow.steps.map(s=>s.action),['fill','click','select','check']);
    assert.doesNotMatch(JSON.stringify(flow),/Confidential|ignored|password|private|hidden|blue/);
    for (const language of ['python','javascript']) {
      const script = generate(flow,language,browser);
      assert.match(script,/AW_field_1/);
      const check = language === 'python' ? spawnSync(process.env.AUTOWEB_PYTHON || (process.platform==='win32'?'python':'python3'),
        ['-c','import sys,ast;ast.parse(sys.stdin.read())'],{input:script}) :
        spawnSync(process.execPath,['--input-type=module','--check'],{input:script});
      assert.equal(check.status,0,check.stderr?.toString());
    }
    assert.throws(()=>generate({...flow,steps:[{action:'bad',css:'input'}]}),{code:'Workflow'});
  });

  await t.test('tables, nested records, pagination, virtual scrolling and deduplication',async()=>{
    await p.goto(url);
    assert.deepEqual(await p.harvest({next:'#next'}),[{Key:'A',Value:'1'},{Key:'A',Value:'2'}]);
    await p.evaluate(()=>document.body.insertAdjacentHTML('beforeend',
      '<article><a href="/docs">Manual</a><span>one</span><span>two</span></article>'+
      '<table id="span"><thead><tr><th rowspan="2">Team</th><th colspan="2">Stock</th></tr>'+
      '<tr><th>In</th><th>Out</th></tr></thead><tr><td>One</td><td>2</td><td>3</td></tr></table>'+
      '<div style="height:50px;overflow:auto" id="scroll"><div style="height:110px"><i>A</i><i>A</i></div></div>'));
    assert.deepEqual(await p.extract({title:'a',link:{css:'a',attr:'href'},list:{css:'span',all:true}},
      {root:'article'}),[{title:'Manual',link:'/docs',list:['one','two']}]);
    assert.deepEqual(await p.harvest({table:'#span'}),[{Team:'One','Stock / In':'2','Stock / Out':'3'}]);
    await p.evaluate(()=>{
      const el=document.querySelector('#scroll');
      el.onscroll=()=>{el.querySelector('i').textContent=el.scrollTop===40?'B':'C';};
    });
    assert.deepEqual(await p.harvest({root:'#scroll i',fields:{id:':scope > span'},limit:1}),[{id:null}]);
    assert.deepEqual(await p.harvest({root:'#scroll div',fields:{id:'i'},scroll:'#scroll',key:'id',settle:180}),
      [{id:'A'},{id:'B'},{id:'C'}]);
  });

  await t.test('durable batch state survives interrupted and completed jobs',async()=>{
    const options={key:'id',checkpoint:join(dir,'state')};
    const rows=[{id:10},{id:11},{id:12}];
    const journal=new Journal(rows,options);
    assert.throws(()=>new Journal(rows,options),{code:'Checkpoint'});
    journal.begin(1);
    journal.close();
    let calls=0;
    const job=async (page,row)=>{calls++; return row.id;};
    const run=await b.batch(rows,job,options);
    assert.equal(run[1].error,'ReviewRequired');
    assert.equal(calls,2);
    const again=await b.batch(rows.toReversed(),job,options);
    assert.deepEqual(again[0],{ok:true,value:12,resumed:true});
    assert.equal(calls,2);
    await assert.rejects(b.batch([{id:10,value:2}],job,options),{code:'Checkpoint'});
    await assert.rejects(b.batch([rows[0],rows[0]],job,options),{code:'Checkpoint'});
    const reads={...options,checkpoint:join(dir,'reads'),readOnly:true};
    await b.batch(rows,async()=>{throw Error('Interrupted');},reads);
    const resumed=await b.batch(rows,job,reads);
    assert.deepEqual(resumed.map(r=>r.value),[10,11,12]);
  });

  await t.test('spreadsheet and database round trips',async()=>{
    const records=[{Name:'A & B',ID:'001',Value:'=2+3'},{Name:'Zoë',ID:'002',Value:'x'}];
    for(const ext of ['xlsx','sqlite']) {
      const path=join(dir,'report.'+ext);
      await writeData(path,records);
      assert.deepEqual(await readData(path),records);
    }
  });
});

import test from 'node:test';
import assert from 'node:assert/strict';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {mkdtempSync,rmSync,writeFileSync,readFileSync,readdirSync} from 'node:fs';
import {once} from 'node:events';
import {Browser,generate,recovery,writeWorkbook,writeRows,readData,readRows,writeData} from '../autoweb/index.mjs';
import {Journal} from '../autoweb/tools/checkpoint.mjs';
import {Session} from '../autoweb/studio/session.mjs';
import {studio} from '../autoweb/studio/server.mjs';
import {fixture} from './server.mjs';

function temp(t) {
  const dir=mkdtempSync(join(tmpdir(),'aw25-'));
  t.after(()=>rmSync(dir,{recursive:true,force:true}));
  return dir;
}

test('1,000-row interrupted ledger, manual review, reordered resume and zero repeated confirmed rows', t=>{
  const checkpoint=temp(t);
  const items=Array.from({length:1000},(_,i)=>({id:'ID'+i,amount:i}));
  const options={checkpoint,key:'id'};
  const completed=new Set();
  const commit=(journal,i,id)=>{
    assert.ok(!completed.has(id));
    completed.add(id);
    journal.finish(i,{ok:true,value:id});
  };
  let journal=new Journal(items,options);
  try {
    assert.throws(()=>recovery(checkpoint),{code:'Checkpoint'});
    for (let i=0;i<501;i++) {
      journal.begin(i);
      if (i<499) commit(journal,i,items[i].id);
      else if (i===499) journal.finish(i,{ok:false,error:'Timeout'});
      else completed.add(items[i].id);
    }
  } finally { journal.close(); }
  assert.deepEqual(recovery(checkpoint).counts,{pending:499,confirmed:499,review:2,retryable:0});
  items.reverse();
  journal=new Journal(items,options);
  try {
    assert.equal(journal.pending.length,499);
    assert.equal(journal.results.filter(r=>r?.error==='ReviewRequired').length,2);
  } finally { journal.close(); }
  assert.throws(()=>recovery(checkpoint,{id:'ID10',outcome:'prevented',receipt:'bad'}),{code:'Review'});
  recovery(checkpoint,{id:'ID500',outcome:'confirmed',receipt:'receipt-500',value:'ID500'});
  recovery(checkpoint,{id:'ID499',outcome:'prevented',receipt:'checked-499'});
  journal=new Journal(items,options);
  try {
    for (const i of journal.pending) {
      journal.begin(i);
      commit(journal,i,items[i].id);
    }
    assert.deepEqual(journal.results.map(r=>r.value),items.map(r=>r.id));
  } finally { journal.close(); }
  assert.equal(completed.size,1000);
  assert.equal(recovery(checkpoint).counts.confirmed,1000);
  assert.throws(()=>new Journal(items,{...options,readOnly:true}),{code:'Checkpoint'});
  const old=temp(t);
  writeFileSync(join(old,'batch.json'),'{"version":1}');
  assert.throws(()=>new Journal(items,{...options,checkpoint:old}),/Legacy/);
});

test('streaming, safe CSV, typed JSONL, workbook names, atomic failures',async t=>{
  const dir=temp(t), csv=join(dir,'rows.CSV'), json=join(dir,'rows.jsonl'), xlsx=join(dir,'book.xlsx');
  async function* rows() {
    for(let i=0;i<5000;i++) yield {id:String(i),note:i===0?' =1':('line\n"'+i+'",✅')};
  }
  assert.equal(await writeRows(csv,rows(),{key:'id',expectedRows:5000,columns:{id:'Item',note:'Text'},safeCsv:true}),5000);
  await writeRows(json,readRows(csv));
  const data=await readData(json);
  assert.equal(data.length,5000);
  assert.equal(data[0].Text,"' =1");
  assert.deepEqual(data.at(-1),{Item:'4999',Text:'line\n"4999",✅'});
  const before=readFileSync(csv);
  await assert.rejects(writeRows(csv,rows(),{expectedRows:4999}),{code:'Incomplete'});
  await assert.rejects(writeRows(csv,[{id:1},{id:1}],{key:'id'}),{code:'Data'});
  await assert.rejects(writeRows(csv,[{id:1}],{required:['note']}),{code:'Data'});
  await assert.rejects(writeRows(csv,[{a:1},{b:2}]),{code:'CSV'});
  await assert.rejects(writeData(csv,[{a:2**53}]),{code:'Precision'});
  assert.deepEqual(readFileSync(csv),before);
  assert.equal(readdirSync(dir).length,2);
  await writeWorkbook(xlsx,{'A & B':data.slice(0,1),Orders:[{ID:'00002'}]});
  assert.deepEqual(await readData(xlsx),data.slice(0,1));
  assert.deepEqual(await readData(xlsx,{sheet:'orders'}),[{ID:'00002'}]);
  await assert.rejects(readData(xlsx,{sheet:'missing'}));
  await assert.rejects(writeWorkbook(xlsx,{'bad?':data}));
  assert.deepEqual(await readData(xlsx),data.slice(0,1));
});

test('2.5 browser checks',async t=>{
  const {url,server}=await fixture();
  t.after(()=>server.close());
  const browser=process.env.AUTOWEB_BROWSER ?? (process.platform==='win32'?'edge':'chromium');
  const b=await Browser.launch({browser,profile:null,headless:true,timeout:3000,
    origins:[url],strict:true,approvals:{[url]:['save','edit','next']}});
  t.after(()=>b.close());
  const page=await b.newPage();
  await t.test('strict action grants, compound waits and uncertain confirmation',async()=>{
    await page.goto(url);
    const go=page.locator('#go');
    await assert.rejects(go.click(),{code:'Approval',outcome:'prevented'});
    await assert.rejects(go.click({approval:'other'}),{code:'Approval',outcome:'prevented'});
    await page.waitUntil({ready:true,stable:90,idle:50,visible:'#late',hidden:'.spinner',enabled:'#go',
      table:{css:'table',rows:1},url});
    await page.label('Name').fill('x',{approval:'edit',expect:{value:{css:'#name',is:'x'}}});
    await page.locator('#box').check({approval:'edit',expect:{checked:{css:'#box',is:true}}});
    await go.click({approval:'save',expect:'Saved'});
    await assert.rejects(go.click({approval:'save',expect:'Saved'}),{code:'Verification',outcome:'prevented'});
    await assert.rejects(go.click({approval:'save',expect:'Never',timeout:450}),{code:'Timeout',outcome:'unknown'});
    await assert.rejects(page.waitUntil({ready:false}),{code:'Options'});
  });
  await t.test('a response before dispatch cannot confirm a click',async()=>{
    await page.goto(url);
    await page.evaluate(()=>{
      box.disabled=true;
      setTimeout(()=>fetch('/api'),40);
      setTimeout(()=>box.disabled=false,260);
    });
    await assert.rejects(page.waitForResponse('/api',{trigger:page.locator('#box'),approval:'save',timeout:850}),
      {code:'Timeout',outcome:'unknown'});
    assert.equal(await page.locator('#box').checked(),true);
  });
  await t.test('abort pending click and refuse hover substitution',async()=>{
    await page.goto(url);
    await page.evaluate(()=>{go.disabled=true;go.onclick=()=>go.textContent='Late';});
    await assert.rejects(page.locator('#go').click({signal:AbortSignal.timeout(120),approval:'save'}),
      {code:'Cancelled',outcome:'prevented'});
    await page.evaluate(()=>{
      go.disabled=false;
      go.onmouseover=()=>{
        const clone=go.cloneNode(true);
        clone.onclick=()=>clone.textContent='Late';
        go.replaceWith(clone);
      };
    });
    await assert.rejects(page.locator('#go').click({approval:'save'}),{code:'Locator',outcome:'prevented'});
    assert.equal(await page.locator('#go').text(),'Save');
    await page.evaluate(()=>{document.querySelector('iframe').style.transform='scale(1.2)';});
    await assert.rejects(page.frame('iframe').locator('button').click({approval:'edit'}),/Transformed/);
  });
  await t.test('quality reports flag caps, missing values, duplicates and incorrect totals',async()=>{
    await page.goto(url);
    const options={table:'#report',next:'#next',approval:'next',report:true};
    const preview=await page.harvest({...options,limit:1});
    assert.equal(preview.summary.stop,'limit');
    assert.equal(preview.summary.complete,false);
    const result=await page.harvest({...options,key:'Key',columns:{Value:'Count'}});
    assert.deepEqual(result.rows,[{Count:'1'}]);
    assert.deepEqual(result.summary,{pages:2,sourceRows:2,duplicates:1,conflicts:1,collected:1,missing:0,complete:false,stop:'end'});
    await assert.rejects(page.harvest({expectedRows:2}),{code:'Incomplete'});
    await assert.rejects(page.harvest({required:['Unknown'],validate:true}),{code:'Incomplete'});
    await page.evaluate(()=>{report.tBodies[0].append(report.rows[1].cloneNode(true));});
    await assert.rejects(page.harvest({validate:true}),{code:'Incomplete'});
  });
  await t.test('Studio review, suggested repair, explicit application and policy-preserving export',async()=>{
    const flow={version:1,url,skipped:1,steps:[{action:'click',css:'#old',approval:'save',expect:'Saved'}]};
    const session=new Session(b,flow);
    await assert.rejects(session.command({command:'run'}),{code:'Review'});
    await session.command({command:'review'});
    await session.command({command:'step'});
    await session.task;
    assert.equal(session.status,'paused');
    await session.command({command:'suggest',index:1,value:'Save'});
    const css=session.repairs[0].css;
    assert.equal(session.steps[1].css,'#old');
    await assert.rejects(session.command({command:'repair',index:1,value:'#box'}),{code:'Locator'});
    await session.command({command:'repair',index:1,value:css});
    for (const lang of ['python','javascript']) {
      const script=generate(session.exportFlow(),lang);
      assert.match(script,/AW_APPROVALS/);
      assert.match(script,/Saved/);
      assert.match(script,/strict/);
    }
    await session.command({command:'run'});
    await session.task;
    assert.equal(session.status,'complete');
    await session.command({command:'stop'});
  });
  await t.test('sensitive screenshots denied and stopped sessions expire',async()=>{
    await page.goto(url);
    await page.evaluate(()=>{document.querySelector('#name').type='password';});
    await assert.rejects(page.capture({format:'png'}),{code:'Capture'});
    const app=await studio(b,{version:1,url,steps:[]},{idleTimeout:120});
    app.session.images.set(0,'private');
    const closed=once(app.server,'close');
    const ref=setTimeout(()=>app.server.close(),2000);
    await closed;
    clearTimeout(ref);
    assert.equal(app.session.status,'stopped');
    assert.equal(app.session.images.size,0);
  });
});

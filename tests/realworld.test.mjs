import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync,writeFileSync,readFileSync,readdirSync,unlinkSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {Browser,recovery,writeRows,writeData} from '../autoweb/index.mjs';
import {Journal} from '../autoweb/tools/checkpoint.mjs';
import {fixture} from './server.mjs';

function temporary(t) {
  const folder=mkdtempSync(join(tmpdir(),'aw reports '));
  t.after(()=>rmSync(folder,{recursive:true,force:true}));
  return folder;
}

test('real browser scenarios',async t=>{
  const {url,server}=await fixture();
  t.after(()=>server.close());
  const dir=temporary(t);
  const browser=process.env.AUTOWEB_BROWSER ?? (process.platform==='win32'?'edge':'chromium');
  const b=await Browser.launch({browser,headless:true,origins:[url],profile:null,downloadDir:dir,timeout:2000});
  t.after(()=>b.close());
  const p=await b.newPage();
  await t.test('SPA routes preserve fragments for reads, waits and history',async()=>{
    await p.goto(url);
    await p.evaluate(()=>{location.hash='/inbox';});
    await p.waitForUrl('#/inbox',{timeout:500});
    assert.equal(await p.url(),url+'/#/inbox');
    await p.evaluate(()=>{location.hash='/detail/42';});
    await p.waitForUrl('#/detail/42',{timeout:500});
    await p.back();
    assert.equal(await p.url(),url+'/#/inbox');
    await p.forward();
    assert.equal(await p.url(),url+'/#/detail/42');
  });
  await t.test('live notification stream does not block idle, real work still does',async()=>{
    await p.goto(url);
    await p.evaluate(()=>new Promise(resolve=>{
      window.stream=new EventSource('/events');
      stream.onmessage=()=>resolve(true);
    }));
    try {
      await p.evaluate(()=>{fetch('/delayed').then(()=>document.body.dataset.loaded='yes');});
      await p.waitUntil({idle:90},{timeout:1200});
      assert.equal(await p.locator('body').attribute('data-loaded'),'yes');
    } finally {await p.evaluate(()=>stream.close());}
  });
  await t.test('busy paginated table never exports a temporary loading row',async()=>{
    await p.goto(url);
    await p.evaluate(()=>{
      next.addEventListener('click',()=>{
        report.setAttribute('aria-busy','true');
        row.textContent='Loading';
        setTimeout(()=>{
          row.textContent='42';
          report.removeAttribute('aria-busy');
        },200);
      });
    });
    const {rows,summary}=await p.harvest({next:'#next',report:true});
    assert.deepEqual(rows.map(r=>r.Value),['1','42']);
    assert.equal(summary.complete,true);
  });
  await t.test('filtered table ignores hidden template rows and a hidden next button',async()=>{
    await p.goto(url);
    await p.evaluate(()=>{
      report.tBodies[0].insertAdjacentHTML('beforeend','<tr hidden><td>Hidden</td><td>42</td></tr>');
      next.hidden=true;
    });
    const {rows,summary}=await p.harvest({next:'#next',report:true});
    assert.deepEqual(rows,[{Key:'A',Value:'1'}]);
    assert.equal(summary.stop,'end');
  });
  await t.test('a disabled parent prevents an action on its child',async()=>{
    await p.goto(url);
    await p.evaluate(()=>{
      document.body.insertAdjacentHTML('afterbegin','<div aria-disabled="true"><button id="post">Post</button></div>');
      post.onclick=()=>post.textContent='Committed';
    });
    await assert.rejects(p.locator('#post').click({timeout:250}),{code:'Timeout',outcome:'prevented'});
    assert.equal(await p.locator('#post').text(),'Post');
    await assert.rejects(p.waitUntil({enabled:'#post'},{timeout:150}),{code:'Timeout'});
  });
  await t.test('an option inside a disabled optgroup cannot be selected',async()=>{
    await p.goto(url);
    await p.evaluate(()=>color.insertAdjacentHTML('beforeend','<optgroup label="Archived" disabled><option>closed</option></optgroup>'));
    await assert.rejects(p.locator('#color').select('closed'),{code:'Locator'});
    assert.equal(await p.locator('#color').value(),'red');
  });
  await t.test('duplicate option values do not silently select the wrong department',async()=>{
    await p.goto(url);
    await p.evaluate(()=>color.insertAdjacentHTML('beforeend','<option value="blue">Another office</option>'));
    await assert.rejects(p.locator('#color').select('blue'),{code:'Locator'});
    assert.equal(await p.locator('#color').value(),'red');
  });
  await t.test('existing download never triggers another report or leaves a temporary copy',async()=>{
    await p.goto(url);
    writeFileSync(join(dir,'daily.txt'),'original');
    await p.evaluate(()=>{document.querySelector('a').onclick=()=>document.body.dataset.called='yes';});
    await assert.rejects(p.download(p.text('Download'),'daily.txt'));
    assert.equal(await p.locator('body').attribute('data-called'),null);
    assert.equal(readFileSync(join(dir,'daily.txt'),'utf8'),'original');
    assert.deepEqual(readdirSync(dir),['daily.txt']);
  });
  await t.test('background and simultaneous clicks reach only the intended tabs',async()=>{
    const front=await b.newPage();
    try {
      await Promise.all([p.goto(url),front.goto(url)]);
      for (const tab of [p,front]) {
        await tab.evaluate(()=>{
          go.textContent='0';
          go.onclick=()=>go.textContent=String(Number(go.textContent)+1);
        });
      }
      await front.activate();
      assert.equal(await p.evaluate(()=>document.hidden),true);
      await p.locator('#go').click();
      await Promise.all([front.locator('#go').click(),p.locator('#go').click()]);
      assert.equal(await front.locator('#go').text(),'1');
      assert.equal(await p.locator('#go').text(),'2');
    } finally {await front.close();}
  });
  await t.test('a queued click cannot fire after cancellation',async()=>{
    await p.goto(url);
    const abort=new AbortController();
    await b.withPointer(async()=>{
      const waiting=p.locator('#box').click({signal:abort.signal});
      await new Promise(resolve=>setTimeout(resolve,100));
      abort.abort();
      await assert.rejects(waiting,{code:'Cancelled',outcome:'prevented'});
    });
    await p.locator('#go').click();
    assert.equal(await p.locator('#box').checked(),false);
  });
  await t.test('concurrent tabs cannot request two downloads to the same path',async()=>{
    const second=await b.newPage();
    try {
      await Promise.all([p.goto(url),second.goto(url)]);
      for (const tab of [p,second]) {
        await tab.evaluate(()=>{document.querySelector('a').onclick=()=>document.body.dataset.called='yes';});
      }
      const results=await Promise.allSettled([p,second].map(tab=>tab.download(tab.text('Download'),'new.txt')));
      assert.equal(results.filter(r=>r.status==='fulfilled').length,1);
      const calls=await Promise.all([p,second].map(tab=>tab.locator('body').attribute('data-called')));
      assert.equal(calls.filter(Boolean).length,1);
      assert.equal(readFileSync(join(dir,'new.txt'),'utf8'),'report');
    } finally {await second.close();}
  });
  await t.test('a missing field cannot turn into the literal text null',async()=>{
    const flow={version:2,url,steps:[{action:'each'},{action:'fill',css:'#name',variable:'row.ID'},{action:'end'}]};
    await assert.rejects(b.runWorkflow(flow,{rows:[{ID:null}]}),{code:'Data'});
  });
  await t.test('unsafe JS numbers are rejected before form input',async()=>{
    const flow={version:2,url,steps:[{action:'fill',css:'#name',variable:'serial'}]};
    await assert.rejects(b.runWorkflow(flow,{inputs:{serial:2**53}}),{code:'Precision'});
  });
  await t.test('late read fallback resolves during a single step timeout',async()=>{
    const result=await b.runWorkflow({version:2,url,steps:[
      {action:'text',css:'#old',fallbacks:['#late'],as:'state',timeout:850},
      {action:'emit',fields:{result:'state'}}]});
    assert.deepEqual(result.rows,[{result:'ready'}]);
  });
});

test('missing checkpoint after a confirmed write is never treated as unstarted',t=>{
  const checkpoint=temporary(t);
  const items=[{id:'A'},{id:'B'}],opts={key:'id',checkpoint};
  const journal=new Journal(items,opts);
  journal.begin(0);
  journal.finish(0,{ok:true,value:'receipt'});
  journal.close();
  unlinkSync(journal.entries[0].file);
  const resumed=new Journal(items,opts);
  try {
    assert.deepEqual(resumed.pending,[1]);
    assert.equal(resumed.results[0].error,'ReviewRequired');
  } finally {resumed.close();}
  assert.equal(recovery(checkpoint).counts.review,1);
  assert.throws(()=>new Journal([{id:'A',extra:1}],opts),{code:'Checkpoint'});
  recovery(checkpoint,{id:'A',outcome:'confirmed',receipt:'ref-001',value:'receipt'});
  const verified=new Journal(items,opts);
  try {
    assert.deepEqual(verified.results[0],{ok:true,value:'receipt',resumed:true});
    verified.begin(1);
    verified.finish(1,{ok:true,value:'new'});
  } finally {verified.close();}
  assert.equal(recovery(checkpoint).counts.confirmed,2);
});

test('blank IDs are not valid checkpoint identities',t=>{
  assert.throws(()=>new Journal([{id:'   '}],{checkpoint:temporary(t),key:'id'}),{code:'Checkpoint'});
});

test('a lost batch index cannot turn saved writes into fresh work',t=>{
  const checkpoint=temporary(t);
  const items=[{id:'A'}],opts={checkpoint,key:'id'};
  const journal=new Journal(items,opts);
  journal.begin(0);
  journal.close();
  unlinkSync(join(checkpoint,'batch.json'));
  assert.throws(()=>new Journal(items,opts),{code:'Checkpoint'});
});

test('missing read-only results can still be fetched again',t=>{
  const items=[{id:'A'}],opts={key:'id',checkpoint:temporary(t),readOnly:true};
  const journal=new Journal(items,opts);
  journal.begin(0);
  journal.finish(0,{ok:true,value:2});
  journal.close();
  unlinkSync(journal.entries[0].file);
  const resumed=new Journal(items,opts);
  try {
    assert.deepEqual(resumed.pending,[0]);
    resumed.begin(0);
    resumed.finish(0,{ok:true,value:3});
  } finally {resumed.close();}
  assert.equal(recovery(opts.checkpoint).counts.confirmed,1);
});

test('legacy batch without an input hash requires review before retry',t=>{
  const checkpoint=temporary(t),opts={checkpoint,key:'id'};
  const items=[{id:0}];
  const original=new Journal(items,opts);
  original.close();
  const {token,file}=original.entries[0];
  unlinkSync(file);
  writeFileSync(join(checkpoint,'batch.json'),JSON.stringify({
    version:2,mode:'live',key:'id',readOnly:false,revision:'1',records:[token]}));
  const retry={id:0,outcome:'prevented',receipt:'verified-123'};
  assert.throws(()=>recovery(checkpoint,retry),{code:'Review'});
  const reopened=new Journal(items,opts);
  try {assert.deepEqual(reopened.pending,[]);} finally {reopened.close();}
  recovery(checkpoint,retry);
  const resumed=new Journal(items,opts);
  try {assert.deepEqual(resumed.pending,[0]);} finally {resumed.close();}
});

test('JSON and JSONL never silently discard undefined, functions or sparse array data',async t=>{
  const dir=temporary(t);
  for (const ext of ['jsonl','json']) {
    const path=join(dir,'previous.'+ext);
    writeFileSync(path,'previous');
    for (const bad of [undefined,()=>1,Array(3)]) {
      await assert.rejects(writeData(path,[{field:bad}]));
      assert.equal(readFileSync(path,'utf8'),'previous');
    }
  }
});
test('flat spreadsheet output rejects nested fields instead of [object Object]',async t=>{
  const path=join(temporary(t),'nested.csv');
  await assert.rejects(writeRows(path,[{field:{id:23}}]));
});

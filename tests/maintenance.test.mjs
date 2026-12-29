import test from 'node:test';
import assert from 'node:assert/strict';
import {setTimeout as sleep} from 'node:timers/promises';
import {mkdtempSync,rmSync,existsSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {Browser} from '../autoweb/index.mjs';
import {fixture} from './server.mjs';

const browser = process.env.AUTOWEB_BROWSER ?? (process.platform === 'win32' ? 'edge' : 'chromium');
test('maintenance regressions', async t=>{
  const {url, server}=await fixture();
  const dir=mkdtempSync(join(tmpdir(),'aw-maintenance-'));
  t.after(()=>{server.close();rmSync(dir,{recursive:true,force:true});});
  const opts={browser,profile:null,headless:true,timeout:2000,origins:[url]};
  const b=await Browser.launch(opts);
  t.after(()=>b.close());
  const p=await b.newPage();

  await t.test('timeout prevents an undispatched trigger',async()=>{
    await p.goto(url);
    await p.evaluate(()=>{go.disabled=true;go.onclick=()=>go.textContent='late';});
    await assert.rejects(p.waitForResponse('/api',{trigger:p.locator('#go'),timeout:100}),{code:'Timeout'});
    await p.evaluate(()=>{go.disabled=false;});
    await sleep(300);
    assert.equal(await p.locator('#go').text(),'Save');
  });
  await t.test('frame cannot click through a parent overlay',async()=>{
    await p.goto(url);
    await p.evaluate(()=>{
      const frame=document.querySelector('iframe');
      const rect=frame.getBoundingClientRect();
      const cover=document.createElement('button');
      cover.id='cover';
      cover.textContent='Covered';
      Object.assign(cover.style,{position:'fixed',top:rect.top+'px',left:rect.left+'px',width:rect.width+'px',height:rect.height+'px',zIndex:10});
      cover.onclick=()=>cover.textContent='clicked';
      document.body.append(cover);
    });
    await assert.rejects(p.frame('iframe').locator('button').click({timeout:250}),{code:'Timeout'});
    assert.equal(await p.locator('#cover').text(),'Covered');
  });
  await t.test('preview cannot complete live work',async()=>{
    const preview=await Browser.launch({...opts,dryRun:true});
    const batch={key:'id',checkpoint:join(dir,'work')};
    const job=async page=>{await page.goto(url);await page.locator('#box').check();return page.locator('#box').checked();};
    try { await preview.batch([{id:1}],job,batch); } finally { await preview.close(); }
    assert.equal(existsSync(batch.checkpoint),false);
    assert.equal((await b.batch([{id:1}],job,batch))[0].value,true);
  });
  await t.test('rejected field edits fail without exposing input',async()=>{
    await p.goto(url);
    await p.evaluate(()=>{document.querySelector('#name').maxLength=3;box.onclick=e=>e.preventDefault();});
    await assert.rejects(p.label('Name').fill('ABCD'),e=>e.code==='Verification' && !e.message.includes('ABC'));
    await assert.rejects(p.locator('#box').check(),{code:'Verification'});
  });
  await t.test('shipping stays recordable, PIN remains excluded',async()=>{
    await p.goto(url);
    await p.evaluate(()=>document.body.insertAdjacentHTML('afterbegin','<input id="shipping"><input id="paymentPIN">'));
    const rec=await p.record();
    await p.locator('#shipping').fill('Example');
    await p.locator('#paymentPIN').fill('Ignored');
    await p.locator('#go').click();
    const flow=await rec.stop();
    assert.deepEqual(flow.steps.map(s=>s.action),['fill','click']);
    assert.match(flow.steps[0].css,/shipping/);
    assert.doesNotMatch(JSON.stringify(flow),/paymentPIN|Ignored|Example/);
    assert.equal(flow.skipped,1);
  });
  await t.test('visible table chosen before ambiguity check',async()=>{
    await p.goto(url);
    await p.evaluate(()=>document.body.insertAdjacentHTML('beforeend','<table hidden><tr><td>Hidden</td></tr></table>'));
    assert.deepEqual(await p.harvest(),[{Key:'A',Value:'1'}]);
  });
  await t.test('order-independent inputs, unsafe numbers rejected',async()=>{
    const options={key:'id',checkpoint:join(dir,'stable')};
    const job=async()=>42;
    await b.batch([{id:'a',field:{x:3,y:4}}],job,options);
    assert.equal((await b.batch([{field:{y:4,x:3},id:'a'}],job,options))[0].resumed,true);
    await assert.rejects(b.batch([{id:'b',field:[2**53]}],job,options),{code:'Precision'});
  });
});

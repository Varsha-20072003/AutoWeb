import test from 'node:test';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { Browser } from '../autoweb/index.mjs';
import { studio, demo } from '../autoweb/studio/server.mjs';
import { Session } from '../autoweb/studio/session.mjs';

const browser = process.env.AUTOWEB_BROWSER || (process.platform==='win32'?'edge':'chromium');

test('local Studio controls a real target tab',async t=>{
  const sample = await demo();
  t.after(()=>sample.server.close());
  const b=await Browser.launch({browser, headless:true, profile:null,timeout:4000,artifactDir:process.env.AW_VIEW});
  t.after(()=>b.close());
  const app=await studio(b,sample.flow,{screenshots:true});
  t.after(()=>app.server.close());
  const {session,url}=app;
  const root=new URL(url);
  assert.equal((await fetch(root.origin+'/state')).status,403);
  const headers={Authorization:'Bearer '+root.hash.slice(1),Origin:'https://example.com'};
  assert.equal((await fetch(root.origin+'/state',{headers})).status,403);
  const controller=await Browser.launch({browser,headless:true,profile:null,artifactDir:process.env.AW_VIEW});
  t.after(()=>controller.close());
  const ui=await controller.newPage();
  await ui.goto(url);
  await ui.waitFor('#var-product');
  assert.equal(new URL(await ui.url()).hash,'');
  // Reloading the same Studio tab keeps working via per-tab sessionStorage.
  await ui.reload();
  await ui.waitFor('#var-product');
  const [handle] = app.server.listeners('request');
  let failures = 0;
  app.server.removeListener('request',handle);
  app.server.on('request',(req,res)=>{
    if (req.url==='/state' && failures<5) {
      failures++;
      res.writeHead(503);
      return res.end();
    }
    return handle(req,res);
  });
  await ui.waitUntil({text:'Reconnecting'});
  assert.equal(await ui.locator('#run').attribute('disabled'),'');
  await ui.waitUntil({enabled:'#run'},{timeout:15000});
  assert.equal(failures,5);
  assert.equal(session.status,'ready');
  await ui.locator('#var-product').fill('Desk lamp');
  await ui.text('Set').click();
  await ui.waitFor('[placeholder="••••••••"]');
  assert.ok(!JSON.stringify(session.state()).includes('Desk lamp'));
  await ui.locator('[aria-label="Breakpoint step 4"]').click();
  await ui.locator('#run').click();
  await ui.waitFor('#status[data-state=paused]');
  assert.equal(session.index,3);
  if (process.env.AW_VIEW) {
    await ui.activate();
    await ui.send('Emulation.setDeviceMetricsOverride',{width:1350,height:951,deviceScaleFactor:1,mobile:false});
    await assert.rejects(ui.screenshot('studio.png'),{code:'Capture'});
  }
  await ui.locator('#step').click();
  await ui.until(()=>ui.locator('#progress').text().then(s=>s.startsWith('4 /')));
  assert.equal(session.index,4);
  await ui.locator('#run').click();
  await ui.waitFor('#status[data-state=complete]');
  assert.equal(session.images.size,5);
  assert.equal(session.steps[6].length,21);
  assert.equal(session.inputs.size,0);
  await ui.locator('#images button:first-child').click();
  await ui.waitFor('img');
  await ui.locator('#stop').click();
  await ui.waitFor('#status[data-state=stopped]');
  assert.equal(await ui.evaluate(()=>sessionStorage.length),0);
  assert.equal(session.images.size,0);
  assert.equal((await fetch(root.origin+'/state',{headers:{Authorization:headers.Authorization}})).status,403);
});

test('CLI Stop returns a final state and releases the local server',async t=>{
  const flow={version:1,url:'https://example.com',steps:[]};
  const app=await studio({options:{}},flow,{closeOnStop:true});
  t.after(()=>app.server.close());
  const closed=once(app.server,'close',{signal:AbortSignal.timeout(5000)});
  const {origin,hash}=new URL(app.url);
  const response=await fetch(origin+'/command',{method:'POST', body:JSON.stringify({command:'stop'}),
    headers:{Authorization:'Bearer '+hash.slice(1),'Content-Type':'application/json'}});
  assert.equal((await response.json()).status,'stopped');
  await closed;
  assert.equal(app.server.listening,false);
});

test('rejects execution of arbitrary instructions and never retries failed clicks',async()=>{
  const bad = {version:1,url:'https://example.com',steps:[{action:'evaluate',css:'#id'}]};
  assert.throws(()=>new Session({},bad),{code:'Workflow'});
  let clicks=0;
  const tab = {goto:async()=>{}, origin:async()=>'https://example.com',
    locator:()=>({click:()=>{ clicks++; throw Error('Failed'); }})};
  const session = new Session({newPage:async()=>tab},{...bad,steps:[{action:'click',css:'button'}]});
  await session.command({command:'run'});
  await session.task;
  assert.equal(session.status,'error');
  await assert.rejects(session.command({command:'retry'}),{code:'Retry'});
  assert.equal(clicks,1);
});

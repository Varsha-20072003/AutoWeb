import test from 'node:test';
import assert from 'node:assert/strict';
import fs, { mkdtempSync, writeFileSync, readFileSync, rmSync } from 'node:fs';
import { syncBuiltinESMExports } from 'node:module';
import { setTimeout as delay } from 'node:timers/promises';
import { AutoWebError, Transport } from '../autoweb/engine/transport.mjs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { Browser, collect, detect, readData, writeData } from '../autoweb/index.mjs';
import { fixture } from './server.mjs';

const browser = process.env.AUTOWEB_BROWSER ?? (process.platform === 'win32' ? 'edge' : 'chromium');
const base = {browser, headless:true, profile:null, timeout:4000};
test('browser suite', async t => {
  const {url, server} = await fixture();
  const dir = mkdtempSync(join(tmpdir(),'aw-test-'));
  t.after(() => { server.close(); rmSync(dir,{recursive:true,force:true}); });
  const b = await Browser.launch({...base, origins:[url], uploadDir:dir, artifactDir:dir,
    downloadDir:dir, approvals:{[url]:['upload']}});
  t.after(() => b.close());
  const p = await b.newPage();
  await p.goto(url);
  await t.test('ignore internal, uninitialized and unrelated startup tabs', async t=>{
    const send = b.transport.send.bind(b.transport);
    const urls = ['chrome-extension://demo/page','extension://demo/page','edge://settings',
      'chrome://newtab','devtools://inspector','','https://unrelated.example/'];
    t.mock.method(b.transport,'send',async (method,...args)=>{
      if (method !== 'Target.getTargets') return send(method,...args);
      const targetInfos = urls.map((url,i)=>({type:'page', targetId:'other'+i, url}));
      return {targetInfos:[...targetInfos,{type:'page',targetId:p.id,url}]};
    });
    assert.deepEqual((await b.pages()).map(tab=>tab.id),[p.id]);
  });
  await t.test('failed initialization detaches the session and closes only the newly created tab', async t=>{
    const send = b.transport.send.bind(b.transport);
    let closed, created, detached;
    t.mock.method(b.transport, 'send', async (method,params,session,timeout)=>{
      if (method==='Page.getFrameTree') {
        assert.ok(timeout>=15000);
        throw new AutoWebError('Timeout','Simulated slow tab');
      }
      if (method==='Target.closeTarget') closed=params.targetId;
      if (method==='Target.detachFromTarget') detached=params.sessionId;
      const reply=await send(method,params,session,timeout);
      if (method==='Target.createTarget') created=reply.targetId;
      return reply;
    });
    await assert.rejects(b.newPage(),{code:'Timeout'});
    assert.ok(detached && created && created!==p.id);
    assert.equal(closed,created);
  });
  await t.test('form and delayed response', async () => {
    assert.equal(await p.title(),'AutoWeb fixture');
    await p.label('Name').fill('Zoë');
    await p.placeholder('Name here').type('X');
    assert.equal(await p.xpath('//input[@id="name"]').value(),'ZoëX');
    await p.locator('#name').clear();
    assert.equal(await p.locator('#name').value(),'');
    await p.locator('#box').check();
    assert.equal(await p.locator('#box').checked(),true);
    await p.locator('#box').uncheck();
    await p.locator('#color').select('blue');
    assert.equal(await p.locator('select').value(),'blue');
    const response = await p.waitForResponse('/api',{ trigger:p.role('button',{name:'Save'}), status:200 });
    assert.equal(response.method,'GET');
    assert.equal(await p.text('Saved').count() <= 1,true);
    await p.waitFor('output b');
    assert.equal(await p.locator('output').text(),'Saved');
    assert.equal(await p.testId('save').attribute('id'),'go');
    assert.equal(await p.attr('id','late').text(),'ready');
  });
  await t.test('scope, dialogs, suggestions and picker', async () => {
    const shadow = p.shadow('#host').locator('button'), frame = p.frame('iframe').locator('button');
    await shadow.click();
    assert.equal(await shadow.text(),'44');
    await frame.click();
    assert.equal(await frame.text(),'42');
    p.dialog(true,'Ada');
    await p.locator('#ask').click();
    assert.equal(await p.locator('#ask').text(),'Ada');
    assert.ok((await p.suggest('save')).length);
    const picking = p.pick(2500);
    await new Promise(resolve => setTimeout(resolve,150));
    await p.locator('#go').click();
    assert.equal((await picking)[0].css,'#go');
  });
  await t.test('approval, origin and file restrictions', async () => {
    await assert.rejects(p.goto('https://example.org'),{code:'Origin'});
    const guarded = await b.newPage();
    await assert.rejects(guarded.goto(url+'/redirect'),{code:'Navigation'});
    await guarded.close();
    await assert.rejects(p.locator('#go').click({approval:'submit'}),{code:'Approval'});
    await assert.rejects(p.locator('input').click(),{code:'Locator'});
    await assert.rejects(p.waitFor('.none',{timeout:100}),{code:'Timeout'});
    await assert.rejects(p.locator('#file').upload('../bad'),{code:'File'});
    writeFileSync(join(dir,'foo.txt'),'abc');
    await p.locator('#file').upload('foo.txt');
    assert.ok((await p.locator('#file').value()).endsWith('foo.txt'));
    await p.locator('#go').screenshot('save.png');
    assert.equal(readFileSync(join(dir,'save.png'))[0],137);
    await p.download(p.text('Download'),'report.txt');
    assert.equal(readFileSync(join(dir,'report.txt'),'utf8'),'report');
  });
  await t.test('pagination, CSV and JSON', async () => {
    const rows = await collect(p.table('table'),{next:p.text('Next'),checkpoint:join(dir,'check.json')});
    assert.deepEqual(rows,[{Key:'A', Value:'1'},{Key:'A',Value:'2'}]);
    assert.deepEqual(await readData(join(dir,'check.json')),rows);
    rows[0].Value='a,"z"\nx';
    await writeData(join(dir,'rows.csv'),rows);
    assert.deepEqual(await readData(join(dir,'rows.csv')),rows);
  });
  await t.test('history and starter regression', async () => {
    await p.goto(url+'/demo.html');
    await p.until(async () => await p.locator('output').text()==='PASS');
    await p.back();
    await p.forward();
    await p.reload();
    assert.equal(await p.title(),'AutoWeb smoke test');
  });
  await t.test('ordered jobs with bounded concurrency', async () => {
    let active=0, peak=0;
    const results = await b.run([1,2,3],async (tab,n) => {
      peak=Math.max(++active,peak);
      await tab.goto(url);
      active--;
      return n;
    });
    assert.deepEqual(results.map(r=>r.value),[1,2,3]);
    assert.ok(peak<=2);
    const failed = await b.run([0],async page=>{await page.goto(url);await page.waitFor('#missing')},{timeout:100});
    assert.equal(failed[0].error,'Timeout');
  });
  await t.test('emergency stop', async () => {
    b.cancel();
    await assert.rejects(b.newPage(),{code:'Cancelled'});
  });
});

test('recover from a port file lock and one refused connection without relaunching',async t=>{
  const remove=fs.rmSync;
  const connect=Transport.connect.bind(Transport);
  let removals=0, connects=0;
  t.mock.method(fs,'rmSync',(path,options)=>{
    if (String(path).endsWith('DevToolsActivePort') && removals++===0)
      throw Object.assign(new Error('Transient lock'),{code:'EBUSY'});
    return remove(path,options);
  });
  syncBuiltinESMExports();
  t.mock.method(Transport,'connect',async (...args)=>{
    if (connects++===0) throw new AutoWebError('Connection','Transient refusal');
    return connect(...args);
  });
  try {
    const b=await Browser.launch(base);
    t.after(()=>b.close());
    assert.ok(removals>=2 && connects>=2);
    assert.ok(!b.child.spawnargs.some(arg=>arg.startsWith('--disable-extensions')));
  } finally {
    t.mock.restoreAll();
    syncBuiltinESMExports();
  }
});

test('slow tab creation has a separate budget from navigation, bounded by the workflow',async()=>{
  const { runWorkflow }=await import('../autoweb/engine/workflow.mjs');
  let visits=0, closes=0;
  const fake={timeout:40,async newPage(){
    await delay(90);
    return {async goto(){visits++;},async close(){closes++;}};
  }};
  const flow={url:'https://example.com',version:1,steps:[]};
  await runWorkflow(fake,flow);
  await assert.rejects(runWorkflow(fake,flow,{timeout:30}),{code:'Timeout'});
  assert.equal(visits,1);
  assert.equal(closes,2);
});

test('dry run',async t=>{
  const {url,server}=await fixture();
  t.after(()=>server.close());
  const b=await Browser.launch({...base,dryRun:true});
  t.after(()=>b.close());
  const page=await b.newPage();
  await page.goto(url);
  await page.label('Name').fill('secret');
  assert.equal(await page.label('Name').value(),'');
  assert.deepEqual(b.preview,[{action:'fill',origin:url,dryRun:true}]);
});

test('persistent profile, competing launch and restart', async t => {
  const {url,server}=await fixture();
  t.after(()=>server.close());
  // Isolate the persistent test profile from user-managed profiles.
  const root=mkdtempSync(join(tmpdir(),'autoweb-profile-'));
  const key=process.platform === 'win32' ? 'LOCALAPPDATA' : 'HOME';
  // Resolve a per-user Edge/Chrome install before isolating the profile path.
  const executable=detect()[browser];
  const old=process.env[key];
  process.env[key]=root;
  let b;
  try {
    const opts={...base, executable, profile:'profile-test'};
    b=await Browser.launch(opts);
    await assert.rejects(Browser.launch(opts),{code:'Profile'});
    let p=await b.newPage();
    await p.goto(url);
    await p.evaluate(()=>localStorage.setItem('test-key','ok'));
    b=await b.restart();
    p=await b.newPage();
    await p.goto(url);
    assert.equal(await p.evaluate(()=>localStorage.getItem('test-key')),'ok');
    await p.close();
    await assert.rejects(p.title(),{code:'Cancelled'});
  } finally {
    await b?.close();
    if (old === undefined) delete process.env[key]; else process.env[key]=old;
    rmSync(root,{recursive:true,force:true});
  }
});

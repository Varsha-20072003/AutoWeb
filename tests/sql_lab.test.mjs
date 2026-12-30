import test from 'node:test';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { createServer } from 'node:http';
import { readFileSync } from 'node:fs';
import { Browser } from '../autoweb/core.mjs';
import { findLab,runCheck,snapshot,watchLimit } from '../tools/sql_lab_check.mjs';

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

test('SQL Lab follows a replacement window and only attaches to matching pages',async t=>{
  const server=createServer((req,res)=>{
    res.setHeader('Content-Type','text/html');
    res.end('<button>Run</button>');
  }).listen(0,'127.0.0.1');
  await once(server,'listening');
  t.after(()=>server.close());
  const origin='http://127.0.0.1:'+server.address().port;
  const app=await Browser.launch({browser,profile:null,headless:true,dryRun:true});
  t.after(()=>app.close());
  const original=await app.newPage();
  const send=app.transport.send.bind(app.transport);
  const attached=[];
  t.mock.method(app.transport,'send',async(method,params,...rest)=>{
    if (method==='Target.attachToTarget') attached.push(params.targetId);
    return send(method,params,...rest);
  });
  await send('Target.createTarget',{url:origin+'/login'});
  assert.equal((await findLab(app)).status,'missing');
  assert.deepEqual(attached,[]);
  const replacement=await send('Target.createTarget',{url:origin+'/sqllab/?q=private',newWindow:true});
  await original.close();
  let match;
  for (let i=0;i<50;i++) {
    match=await findLab(app);
    if (match.status==='ready' && label(match.base,'run')==='button') break;
    await new Promise(resolve=>setTimeout(resolve,100));
  }
  assert.equal(match.status,'ready');
  assert.equal(match.page.id,replacement.targetId);
  assert.equal(label(match.base,'run'),'button');
  assert.deepEqual(attached,[replacement.targetId]);
  assert.equal((await findLab(app,'https://other.example')).status,'missing');
  const duplicate=await app.newPage();
  await duplicate.goto(origin+'/sql-lab');
  assert.equal((await findLab(app)).status,'multiple');
  await duplicate.close();
  assert.equal((await findLab(app,origin)).status,'ready');
});

test('Edge check defers tab access, keeps running on timeout and can open a new window',async()=>{
  const actions=['p','','n','','s','s'];
  const events=[];
  const lab={send:async()=>{},url:async()=>'https://approved.example/sqllab/',
    evaluate:async()=>({counts:[1]})};
  const result=await runCheck('edge',async()=>{
    assert.ok(actions.length);
    const answer=actions.shift();
    events.push('ask '+answer);
    return answer;
  },()=>{},async options=>{
    events.push(options.profile);
    assert.equal(options.dryRun,true);
    let first=true;
    return {
      signal:new AbortController().signal,
      pages:async({urlFilter})=>{
        events.push('find');
        if (first) { first=false;throw Object.assign(Error(),{code:'Timeout'}); }
        assert.equal(urlFilter('extension://managed/privacy.html'),false);
        assert.equal(urlFilter('https://approved.example/sqllab/'),true);
        return [lab];
      },
      newPage:async opts=>{
        events.push('window');
        assert.equal(opts.newWindow,true);
        return {send:async()=>{},activate:async()=>{}};
      },
      close:async()=>events.push('closed')
    };
  });
  assert.deepEqual(result.base,{counts:[1]});
  assert.deepEqual(events,['ask p','sql-lab','ask ','find','ask n','window','ask ','find','ask s','ask s','closed']);
});

test('Edge browser exit offers a user-controlled restart with the same profile',async()=>{
  const profiles=[],events=[];
  const stop=new AbortController();
  const answers=['p','exit','r','q'];
  await runCheck('edge',async()=>{
    assert.ok(answers.length);
    const action=answers.shift();
    if (action==='exit') {stop.abort();throw Error('disconnected');}
    return action;
  },message=>events.push(message),async options=>{
    profiles.push(options.profile);
    return {signal:profiles.length===1?stop.signal:new AbortController().signal,close:async()=>events.push('close')};
  });
  assert.deepEqual(profiles,['sql-lab','sql-lab']);
  assert.ok(events.some(e=>e.includes('connection ended')));
  assert.equal(events.filter(e=>e==='close').length,2);
});

test('Edge temporary mode leaves no persistent profile and never auto-relaunches',async()=>{
  const launches=[];
  const result=await runCheck('edge',async()=>'',()=>{},async options=>{
    launches.push(options.profile);
    if (launches.length>1) throw Error('unexpected launch');
    throw Object.assign(Error('Browser exited early'),{code:'Launch'});
  });
  assert.equal(result,null);
  assert.deepEqual(launches,[null]);
});

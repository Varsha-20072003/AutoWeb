import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync,existsSync,readFileSync,writeFileSync,readdirSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {spawnSync} from 'node:child_process';
import {Browser,generate,migrate,prepareRows,renderReport,writeData,readData,recovery} from '../autoweb/index.mjs';
import {compile} from '../autoweb/tools/plan.mjs';
import {validate} from '../autoweb/tools/workflow.mjs';
import {history,initProject,loadProject,projectCommand} from '../autoweb/tools/project.mjs';
import {taskXml,secret} from '../autoweb/tools/windows.mjs';
import {studio} from '../autoweb/studio/server.mjs';
import {fixture} from './server.mjs';

const browser=process.env.AUTOWEB_BROWSER ?? (process.platform==='win32'?'edge':'chromium');
function temp(t) {
  const dir=mkdtempSync(join(tmpdir(),'aw3-'));
  t.after(()=>rmSync(dir,{force:true,recursive:true}));
  return dir;
}
const template={version:2,url:'https://example.com',steps:[]};
const click={action:'click',css:'#go'};
const invalid=[
  ['unrecognized workflow format',{version:9}],
  ['origin containing credentials',{url:'https://person@example.com'}],
  ['invalid URL scheme',{url:'file:///x'}],
  ['negative omission count',{skipped:-1}],
  ['nonboolean strict mode',{strict:1}],
  ['steps must be a list',{steps:{}}],
  ['invalid reusable package',{blocks:[]}],
  ['direct recursion',{blocks:{x:[{action:'call',block:'x'}]},steps:[{action:'call',block:'x'}]}],
  ['nested recursion',{blocks:{x:[{action:'call',block:'y'}],y:[{action:'call',block:'x'}]},steps:[{action:'call',block:'x'}]}],
  ['cross-block end',{blocks:{x:[{action:'end'}]},steps:[{action:'each'},{action:'call',block:'x'}]}],
  ['excessive step count',{steps:Array(1001).fill(click)}],
  ['duplicate IDs',{steps:[{...click,id:'a'},{...click,id:'a'}]}],
  ['duplicate else',{steps:[{action:'if',css:'a'},{action:'else'},{action:'else'},{action:'end'}]}],
  ['missing handler',{steps:[{action:'try'},{action:'end'}]}],
  ['orphan catch',{steps:[{action:'catch'}]}],
  ['orphan end',{steps:[{action:'end'}]}],
  ['nonexistent call',{steps:[{action:'call',block:'bad'}]}],
  ['no arbitrary script',{steps:[{action:'evaluate',css:'body'}]}],
  ['selector required',{steps:[{action:'click'}]}],
  ['duplicate fallback',{steps:[{...click,fallbacks:['#go']}]}],
  ['excessive fallback count',{steps:[{...click,fallbacks:['a','b','c','d','e','f']}]}],
  ['invalid approval',{steps:[{...click,approval:'wrong origin'}]}],
  ['empty confirmation',{steps:[{...click,expect:''}]}],
  ['invalid timeout',{steps:[{...click,timeout:-2}]}],
  ['invalid variable',{steps:[{action:'fill',css:'a',variable:'a.bad'}]}],
  ['missing variable',{steps:[{action:'select',css:'a'}]}],
  ['invalid branch condition',{steps:[{action:'if',variable:'a'},{action:'end'}]}],
  ['invalid output field',{steps:[{action:'text',css:'a',as:'bad key'}]}],
  ['no empty output',{steps:[{action:'emit',fields:{}}]}],
  ['conflicting assignment',{steps:[{action:'set',as:'x',variable:'y',value:'z'}]}],
  ['unsupported shortcut',{steps:[{action:'press',css:'a',key:'Control+z'}]}],
  ['download path traversal',{steps:[{action:'download',css:'a',file:'../file'}]}],
  ['unnamed tab',{steps:[{action:'switch'}]}],
  ['cross-origin navigation',{steps:[{action:'navigate',url:'https://other.invalid/'}]}],
  ['unclosed loop',{steps:[{action:'each'}]}]
];
for (const [name,patch] of invalid) test('plan rejects '+name,()=>assert.throws(()=>validate({...template,...patch})));

test('generated workflows require explicit dataset and download directories',()=>{
  const flow={...template,steps:[{action:'each'},{action:'download',file:'file.txt',css:'a'},{action:'end'}]};
  for (const language of ['javascript','python']) {
    const script=generate(flow,language,browser);
    assert.match(script,/AW_DATA/);
    assert.match(script,/AW_DOWNLOAD_DIR/);
    const cmd=language==='python'?[process.env.AUTOWEB_PYTHON || (process.platform==='win32'?'python':'python3'),'-c','import sys,ast;ast.parse(sys.stdin.read())']:
      [process.execPath,'--input-type=module','--check'];
    assert.equal(spawnSync(cmd[0],cmd.slice(1),{input:script}).status,0);
  }
});

test('migration is deterministic, lossless and leaves original JSON unchanged',()=>{
  const v1={...template,version:1,steps:[{...click,approval:'save',expect:'Saved'}]};
  const before=JSON.stringify(v1);
  const v2=migrate(v1);
  assert.equal(v2.version,2);
  assert.deepEqual(migrate(v2),v2);
  assert.equal(v2.steps[0].approval,'save');
  assert.equal(JSON.stringify(v1),before);
});
test('reusable calls compile to unique stable steps',()=>{
  const call={action:'call',block:'save'};
  const plan=compile({...template,blocks:{save:[click]},steps:[call,call]});
  assert.deepEqual(plan.steps.map(s=>s.id),['step_1','step_2']);
});
test('v3 generated scripts parse and reference runtime inputs',()=>{
  const flow={...template,strict:true,steps:[{action:'fill',css:'input',variable:'label',approval:'edit'}]};
  for (const language of ['python','javascript']) {
    const script=generate(flow,language,browser);
    assert.match(script,/AW_label/);
    const cmd=language==='python'?[process.env.AUTOWEB_PYTHON || (process.platform==='win32'?'python':'python3'),'-c','import sys,ast;ast.parse(sys.stdin.read())']:
      [process.execPath,'--input-type=module','--check'];
    assert.equal(spawnSync(cmd[0],cmd.slice(1),{input:script}).status,0);
  }
});

const rows=[{id:'01',name:' Jane ',code:'US',qty:'15'},{id:'02',name:' Jo ',code:'IN',qty:'26'}];
const lookup={on:'code',right:'key',fields:{currency:'money'},rows:[{key:'US',currency:'USD'},{key:'IN',currency:'INR'}]};
test('one indexed join, casts, filtering and projection preserve the source',()=>{
  const output=prepareRows(rows,{join:lookup,transform:{name:'trim',qty:'number',code:'lower'},
    where:{column:'code',equals:'in'},columns:{id:'ID',money:'Currency',name:'Name',qty:'Count'},expectedRows:1});
  assert.deepEqual(output,[{ID:'02',Currency:'INR',Name:'Jo',Count:26}]);
  assert.equal(rows[1].name,' Jo ');
});
test('left join keeps unmatched source rows',()=>{
  assert.equal(prepareRows(rows,{join:{...lookup,rows:[]}})[0].money,null);
});
for (const [name,options] of [
  ['unknown transform',{transform:{name:'eval'}}],
  ['non-numeric value',{transform:{name:'number'}}],
  ['missing required field',{required:['absent']}],
  ['wrong count',{expectedRows:4}],
  ['missing column',{columns:{missing:'No'}}],
  ['invalid filter',{where:{}}],
  ['duplicate right key',{join:{...lookup,rows:[lookup.rows[0],lookup.rows[0]]}}],
  ['required match',{join:{...lookup,required:true,rows:[]}}],
  ['overwriting a column',{join:{...lookup,fields:{currency:'id'}}}],
  ['missing lookup key',{join:{...lookup,right:'unknown'}}]
]) test('row validation rejects '+name,()=>assert.throws(()=>prepareRows(rows,options)));
test('duplicate IDs fail before a run',()=>assert.throws(()=>prepareRows([...rows,rows[0]],{key:'id'})));
test('unsafe integer conversion is refused',()=>assert.throws(()=>prepareRows([{id:'9007199254740993'}],{transform:{id:'number'}})));
test('HTML report never copies arbitrary values or unescaped strings',async()=>{
  const html=await renderReport({status:'<script>',rows:[{amount:'PRIVATE'}],network:[{method:'<iframe>',url:'PRIVATE'}]});
  assert.doesNotMatch(html,/PRIVATE|<script>|<iframe>/);
  assert.match(html,/Content-Security-Policy/);
});
test('scheduler escapes local paths and limits privileges',()=>{
  const task=taskXml('C:\\Work & Data','06:20','C:\\Node\\node.exe','C:\\Tool\\cli.mjs');
  assert.match(task,/Work &amp; Data/);
  assert.match(task,/InteractiveToken/);
  assert.match(task,/LeastPrivilege/);
  assert.match(task,/T06:20:00/);
  assert.doesNotMatch(task,/Password|AW_APPROVALS/);
});
test('invalid schedule time',()=>assert.throws(()=>taskXml('folder','24:03')));
test('invalid schedule path',()=>assert.throws(()=>taskXml('folder"bad','04:00')));
test('protected name cannot reference files',()=>assert.throws(()=>secret('read','../x'),{code:'Options'}));
test('CLI never prints a protected input',()=>{
  const result=spawnSync(process.execPath,['autoweb/cli.mjs','secret','read','dummy']);
  assert.equal(result.status,1);
  assert.equal(result.stdout.length,0);
});

test('project defaults, validation, migration and report retention',async t=>{
  const root=join(temp(t),'example');
  await initProject(root,template.url);
  const {config,runs}=await loadProject(root);
  assert.equal(config.keepRuns,20);
  await assert.rejects(initProject(root,template.url));
  const original=join(root,'workflow.json'),copy=join(root,'copy.json');
  await projectCommand(['migrate',original,copy]);
  await assert.rejects(projectCommand(['migrate',original,copy]));
  assert.ok((await readData(copy)).steps[0].id);
  for (const ts of [1700000000000,1700000000001]) {
    for (const ext of ['json','html']) writeFileSync(join(runs,'run-'+ts+'-00000000-0000-0000-0000-000000000000.'+ext),'demo');
  }
  writeFileSync(join(runs,'keep.json'),'private');
  assert.equal((await history(root,1)).length,1);
  assert.equal(readdirSync(runs).length,3);
  assert.ok(existsSync(join(runs,'keep.json')));
  await writeData(join(root,'project.json'),{...config,source:{file:'../secret.csv'}});
  await assert.rejects(loadProject(root),{code:'File'});
});

test('v3 local workflows',async t=>{
  const {server,url}=await fixture();
  t.after(()=>server.close());
  const dir=temp(t);
  const b=await Browser.launch({browser,profile:null,headless:true,timeout:4000,origins:[url],downloadDir:dir});
  t.after(()=>b.close());
  const run=(steps,options,config)=>b.runWorkflow({version:2,url,steps,...config},options);

  await t.test('loops, variable substitution, branches, reusable steps and output',async()=>{
    const block=[{action:'fill',css:'#name',variable:'row.name'},{action:'set',as:'status',value:'sent'}];
    const result=await run([{action:'each'},{action:'if',variable:'row.code',equals:'US'},
      {action:'call',block:'work'},{action:'else'},{action:'set',as:'status',value:'held'},{action:'end'},
      {action:'emit',fields:{ID:'row.id',Status:'status'}},{action:'end'}],{rows},{blocks:{work:block}});
    assert.deepEqual(result.rows,[{ID:'01',Status:'sent'},{ID:'02',Status:'held'}]);
  });
  await t.test('read failures can be handled, empty loops skip their body',async()=>{
    const result=await run([{action:'each'},click,{action:'end'},{action:'try'},{action:'wait',css:'#missing',timeout:120},
      {action:'catch'},{action:'set',as:'status',value:'absent'},{action:'end'},{action:'emit',fields:{Status:'status'}}]);
    assert.deepEqual(result.rows,[{Status:'absent'}]);
    assert.ok(result.timeline.some(x=>x.status==='caught'));
  });
  await t.test('failed writes bypass catch handlers',async()=>{
    await assert.rejects(run([{action:'try'},{...click,expect:'never',timeout:400},{action:'catch'},click,{action:'end'}]),
      {code:'Timeout',outcome:'unknown'});
  });
  await t.test('read fallback matches only one visible target',async()=>{
    const result=await run([{action:'text',css:'#missing',fallbacks:['#go'],as:'caption'},{action:'emit',fields:{Label:'caption'}}]);
    assert.deepEqual(result.rows,[{Label:'Save'}]);
    assert.deepEqual(result.repairs,[{step:2,alternative:1}]); // navigation is step 1
    await assert.rejects(run([{action:'text',css:'#missing',fallbacks:['#go','button#go']}]),{code:'Locator'});
    await assert.rejects(run([{action:'text',css:'#missing',fallbacks:['button']}]),{code:'Locator'});
  });
  await t.test('a write fallback requires explicit repair',async()=>{
    await assert.rejects(run([{...click,css:'#missing',fallbacks:['#go']}]),{code:'Review',outcome:'prevented'});
  });
  await t.test('strict workflow requires matching browser policy',async()=>{
    await assert.rejects(run([click],{},{strict:true}),{code:'Approval'});
  });
  await t.test('approval preflight prevents partial execution',async()=>{
    const before=(await b.pages()).length;
    await assert.rejects(run([click,{...click,approval:'absent'}]),{code:'Approval'});
    assert.equal((await b.pages()).length,before);
  });
  await t.test('concurrent tab enumeration after closure returns no stale handles',async()=>{
    for (let i=0;i<5;i++) {
      const p=await b.newPage();
      await p.close();
      const groups=await Promise.all([b.pages(),b.pages()]);
      assert.ok(groups.flat().every(q=>q.id!==p.id && !q.signal.aborted));
    }
  });
  await t.test('missing input blocks navigation',async()=>{
    await assert.rejects(run([{action:'fill',css:'#name',variable:'missing'}]),{code:'Variable'});
  });
  await t.test('step budget stops large loops',async()=>{
    await assert.rejects(run([{action:'each'},{action:'set',as:'x',value:'x'},{action:'end'}],{rows,maxSteps:3}),{code:'Limit'});
  });
  await t.test('tab budget closes owned tabs',async()=>{
    const before=(await b.pages()).length;
    await assert.rejects(run([{action:'tab',tab:'second',url}],{maxTabs:1}),{code:'Limit'});
    assert.equal((await b.pages()).length,before);
  });
  await t.test('tabs, navigation and a same-page assertion',async()=>{
    const result=await run([{action:'tab',tab:'other',url:url+'/cancel.html'},{action:'assert',condition:{visible:'#enable'}},
      {action:'switch',tab:'main'},{action:'navigate',url:url+'/'},{action:'if',css:'#go'},{action:'text',css:'#go'},{action:'end'}]);
    assert.equal(result.failed,0);
  });
  await t.test('redacted bounded network history and timing',async()=>{
    const p=await b.newPage();
    await p.goto(url);
    p.inspectNetwork(1);
    await p.evaluate(async()=>{await fetch('/api?secret=private');await fetch('/missing?secret=private');});
    const log=p.networkHistory();
    assert.equal(log.length,1);
    assert.equal(log[0].status,404);
    assert.equal(log[0].failed,true);
    assert.doesNotMatch(JSON.stringify(log),/private|missing|secret/);
    p.inspectNetwork(0);
    assert.deepEqual(p.networkHistory(),[]);
    await p.close();
  });
  await t.test('extended recording switches tabs and records shortcuts, navigation and downloads',async()=>{
    const p=await b.newPage(),q=await b.newPage();
    await p.goto(url);
    await q.goto(url);
    const rec=await p.record({extended:true});
    await p.locator('#name').press('Control+a');
    await p.goto(url+'/cancel.html?private=absent');
    await rec.switchTo(q);
    await q.download(q.locator('a'),'recorded.txt');
    await rec.switchTo(p);
    const flow=await rec.stop();
    assert.deepEqual(flow.steps.map(s=>s.action),['press','navigate','tab','download','switch']);
    assert.doesNotMatch(JSON.stringify(flow),/private|absent/);
    await b.runWorkflow(flow);
    assert.equal(readFileSync(join(dir,flow.steps[3].file),'utf8'),'report');
    await p.close();await q.close();
  });
  await t.test('immediate recorder stop never drops a final click',async()=>{
    const p=await b.newPage();
    await p.goto(url);
    for (let i=0;i<10;i++) {
      const rec=await p.record();
      await p.locator('#go').click();
      assert.equal((await rec.stop()).steps.at(-1)?.action,'click');
    }
    await p.close();
  });
  await t.test('project executes and resumes checkpointed rows',async()=>{
    const root=join(dir,'local');
    await initProject(root,url);
    const {config}=await loadProject(root);
    await writeData(join(root,'data','input.xlsx'),rows);
    await writeData(join(root,'project.json'),{...config,browser,headless:true,batch:{key:'id',revision:'1'},
      source:{file:'input.xlsx'},output:'results.csv',expectedOutput:2});
    await writeData(join(root,'workflow.json'),{version:2,url,steps:[{action:'each'},
      {action:'text',css:'#go',as:'caption'},{action:'emit',fields:{ID:'row.id',Status:'caption'}},{action:'end'}]});
    await projectCommand(['run',root]);
    await projectCommand(['run',root]);
    assert.equal(recovery(join(root,'checkpoints')).counts.confirmed,2);
    const [latest]=await history(root);
    assert.equal((await readData(join(root,'runs',latest+'.json'))).total,0);
    assert.deepEqual(await readData(join(root,'runs',latest+'-results.csv')),[{ID:'01',Status:'Save'},{ID:'02',Status:'Save'}]);
  });
});

async function applyDraft(ui,session) {
  await ui.locator('#apply').click();
  // Allow the local command to complete, but surface a rejected edit immediately.
  let state;
  const read=async()=>state=await ui.evaluate(()=>{
    const dialog=document.getElementById('builder');
    return {edit:dialog.dataset.edit,open:dialog.open,status:document.getElementById('status').dataset.state,
      draft:document.querySelectorAll('#draft .item').length,rows:document.querySelectorAll('#steps > .row').length,
      hint:dialog.dataset.edit==='error' ? document.getElementById('hint').textContent : undefined};
  });
  try {
    await ui.until(async()=>{
      const {edit,open}=await read();
      return !open || edit==='error';
    },18000);
    assert.equal(state.edit,'applied');
    assert.equal(state.open,false);
    assert.equal(state.rows,session.steps.length);
  } catch (cause) {
    throw new Error('Studio Apply failed. Server steps '+session.steps.length+', UI '+JSON.stringify(state),{cause});
  }
}

test('Studio builder and recovery use the live local UI',async t=>{
  const {server,url}=await fixture();
  t.after(()=>server.close());
  const b=await Browser.launch({browser,profile:null,headless:true,origins:[url]});
  t.after(()=>b.close());
  const checkpoint=temp(t);
  await b.batch([{id:'A'}],async()=>{throw Error('simulation');},{key:'id',checkpoint});
  const app=await studio(b,{version:2,url,steps:[{action:'wait',css:'body'}]},{checkpoint});
  t.after(()=>app.server.close());
  const controller=await Browser.launch({browser,profile:null,headless:true,artifactDir:process.env.AW_VIEW});
  t.after(()=>controller.close());
  const ui=await controller.newPage();
  await ui.goto(app.url);
  await ui.waitFor('#build:enabled');
  const click=css=>ui.locator(css).click();
  await click('#build');
  await ui.waitFor('#builder[open]');
  await ui.locator('#action').select('text');
  await click('#add');
  await ui.locator('#prop-css').fill('#go');
  await ui.locator('#prop-as').fill('label');
  await click('#up');
  if (process.env.AW_VIEW) {
    await ui.send('Emulation.setDeviceMetricsOverride',{width:1360,height:960,deviceScaleFactor:1,mobile:false});
    await ui.screenshot('builder.png');
  }
  await applyDraft(ui,app.session);
  assert.equal(app.session.steps.length,3);
  assert.equal((await ui.locator('#steps > div:nth-child(3) strong').text()).toLowerCase(),'wait');
  assert.equal(await ui.locator('#steps > div:nth-child(2) code').text(),'#go');
  assert.equal(app.session.steps[1].css,'#go');
  assert.equal(app.session.steps[1].as,'label');
  await click('#reviewBatch');
  await ui.waitUntil({text:'review 1'});
  await ui.locator('#rowId').fill('A');
  await ui.locator('#receipt').fill('case-22');
  await ui.dialog(true);
  await click('#confirmed');
  await ui.waitUntil({text:'confirmed 1'});
  assert.equal(recovery(checkpoint).counts.confirmed,1);
  await click('#run');
  await ui.waitFor('#status[data-state=complete]');
  assert.equal(app.session.steps[1].length,4);
  if (process.env.AW_VIEW) await ui.screenshot('studio.png');
});

test('Studio builder commits visible fields and handles a failed poll without replaying an edit',async t=>{
  const app=await studio({options:{}},{...template,steps:[{action:'wait',css:'body'}]});
  t.after(()=>app.server.close());
  const controller=await Browser.launch({browser,profile:null,headless:true});
  t.after(()=>controller.close());
  const ui=await controller.newPage();
  const [handle]=app.server.listeners('request');
  let interrupt=false, commands=0;
  app.server.removeListener('request',handle);
  app.server.on('request',(req,res)=>{
    if (interrupt && req.url==='/state') {
      res.writeHead(503);
      return res.end();
    }
    if (req.url==='/command') commands++;
    return handle(req,res);
  });
  await ui.goto(app.url);
  const click=css=>ui.locator(css).click();
  await click('#build:enabled');
  await ui.locator('#action').select('text');
  await click('#add');
  await click('#apply');
  await ui.waitFor('#builder[open][data-edit=error]');
  assert.match(await ui.locator('#hint').text(),/CSS selector for step 2/);
  assert.equal(commands,0);
  // Simulate completed field values with no input or change event.
  await ui.evaluate(()=>{
    document.querySelector('#prop-css').value='#go';
    document.querySelector('#prop-as').value='label';
  });
  await click('#up');
  assert.equal(await ui.locator('#prop-css').value(),'#go');
  await ui.evaluate(()=>{document.querySelector('#prop-as').value='caption';});
  interrupt=true;
  await ui.waitUntil({text:'Reconnecting'});
  await applyDraft(ui,app.session);
  interrupt=false;
  await ui.waitUntil({enabled:'#run'});
  assert.equal(app.session.steps[1].css,'#go');
  assert.equal(app.session.steps[1].as,'caption');
  assert.equal(app.session.steps[2].action,'wait');
  assert.equal(commands,1);
  await click('#build');
  await ui.waitFor('#builder[open]');
  await app.session.command({command:'break',index:1});
  await click('#apply');
  await ui.waitFor('#builder[open][data-edit=error]');
  assert.match(await ui.locator('#hint').text(),/session changed/);
  assert.ok(app.session.breakpoints.has(1));
  assert.equal(commands,2);
});

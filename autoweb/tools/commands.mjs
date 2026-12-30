import { createInterface } from 'node:readline';
import { readFile, writeFile, stat } from 'node:fs/promises';
import { once } from 'node:events';
import { Browser } from '../engine/browser.mjs';
import { check } from '../engine/transport.mjs';
import { originOf } from '../safety/permissions.mjs';
import { generate, validate } from './workflow.mjs';

export async function recordCommand(name, url, prefix='recording') {
  const origin = originOf(url);
  const browser = await Browser.launch({ browser:name, origins:[origin] });
  const input = createInterface({input:process.stdin,output:process.stdout});
  input.on('SIGINT',()=>input.close());
  browser.signal.addEventListener('abort',()=>input.close(),{once:true});
  try {
    const page = await browser.newPage();
    await page.goto(url);
    console.log('Sign in manually on the approved site first. Enter start to record this tab.');
    let recorder;
    for await (const line of input) {
      const cmd = line.trim();
      if (cmd === 'cancel') break;
      if (cmd === 'start' && !recorder) recorder = await page.record({extended:true});
      else if (recorder && cmd==='tabs') {
        const tabs=await browser.pages();
        for (const [i,tab] of tabs.entries()) {
          const url=new URL(await tab.url());
          if (url.origin===origin) console.log(i+1,url.origin+url.pathname);
        }
      } else if (recorder && /^tab [0-9]+$/.test(cmd))
        await recorder.switchTo((await browser.pages())[Number(cmd.slice(4))-1]);
      else if (recorder && cmd === 'pause') await recorder.pause();
      else if (recorder && cmd === 'resume') await recorder.resume();
      else if (recorder && cmd === 'save') {
        const flow = await recorder.stop();
        if (flow.skipped) console.warn('Skipped interactions:',flow.skipped,'— review required before replay.');
        const outputs = {json:JSON.stringify(flow,null,2),py:generate(flow,'python',name),mjs:generate(flow,'javascript',name)};
        for (const [ext,text] of Object.entries(outputs)) {
          await writeFile(prefix+'.'+ext,text,{flag:'wx',mode:0o600});
        }
        console.log('Saved',flow.steps.length,'steps to',prefix+' (.json, .py, .mjs). Review before replay.');
        break;
      }
      console.log('Commands: start, pause, resume, tabs, tab N, save, cancel');
    }
  } finally { input.close(); await browser.close(); }
}

export async function studioCommand(name, path, flags) {
  const {demo,studio} = await import('../studio/server.mjs');
  const example = path ? null : await demo();
  let browser, app;
  try {
    const project=path && (await stat(path)).isDirectory() ?
      await (await import('./project.mjs')).loadProject(path) : null;
    const flow = validate(example?.flow ?? project?.flow ?? JSON.parse(await readFile(path,'utf8')));
    const origin = originOf(flow.url);
    check(flags.every(f=>['--screenshots','--headless','--strict'].includes(f)),'Options','Unknown Studio flag');
    browser = await Browser.launch({browser:name, origins:[origin],dryRun:!!project?.checkpoint,strict:flow.strict || flags.includes('--strict'),
      approvals:{[origin]:(process.env.AW_APPROVALS || '').split(',')},headless:flags.includes('--headless'),
      downloadDir:project?.downloadDir,profile:example ? null : 'default'});
    app = await studio(browser,flow,{screenshots:flags.includes('--screenshots'),closeOnStop:true,
      rows:project?.rows,checkpoint:project?.checkpoint});
    if (example) await app.session.command({command:'set',name:'product',value:'Desk lamp'});
    browser.check();
    if (!flags.includes('--headless')) console.log('Keep the target browser window open while using Studio.');
    console.log('Open this private Studio URL in a separate local browser tab (Ctrl+C ends the session):');
    console.log(app.url);
    const reason = await Promise.race([
      once(process,'SIGINT').then(()=>'Interrupted (Ctrl+C)'),
      once(process,'SIGTERM').then(()=>'Terminated'),
      once(browser.signal,'abort').then(()=>'Target browser window was closed or disconnected'),
      once(app.server,'close').then(()=>'Session stopped or timed out')
    ]);
    console.log('Studio ended:', reason);
  } finally {
    app?.server.close();
    example?.server.close();
    await browser?.close();
  }
}

import { createInterface } from 'node:readline';
import { readFile, writeFile } from 'node:fs/promises';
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
      if (cmd === 'start' && !recorder) recorder = await page.record();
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
      console.log('Commands: start, pause, resume, save, cancel');
    }
  } finally { input.close(); await browser.close(); }
}

export async function studioCommand(name, path, flags) {
  const {demo,studio} = await import('../studio/server.mjs');
  const example = path ? null : await demo();
  let browser, app;
  try {
    const flow = validate(example ? example.flow : JSON.parse(await readFile(path,'utf8')));
    const origin = originOf(flow.url);
    check(flags.every(f=>['--screenshots','--headless','--strict'].includes(f)),'Options','Unknown Studio flag');
    browser = await Browser.launch({browser:name, origins:[origin],strict:flow.strict || flags.includes('--strict'),
      approvals:{[origin]:(process.env.AW_APPROVALS || '').split(',')},headless:flags.includes('--headless'),
      profile:example ? null : 'default'});
    app = await studio(browser,flow,{screenshots:flags.includes('--screenshots')});
    if (example) await app.session.command({command:'set',name:'product',value:'Desk lamp'});
    console.log('Open this private Studio URL in a separate local browser. Ctrl+C ends the session.');
    console.log(app.url);
    await Promise.race([once(process,'SIGINT'), once(process,'SIGTERM'), once(browser.signal,'abort'), once(app.server,'close')]);
  } finally {
    app?.server.close();
    example?.server.close();
    await browser?.close();
  }
}

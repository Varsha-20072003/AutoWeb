import { Browser, detect, windowControl } from './index.mjs';

async function main([command, ...args]) {
  const [name,url,prefix] = args.filter(v=>!v.startsWith('--'));
  if (command==='project') return (await import('./tools/project.mjs')).projectCommand(args);
  if (command==='secret') {
    if (args.length!==2 || !['set','delete'].includes(name)) throw Error('Use secret set NAME or secret delete NAME');
    return (await import('./tools/windows.mjs')).secret(name,url);
  }
  if (command === 'recovery') {
    const {recovery} = await import('./tools/checkpoint.mjs');
    if (![1,2,4].includes(args.length)) throw Error('Usage: recovery DIRECTORY [ID_AS_JSON [confirmed|prevented RECEIPT]]');
    const decision = args.length===4 ? {id:JSON.parse(args[1]),outcome:args[2],receipt:args[3]} :
      args.length===2 ? {id:JSON.parse(args[1])} : undefined;
    const report = recovery(args[0], decision);
    console.table(report.counts);
    console.table(args.length===2 ? report.records : report.records.filter(r=>r.status==='review'));
    return;
  }
  if (command === 'record' || command === 'studio') {
    const {recordCommand,studioCommand} = await import('./tools/commands.mjs');
    if (command === 'record') return recordCommand(name,url,prefix);
    return studioCommand(name ?? (process.platform === 'win32' ? 'edge' : 'chromium'),url,args.filter(v=>v.startsWith('--')));
  }
  if (command === 'doctor') {
    if (args.some(v=>v.startsWith('--') && !['--visible','--accessibility'].includes(v)))
      throw Error('Supported doctor options are --visible and --accessibility');
    if (!name && args.includes('--visible')) throw Error('Choose edge, chrome or chromium for a visible check');
    console.log('Node', process.version, process.platform, detect());
    if (args.includes('--accessibility')) {
      try { console.log('Accessibility', await windowControl()); }
      catch (e) { console.log('Optional accessibility adapter unavailable:', e.message); }
    }
    if (!name) return;
  } else if (command !== 'pick' || !name || !url) {
    throw new Error('Usage: node autoweb/cli.mjs doctor [edge|chrome|chromium] | pick <browser> <url> | record <browser> <url> [prefix] | studio [browser] [workflow.json|project] | project init|check|run|history|schedule|migrate | secret set|delete | recovery <directory>');
  }
  const browser = await Browser.launch({ browser:name, headless:command === 'doctor' && !args.includes('--visible'),
    profile:command === 'doctor' ? null : 'default' });
  const interrupt = () => browser.cancel();
  process.once('SIGINT', interrupt);
  try {
    if (command === 'doctor') {
      const tab = await browser.newPage();
      if (args.includes('--visible')) {
        console.log('Checking the visible browser window for three seconds. Keep it open.');
        await new Promise(resolve=>setTimeout(resolve,3000));
      }
      await tab.frameInfo();
      console.log('Connected to local DevTools');
    } else {
      const page = await browser.newPage();
      await page.goto(url);
      console.log('Hover, then click to inspect a control. Escape cancels.');
      console.log(await page.pick());
    }
  } finally {
    process.off('SIGINT', interrupt);
    await browser.close();
  }
}

main(process.argv.slice(2)).catch(error => { console.error(error.message); process.exitCode = 1; });

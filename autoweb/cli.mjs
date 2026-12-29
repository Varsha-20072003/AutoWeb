import { Browser, detect, windowControl } from './index.mjs';

async function main([command, ...args]) {
  const [name,url,prefix] = args.filter(v=>!v.startsWith('--'));
  if (command === 'record' || command === 'studio') {
    const {recordCommand,studioCommand} = await import('./tools/commands.mjs');
    if (command === 'record') return recordCommand(name,url,prefix);
    return studioCommand(name ?? (process.platform === 'win32' ? 'edge' : 'chromium'),url,args.filter(v=>v.startsWith('--')));
  }
  if (command === 'doctor') {
    console.log('Node', process.version, process.platform, detect());
    if (process.platform === 'win32') {
      try { console.log('Accessibility', await windowControl()); }
      catch (e) { console.log('Optional accessibility adapter unavailable:', e.message); }
    }
    if (!name) return;
  } else if (command !== 'pick' || !name || !url) {
    throw new Error('Usage: node autoweb/cli.mjs doctor [edge|chrome|chromium] | pick <browser> <url> | record <browser> <url> [prefix] | studio [browser] [workflow.json]');
  }
  const browser = await Browser.launch({ browser:name, headless:command === 'doctor',
    profile:command === 'doctor' ? null : 'default' });
  const interrupt = () => browser.cancel();
  process.once('SIGINT', interrupt);
  try {
    if (command === 'doctor') console.log('Connected to local DevTools');
    else {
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

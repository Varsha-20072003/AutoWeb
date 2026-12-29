import { createInterface } from 'node:readline';
import { Browser } from './browser.mjs';
import { Locator } from './locator.mjs';
import { check } from './transport.mjs';

import { operation } from './operation.mjs';
const running = new Map();
let browser, journal;
const tabs = new Map();
const pageMethods = new Set(['goto','title','url','back','forward','reload','waitFor','waitForUrl','waitForRequest',
  'waitForResponse','pick','screenshot','dialog','activate','close','download','scrollBy','suggest','extract','harvest','waitUntil','networkHistory','inspectNetwork']);
const locatorMethods = new Set(['click','doubleClick','rightClick','fill','clear','type','press','check','uncheck',
  'select','hover','scroll','dragTo','upload','screenshot','count','wait','html','attribute','text','value','checked','rows']);
function remember(page) {
  if (!tabs.has(page.id)) {
    tabs.set(page.id, page);
    page.signal.addEventListener('abort', () => tabs.delete(page.id), { once: true });
  }
  return page.id;
}
async function dispatch({ method, args = [], pageId, spec }) {
  if (method === 'recovery') return (await import('../tools/checkpoint.mjs')).recovery(...args);
  if (['prepareRows','migrate','renderReport'].includes(method)) {
    const api=await import('../index.mjs');
    return api[method](...args);
  }
  if (method === 'generate') {
    const {generate} = await import('../tools/workflow.mjs');
    return generate(...args);
  }
  if (method === 'launch') {
    if (args[0].log) args[0].log = event => process.stderr.write(JSON.stringify(event) + '\n');
    browser = await Browser.launch(args[0]);
    return;
  }
  if (method === 'runWorkflow') return browser.runWorkflow(...args);
  if (method === 'journalOpen') {
    const { Journal } = await import('../tools/checkpoint.mjs');
    check(!journal, 'Checkpoint', 'One batch at a time per session');
    journal = new Journal(...args, browser.policy.dryRun);
    return {pending:journal.pending, results:journal.results};
  }
  if (method === 'journalBegin') return journal.begin(...args);
  if (method === 'journalFinish') return journal.finish(...args);
  if (method === 'journalClose' || method === 'closeBrowser') {
    journal?.close();
    journal = undefined;
    if (method === 'journalClose') return;
  }
  if (method === 'closeBrowser') return browser?.close();
  if (method === 'disconnect') return browser.disconnect();
  if (method === 'cancel') return browser.cancel();
  if (method === 'preview') return browser.preview;
  if (method === 'newPage') return remember(await browser.newPage(...args));
  if (method === 'pages') return (await browser.pages()).map(remember);
  const page = tabs.get(pageId);
  check(page, 'Page', 'Unknown page');
  if (method === 'record') { await page.record(...args); return; }
  if (method==='switchRecording') return page.recorder.switchTo(tabs.get(args[0]));
  if (['pause','resume','stop'].includes(method)) {
    check(page.recorder, 'Recording','Start a recording first');
    return page.recorder[method]();
  }
  const locator = description => new Locator(page, description);
  if (spec) {
    if (method === 'collect') {
      if (args[0].next) args[0].next = locator(args[0].next);
      return (await import('../tools/data.mjs')).collect(locator(spec), args[0]);
    }
    check(locatorMethods.has(method), 'Method', 'Unknown locator command');
    if (method === 'dragTo') args[0] = locator(args[0]);
    return locator(spec)[method](...args);
  }
  check(pageMethods.has(method), 'Method', 'Unknown page command');
  if (method === 'download') args[0] = locator(args[0]);
  if (method === 'close') tabs.delete(pageId);
  if (method.startsWith('waitFor') && args[1]?.trigger) args[1].trigger = locator(args[1].trigger);
  return page[method](...args);
}
const input = createInterface({ input:process.stdin, crlfDelay:Infinity });
let starting;
input.on('line', async line => {
  let id;
  try {
    const request = JSON.parse(line);
    id = request.id;
    if (request.method === 'cancelRequest') {
      const pending = running.get(request.args[0]);
      pending?.controller.abort();
      await pending?.task.catch(()=>{});
      process.stdout.write(JSON.stringify({id,result:true})+'\n');
      return;
    }
    const controller = new AbortController();
    const task = operation({signal:controller.signal},()=>dispatch(request));
    running.set(id,{controller,task});
    if (request.method === 'launch') starting = task;
    const result = await task;
    process.stdout.write(JSON.stringify({ id, result }) + '\n');
  } catch (error) {
    process.stdout.write(JSON.stringify({ id, error: { code:error.code || error.name, message:error.message, outcome:error.outcome } }) + '\n');
  } finally { running.delete(id); }
});
input.on('close', async () => {
  await starting?.catch(() => {});
  journal?.close();
  if (browser && !browser.detached && !browser.ended) await browser.close();
});

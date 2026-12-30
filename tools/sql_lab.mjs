// Python owns the input and output files. No SQL, DOM or result data in logs.
import { createInterface } from 'node:readline';
import { setTimeout as delay } from 'node:timers/promises';
import { pathToFileURL } from 'node:url';
import { Browser } from '../autoweb/core.mjs';
import { findLab, labOrigin, snapshot } from './sql_lab_check.mjs';

class Stop extends Error {}
function requireThat(ok, message) { if (!ok) throw new Stop(message); }

// Bind to a single document in the page's main world. Only this world has the
// Ace editor API. Navigation destroys the handle. No application store access.
function editorSession(origin) {
  const visible=el=>el.getClientRects().length && el.checkVisibility({visibilityProperty:true}) &&
    !el.closest('[hidden],.ant-tabs-tabpane-inactive');
  const all=(root,css)=>[...root.querySelectorAll(css)].filter(visible);
  const one=list=>list.length===1 ? list[0] : null;
  const label=el=>el.textContent.trim().replace(/\s+/g,' ');
  const enabled=el=>el && !el.disabled && el.getAttribute('aria-disabled')!=='true' &&
    !el.closest('[inert],.ant-btn-disabled,.ant-dropdown-menu-item-disabled');
  const ctrl=(root,css)=>all(root,css).filter(el=>!el.closest(
    'table,[role=grid],[role=row],.ReactVirtualized__Grid,pre,code,.ace_editor'));
  const panelFor=tab=>tab && document.getElementById(tab.getAttribute('aria-controls'));
  const norm=s=>s.replace(/\r\n?/g,'\n');
  const fail=reason=>({fail:reason});
  let tabs,oldIds,activeId,sql,limit,submitted=false,link;
  const oldExports=new Set();
  const exportsIn=root=>ctrl(root,'a[href],button').filter(el=>
    el.matches('[data-test=export-csv-button],[data-test=download-csv]') ||
    /^(?:download (?:to |as )?csv|export (?:to |as )?csv|csv)$/i.test(label(el)));
  const numeric=s=>s.replace(/[,\s]/g,'');
  return (op,value)=>{
    if (location.origin!==origin || !/\/(?:sqllab|sql-lab)\/?$/i.test(location.pathname) ||
        location.username || location.password || all(document,'input[type=password]').length) return fail('site');
    if (all(document,'[role=dialog][aria-modal=true],.ant-modal-content').length)
      return fail('dialog');
    if (op==='new') {
      const add=one(ctrl(document,'button,[role=button]').filter(el=>
        el.matches('.ant-tabs-nav-add,.ant-tabs-tab-add,[data-test=add-tab],[data-test=add-query-tab]') ||
        /^new (?:query|tab)$/i.test(el.getAttribute('aria-label') || label(el))));
      if (!enabled(add)) return fail('new');
      tabs=add.closest('[role=tablist],.ant-tabs-nav,.ant-tabs');
      if (!tabs) return fail('new');
      const entries=[...tabs.querySelectorAll('[role=tab]')];
      oldIds=entries.map(el=>el.getAttribute('aria-controls'));
      if (!entries.length || oldIds.some(id=>!id) ||
          !one(entries.filter(el=>el.getAttribute('aria-selected')==='true'))) return fail('new');
      for (const el of document.querySelectorAll('a[href]')) oldExports.add(el.href);
      add.click();
      return true;
    }
    if (!tabs?.isConnected) return fail('tab');
    const active=one(all(tabs,'[role=tab][aria-selected=true]'));
    const panel=panelFor(active);
    if (!panel || !visible(panel) || oldIds.includes(panel.id)) return activeId ? fail('tab') : null;
    if (activeId && activeId!==panel.id) return fail('tab');
    const ace=one(all(panel,'.ace_editor:not(.ace_autocomplete)'));
    const editor=ace?.env?.editor;
    if (!editor || editor.getReadOnly?.()) return activeId ? fail('editor') : null;
    if (op==='fresh') {
      const current=norm(editor.getValue()).trim();
      if (current && !/^(?:-- Note: Unless you save your query,[^\n]*\n\s*)?SELECT \.\.\.$/i.test(current))
        return fail('occupied');
      if (exportsIn(panel).length) return fail('stale');
      activeId=panel.id;
      sql=value.sql;
      limit=value.limit;
      editor.setValue(sql,-1);
      return true;
    }
    if (!activeId || norm(editor.getValue())!==sql) return fail('changed');
    const buttons=ctrl(panel,'button');
    const readLimit=el=>{
      const number=el.querySelector('.limitDropdown');
      return number ? numeric(label(number)) : numeric(label(el)).match(/^limit:?(\d+)$/i)?.[1];
    };
    const trigger=one(buttons.filter(el=>readLimit(el)));
    if (op==='limit') {
      if (!enabled(trigger)) return fail('limit');
      trigger.click();
      return true;
    }
    if (op==='choose') {
      const menus=all(document,'[role=menu],.ant-dropdown-menu').filter(menu=>
        all(menu,'[role=menuitem],.ant-dropdown-menu-item').filter(el=>/^\d+$/.test(numeric(label(el)))).length>=2);
      const menu=one(menus);
      if (!menu) return null;
      const item=one(all(menu,'[role=menuitem],.ant-dropdown-menu-item')
        .filter(el=>numeric(label(el))===String(limit)));
      if (!enabled(item)) return fail('limit');
      item.click();
      return true;
    }
    const correct=trigger && readLimit(trigger)===String(limit);
    if (op==='verified') return !!correct;
    if (op==='select') {
      if (!correct) return fail('limit');
      editor.focus();
      editor.selectAll();
      return true;
    }
    if (op==='ready' || op==='run') {
      if (!correct) return fail('limit');
      if (submitted || exportsIn(panel).length) return fail('stale');
      if (norm(editor.getSelectedText())!==sql) return fail('selection');
      const run=one(buttons.filter(el=>/^run (?:selection|selected(?: query| text| sql)?)$/i.test(label(el))));
      if (!enabled(run)) return null;
      if (op==='run') {
        // Check and dispatch together. Never fall back to plain Run.
        submitted=true;
        run.click();
      }
      return true;
    }
    if (op==='result') {
      if (!submitted) return fail('stale');
      const results=one(ctrl(panel,'[role=tab]').filter(el=>/^results$/i.test(label(el))));
      const area=panelFor(results);
      if (!area || !panel.contains(area) || !visible(area) || results.getAttribute('aria-selected')!=='true') return null;
      if (all(area,'.ant-alert-error,[data-test=error-message],.alert-danger').length) return fail('query');
      if (all(area,'.ant-alert-warning,.ant-alert-info,[role=alert]').some(el=>
        /no (?:rows|data|results)|returned (?:no|zero|0) rows|query was stopped/i.test(label(el)))) return fail('empty');
      if (buttons.some(el=>/^stop(?: query)?$/i.test(label(el))) ||
          all(area,'[aria-busy=true],.ant-spin-spinning,[role=progressbar]').length) return null;
      const links=exportsIn(area);
      if (!links.length) return null;
      const el=one(links);
      if (!enabled(el) || !el.matches('a[href]') || oldExports.has(el.href)) return fail('stale');
      const url=new URL(el.href);
      if (url.origin!==origin || url.username || url.password ||
          !/\/(?:sqllab\/export|superset\/csv)\/[\w.-]+\/?$/.test(url.pathname) ||
          url.search || url.hash) return fail('export');
      const echoes=all(area,'pre code,code').filter(el=>!el.closest('table,[role=grid],[role=row]'));
      if (echoes.length && !echoes.some(el=>norm(el.textContent).trim()===sql)) return fail('mismatch');
      if (link && link!==el.href) return fail('stale');
      link=el.href;
      return {url:link,selector:'#'+CSS.escape(area.id)+' a[href="'+CSS.escape(el.getAttribute('href'))+'"]'};
    }
    return fail('site');
  };
}

const reasons={
  dialog:'A site dialog is open. Review it in SQL Lab before trying again.',
  site:'The SQL Lab site or login changed.', new:'Could not identify one New tab button and query tab list.',
  tab:'The active SQL Lab query tab changed.', editor:'The Ace editor is unavailable.',
  occupied:'The new query tab contains unexpected text. Left it unchanged.',
  changed:'The editor no longer contains exactly the supplied SQL.',
  selection:'Could not verify the complete Ace selection and Run selection button.',
  limit:'Could not confirm the exact LIMIT preset.', stale:'Existing or ambiguous CSV result. Refusing to use it.',
  empty:'SQL Lab returned no rows or the query was stopped.',
  query:'SQL Lab reported a query error. Review Results locally.',
  mismatch:'The displayed result SQL differs from the request.',
  export:'Could not verify the SQL Lab CSV link on this site.'
};

async function waitFor(test,ms,reason) {
  const end=Date.now()+ms;
  do {
    const value=await test();
    if (value) return value;
    await delay(ms>30000 ? 350 : 100);
  } while (Date.now()<end);
  throw new Stop(reason);
}

export async function runPage(page,job,ask,say=console.error) {
  const {sql,limit,timeout}=job;
  const origin=labOrigin(await page.url());
  requireThat(origin && (!job.origin || origin===job.origin) &&
    (!job.url || origin===labOrigin(job.url)),reasons.site);
  await page.activate();
  const {result}=await page.send('Runtime.evaluate',{
    expression:'('+editorSession.toString()+')('+JSON.stringify(origin)+')'
  });
  requireThat(result.type==='function' && result.objectId,reasons.site);
  const action=async (op,value=null)=>{
    const response=await page.send('Runtime.callFunctionOn',{
      objectId:result.objectId, functionDeclaration:'function(op,v){return this(op,v)}',
      arguments:[{value:op},{value}],returnByValue:true
    });
    const state=response.result.value;
    requireThat(!response.exceptionDetails && state!==undefined,'The editor changed or does not support this action.');
    if (state?.fail) throw new Stop(reasons[state.fail] || reasons.site);
    return state;
  };
  const setLimit=async()=>{
    await action('limit');
    await waitFor(()=>action('choose'),6000,reasons.limit);
    await waitFor(()=>action('verified'),6000,reasons.limit);
  };
  let attempted=false;
  try {
    await action('new');
    await waitFor(()=>action('fresh',{sql,limit}),20000,'No fresh editable SQL Lab tab appeared. Check Ace and New tab.');
    await setLimit();
    await action('select');
    await waitFor(()=>action('ready'),6000,reasons.selection);
    say('Verified the new query tab, complete selection and LIMIT '+limit+'.');
    if (job.prepare) { say('Preparation complete. No query submitted.'); return; }
    if (!job.yes) requireThat(await ask('Review SQL, database, catalog and schema in the new tab. Type run to submit once, Enter to cancel.')==='run','Cancelled before Run.');
    requireThat(await action('ready'),reasons.selection);
    attempted=true;
    requireThat(await action('run'),reasons.selection);
    say('Submitted once. Waiting for a new Download to CSV link in Results.');
    const file=await waitFor(()=>action('result'),timeout,'No verified CSV appeared. Check Results, empty rows and export permission.');
    await page.download(page.locator(file.selector),'result.csv',{timeout,expectedUrl:file.url});
    try {
      if (!await action('verified')) await setLimit();
    } catch {
      say('CSV received. Could not restore the post-run LIMIT. Every new run sets it again.');
    }
  } catch (error) {
    if (attempted) say('Check SQL Lab history before retrying. AutoWeb will not resubmit.');
    throw error;
  } finally {
    await page.send('Runtime.releaseObject',{objectId:result.objectId}).catch(()=>{});
  }
}

async function choosePage(app,job,ask,say) {
  const origin=job.url && labOrigin(job.url);
  if (job.url) {
    const page=await app.newPage();
    await page.send('Network.disable');
    await page.activate();
    await page.goto(job.url);
    if (job.yes) {
      await waitFor(()=>snapshot(page,origin),20000,'Sign in and open SQL Lab interactively first.');
      await waitFor(()=>page.evaluate(()=>!!document.querySelector('.ace_editor')),20000,'No editor. Check sign-in.');
      return {page,origin};
    }
  }
  say('Use the AutoWeb browser. Open SQL Lab, sign in and check the database, catalog and schema.');
  say('Complete any sync prompt yourself. Keep only one SQL Lab page. Do not run other downloads.');
  while (!app.signal.aborted) {
    const input=await ask('Enter to find SQL Lab, n for a new window, q to quit.');
    if (input==='q') throw new Stop('Cancelled.');
    if (app.signal.aborted) break;
    if (input==='n') {
      const page=await app.newPage({newWindow:true});
      await page.send('Network.disable');
      await page.activate();
      continue;
    }
    const found=await findLab(app,origin);
    if (found.status!=='ready') {
      say(found.status==='multiple' ? 'Several SQL Lab pages. Keep one after saving your work.' :
        'No ready SQL Lab page. Finish login and open the approved SQL Lab page in this browser.');
      continue;
    }
    if (await ask('Check '+found.origin+' in the browser. Enter to place SQL in a NEW query tab, q to cancel.')!=='')
      throw new Stop('Cancelled.');
    requireThat(labOrigin(await found.page.url())===found.origin,reasons.site);
    return {page:found.page,origin:found.origin};
  }
  throw new Stop('Browser closed.');
}

async function execute(job,ask,say) {
  if (job.url) {
    const url=labOrigin(job.url) && new URL(job.url);
    requireThat(url && !url.search && !url.hash && !job.url.includes('\\'),
      'Use a clean HTTPS address ending in /sqllab/ or /sql-lab/ without credentials, parameters or fragments.');
  }
  requireThat(!job.yes || job.url,'Specify the approved URL for automatic mode.');
  if (job.reuse) say('Using the dedicated AutoWeb SQL Lab profile. Sign-ins and site data may persist.');
  for (;;) {
    let app,started=false;
    try {
      app=await Browser.launch({browser:job.browser,profile:job.reuse?'sql-lab':null,headless:false,
        timeout:20000,launchTimeout:120000,downloadDir:job.prepare?undefined:job.folder});
      const {page,origin}=await choosePage(app,job,ask,say);
      started=true;
      return await runPage(page,{...job,origin},ask,say);
    } catch (error) {
      if (started || job.yes || (app && !app.signal.aborted)) throw error;
      say('Browser closed or unavailable. Stop if blocked by your organization. Check other open AutoWeb sessions.');
    } finally {
      if (app) await app.close();
    }
    if (await ask('Type r to reopen the browser, Enter to stop.')!=='r') throw new Stop('Stopped.');
  }
}

async function main() {
  const reader=createInterface({input:process.stdin,terminal:false});
  const lines=reader[Symbol.asyncIterator]();
  const read=async()=>{
    const line=await lines.next();
    requireThat(!line.done,'Input closed.');
    return JSON.parse(line.value);
  };
  try {
    await execute(await read(),prompt=>{
      console.log(JSON.stringify({ask:prompt}));
      return read();
    },console.error);
  } finally { reader.close(); }
}

if (process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  main().catch(error=>{
    console.error(error instanceof Stop ? error.message :
      'Browser or download failed. Check the active SQL Lab page, site permissions and download settings.');
    process.exitCode=1;
  });
}

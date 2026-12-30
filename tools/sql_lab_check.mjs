// Inspect only a matching SQL Lab tab in the browser launched by this command.
import { readFileSync } from 'node:fs';
import { createInterface } from 'node:readline/promises';
import { setTimeout as delay } from 'node:timers/promises';
import { pathToFileURL } from 'node:url';
import { Browser } from '../autoweb/core.mjs';

const spec=JSON.parse(readFileSync(new URL('./sql_lab_controls.json',import.meta.url),'utf8'));

// Runs in AutoWeb's isolated world. No SQL, selected text, HTML, element
// names, result values or URLs are returned, even for unknown controls.
function inspect(expected, spec, menuOnly) {
  if (location.origin!==expected || !/\/(?:sqllab|sql-lab)\/?$/i.test(location.pathname)) return null;
  // Editors often hide visible selection highlights from screen readers.
  const visible=el=>el.getClientRects().length && el.checkVisibility({visibilityProperty:true}) &&
    !el.closest('[hidden],.ant-tabs-tabpane-inactive');
  const controls=css=>[...document.querySelectorAll(css)].filter(visible);
  if (controls('input[type=password]').length) return null;
  const counts=menuOnly ? [] : Object.entries(spec.selectors).map(([name,css])=>{
    // Editor input surfaces may intentionally be transparent or zero-sized.
    const matches=name.endsWith('Input') ? [...document.querySelectorAll(css)].filter(el=>
      visible(el.closest('.ace_editor,.monaco-editor,.cm-editor,.CodeMirror') || el)) : controls(css);
    return Math.min(matches.length,2);
  });
  const excluded='table,[role=grid],[role=treegrid],[role=row],pre,code,[contenteditable],'+
    '.monaco-editor,.ace_editor,.cm-editor,.CodeMirror,.ReactVirtualized__Grid';
  const labelNodes=menuOnly ? [] : controls('button,a,label,[role=button],[role=tab],.ant-dropdown-trigger,.control-label')
    .filter(el=>!el.closest(excluded));
  const normalize=s=>s?.trim().replace(/\s+/g,' ') || '';
  const labels=menuOnly ? [] : Object.values(spec.labels).map(pattern=>{
    const re=new RegExp(pattern,'i');
    const matches=labelNodes.filter(el=>re.test(normalize(el.getAttribute('aria-label'))) ||
      re.test(normalize(el.textContent)));
    if (matches.length!==1) return matches.length ? 'multiple' : 'absent';
    const el=matches[0];
    if (el.matches('button')) return 'button';
    if (el.matches('a')) return 'link';
    if (el.matches('[role=tab]')) return 'tab';
    if (el.matches('[role=button]')) return 'role-button';
    if (el.matches('.ant-dropdown-trigger')) return 'trigger';
    return 'label';
  });
  const kinds=['[role=menuitem]','[role=option]','.ant-dropdown-menu-item','.ant-select-item-option',
    '.dropdown-menu li','[role=menu] button'];
  let menu=0, options=spec.limits.map(()=>false);
  for (const [i,selector] of kinds.entries()) {
    const groups=new Map();
    for (const el of controls(selector)) {
      if (el.closest(excluded)) continue;
      const parent=el.closest('[role=menu],[role=listbox],.ant-dropdown-menu,.dropdown-menu') || el.parentElement;
      if (!groups.has(parent)) groups.set(parent,new Set());
      groups.get(parent).add(normalize(el.textContent).replace(/[\s,]/g,''));
    }
    for (const values of groups.values()) {
      const found=spec.limits.map(n=>values.has(String(n)));
      if (found.filter(Boolean).length>=2 && found.filter(Boolean).length>options.filter(Boolean).length) {
        menu=i+1;
        options=found;
      }
    }
  }
  return {counts,labels,menu,options};
}

export function labOrigin(address) {
  if (!URL.canParse(address)) return null;
  const url=new URL(address);
  if (url.username || url.password) return null;
  if (url.protocol!=='https:' && !(url.protocol==='http:' && url.hostname==='127.0.0.1')) return null;
  return /\/(?:sqllab|sql-lab)\/?$/i.test(url.pathname) ? url.origin : null;
}

export async function snapshot(page,expected,menuOnly=false) {
  const origin=labOrigin(await page.url());
  if (!origin || (expected && expected!==origin)) return null;
  return page.evaluate(inspect,[origin,spec,menuOnly]);
}

export async function findLab(app,expected) {
  // Filter before attaching. In particular, ignore extension, welcome and SSO tabs.
  const candidates=await app.pages({urlFilter:address=>{
    const origin=labOrigin(address);
    return !!origin && (!expected || origin===expected);
  }});
  for (const page of candidates) await page.send('Network.disable');
  if (candidates.length!==1) return {status:candidates.length?'multiple':'missing'};
  const page=candidates[0];
  const origin=labOrigin(await page.url());
  if (!origin || (expected && expected!==origin)) return {status:'missing'};
  const base=await snapshot(page,origin);
  return base ? {status:'ready',page,origin,base} : {status:'loading'};
}

export async function watchLimit(page,origin,ms=25000) {
  const end=Date.now()+ms;
  do {
    const view=await snapshot(page,origin,true);
    if (!view) throw Error('Changed document');
    if (view.menu) {
      // Wait for the rest of an animated menu to appear.
      await delay(250);
      const next=await snapshot(page,origin);
      if (next?.menu) return next;
    }
    await delay(350);
  } while (Date.now()<end);
  return null;
}

async function collect(app,ask,say) {
  const prompt=text=>ask(text,app.signal);
  let origin;
  say('Use the browser AutoWeb opened. Complete any Edge prompt yourself. Never run a query here.');
  say('In that browser press Ctrl+L (even on a File not found tab) or Ctrl+T, open SQL Lab and sign in.');
  say('Any tab or window of this AutoWeb session works. Your ordinary browser session is separate.');
  say('Show Results if already available. Leave unrelated tabs and existing queries alone.');
  for (;;) {
    const action=await prompt('Enter to find SQL Lab, n for a new window in this session, q to quit. ');
    if (action==='q') return null;
    try {
      if (action==='n') {
        const blank=await app.newPage({newWindow:true});
        await blank.send('Network.disable');
        await blank.activate();
        say('Open SQL Lab in the new blank window and return here.');
        continue;
      }
      const match=await findLab(app,origin);
      if (match.status!=='ready') {
        if (match.status==='multiple') say('Several SQL Lab tabs match. Keep only one open in this session after saving your work.');
        else if (match.status==='loading') say('Finish sign-in and wait for the editor to load, then try again.');
        else say('No matching HTTPS /sqllab/ or /sql-lab/ page here. Use n if you are unsure which window to use.');
        continue;
      }
      const {base,page}=match;
      origin=match.origin;
      say('Found SQL Lab. Optional selection check: open a new query editor inside the site.');
      say('Type SELECT 1 and highlight it. Do not run it.');
      const choice=await prompt('Enter to inspect the selection, s to skip or q to cancel. ');
      if (choice==='q') return null;
      const selection=choice==='s' ? null : await snapshot(page,origin);
      if (!selection && choice!=='s') {
        say('The SQL Lab page changed. Return to the original site and repeat the check.');
        continue;
      }
      say('Press Enter HERE first, then open the LIMIT dropdown and leave it open.');
      let limits=null;
      while (!limits) {
        const command=await prompt('Enter to watch for 25 seconds, s to skip or q to cancel. ');
        if (command==='q') return null;
        if (command==='s') break;
        limits=await watchLimit(page,origin);
        if (!limits) say('No supported limit menu detected. Try again or skip.');
      }
      if (limits) say('Limit menu detected.');
      return {base,selection,limits};
    } catch (error) {
      if (app.signal.aborted || error.code==='Disconnected' || error.code==='ERR_USE_AFTER_CLOSE') throw error;
      // Losing one tab must never close the browser or end the diagnostic.
      if (error.code==='Timeout') say('Browser is busy. Finish any browser prompt and try again.');
      else say('Could not read that tab. Check sign-in or open a new SQL Lab tab in this session and retry.');
    }
  }
}

export async function runCheck(browser,ask,say,launch=options=>Browser.launch(options)) {
  let profile=null;
  if (browser==='edge') {
    say('Edge can reuse a separate AutoWeb profile to remember setup prompts. It can retain sign-in data.');
    say('Use it only if permitted. This does not change sync settings or access your regular Edge profile.');
    const choice=await ask('Type p for the reusable SQL Lab profile, Enter for temporary or q to quit. ');
    if (choice==='q') return null;
    if (choice==='p') profile='sql-lab';
  }
  for (;;) {
    let app;
    try {
      say('Opening '+browser+'. If a browser setup prompt appears, handle it in that window.');
      app=await launch({browser,profile,dryRun:true,headless:false,launchTimeout:120000});
      // No renderer calls during first-run UI. Inspect only after the user asks.
      return await collect(app,ask,say);
    } catch (error) {
      if (error.code==='ERR_USE_AFTER_CLOSE') return null;
      if (error.code==='Profile') say('This AutoWeb profile is in use. Finish the previous check first.');
      else if (app?.ended) say('The browser process exited. The previous session is no longer connected.');
      else if (app?.signal.aborted || error.code==='Disconnected') say('The browser connection ended.');
      else if (error.code==='Launch' || error.code==='Browser' || error.code==='Runtime') say(error.message);
      else if (error.code==='Timeout') say('Browser startup timed out while waiting for local DevTools.');
      else say('Could not start the check. Verify the installation and local browser permissions.');
    } finally {
      if (app) await app.close();
    }
    say('If your organization blocked the launch, stop and contact IT.');
    if (await ask('Type r to reopen '+browser+' with the same profile choice, or Enter to stop. ')!=='r') return null;
  }
}

async function main(browser) {
  const cli=createInterface({input:process.stdin,output:process.stderr,terminal:false});
  const ask=async (text,signal)=>(await cli.question(text,{signal})).trim().toLowerCase();
  try {
    const result=await runCheck(browser,ask,message=>console.error(message));
    if (result) process.stdout.write(JSON.stringify(result));
  } finally {
    cli.close();
  }
}

if (process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  main(process.argv[2]).catch(()=>{
    console.error('SQL Lab check stopped. Check the browser, sign-in and active SQL Lab tab.');
    process.exitCode=1;
  });
}

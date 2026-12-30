// Inspect only the tab created by this command. Keep all site data in the tab.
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

export async function snapshot(page,expected,menuOnly=false) {
  const url=new URL(await page.url());
  if (url.protocol!=='https:' && !(url.protocol==='http:' && url.hostname==='127.0.0.1')) return null;
  const origin=expected ?? url.origin;
  if (url.origin!==origin || !/\/(?:sqllab|sql-lab)\/?$/i.test(url.pathname)) return null;
  return page.evaluate(inspect,[origin,spec,menuOnly]);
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

async function main(browser) {
  const app=await Browser.launch({browser,profile:null,dryRun:true,headless:false});
  const cli=createInterface({input:process.stdin,output:process.stderr,terminal:false});
  const ask=async prompt=>(await cli.question(prompt,{signal:app.signal})).trim().toLowerCase();
  try {
    const page=await app.newPage();
    await page.send('Network.disable');
    await page.activate();
    console.error('Open the approved SQL Lab address in the active blank tab. Sign in manually there.');
    console.error('Show Results if already available. Leave existing queries alone. Do not click Run or Download.');
    let base,origin;
    while (!base) {
      if (await ask('When SQL Lab is ready, return here and press Enter (q to cancel). ')==='q') return;
      origin=new URL(await page.url()).origin;
      base=await snapshot(page,origin);
      if (!base) console.error('Finish sign-in in the same tab. Expected an HTTPS /sqllab/ or /sql-lab/ page.');
    }
    console.error('Optional selection check: open a fresh SQL query tab inside SQL Lab.');
    console.error('Type SELECT 1 and highlight it in the editor. Do not run it.');
    const choice=await ask('Press Enter to inspect the selection, s to skip or q to cancel. ');
    if (choice==='q') return;
    const selection=choice==='s' ? null : await snapshot(page,origin);
    if (!selection && choice!=='s') throw Error('Changed document');
    console.error('Next, press Enter HERE first, then open the LIMIT dropdown and leave it open.');
    let limits=null;
    while (!limits) {
      const action=await ask('Enter to watch for 25 seconds, s to skip or q to cancel. ');
      if (action==='q') return;
      if (action==='s') break;
      limits=await watchLimit(page,origin);
      if (!limits) console.error('No supported limit menu detected. Try again or skip.');
    }
    if (limits) console.error('Limit menu detected.');
    process.stdout.write(JSON.stringify({base,selection,limits}));
  } finally {
    cli.close();
    await app.close();
  }
}

if (process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  main(process.argv[2]).catch(()=>{
    console.error('SQL Lab check stopped. Check the browser, sign-in and active SQL Lab tab.');
    process.exitCode=1;
  });
}

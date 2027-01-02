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
  let before,current,sql,limit,submitted=false,link,stage;
  const oldExports=new Set();
  const pool=[];
  const exportsIn=root=>ctrl(root,'a[href],button').filter(el=>
    el.matches('[data-test=export-csv-button],[data-test=download-csv]') ||
    /^(?:download (?:to |as )?csv|export (?:to |as )?csv|csv)$/i.test(label(el)));
  const numeric=s=>s.replace(/[,\s]/g,'');
  // SQL Lab nests Results and Query history tabs inside the query panel.
  // Start from the visible Ace editor and follow only its own navigation bar.
  const panelSelector='[role=tabpanel],.ant-tabs-tabpane';
  // Ant Design 5 also labels the close (x) buttons role=tab. They have no
  // panel and must never count as selected queries or candidate add buttons.
  const tabSelector='[role=tab]:not(.ant-tabs-tab-remove),.ant-tabs-tab-btn';
  const groupSelector='.ant-tabs,.SqlEditorTabs,[data-test=sql-editor-tabs]';
  const fields=tab=>[tab.id,tab.getAttribute('aria-controls'),tab.closest('[data-node-key]')?.dataset.nodeKey];
  function view() {
    const ace=one(all(document,'.ace_editor:not(.ace_autocomplete)'));
    const panel=ace?.closest(panelSelector);
    if (!panel || panel.getAttribute('aria-hidden')==='true') return null;
    const group=panel.closest(groupSelector);
    const bars=all(group || document,'[role=tablist],.ant-tabs-nav').filter(bar=>
      !panel.contains(bar) && (!group || bar.closest(groupSelector)===group));
    const related=bars.filter(bar=>[...bar.querySelectorAll(tabSelector)].some(tab=>
      (panel.id && tab.getAttribute('aria-controls')===panel.id) ||
      (tab.id && panel.getAttribute('aria-labelledby')===tab.id)));
    const bar=one(related) || one(bars);
    const entries=bar ? [...bar.querySelectorAll(tabSelector)] : [];
    const selected=one(entries.filter(tab=>tab.getAttribute('aria-selected')==='true')) ||
      one(entries.filter(tab=>tab.matches('.ant-tabs-tab-active .ant-tabs-tab-btn') &&
        tab.getAttribute('aria-selected')!=='false'));
    return {ace,panel,group,bar,entries,selected};
  }
  function addControl(view) {
    const {bar,group}=view;
    if (!bar) return null;
    const buttons=ctrl(group || bar,'button,[role=button]').filter(el=>
      (bar.contains(el) || (group && el.closest(groupSelector)===group &&
       el.closest('.ant-tabs-extra-content') && !el.closest(panelSelector))) &&
      !el.closest('[aria-hidden=true],.ant-tabs-nav-operations-hidden,.ant-tabs-tab-remove'));
    const candidates=buttons.filter(el=>el.matches(
      '.ant-tabs-nav-add,.ant-tabs-tab-add,[data-test=add-tab],[data-test=add-query-tab]') ||
      el.querySelector('[data-test=add-tab-icon],.anticon-plus,.anticon-plus-circle') ||
      /^new (?:query|tab)$/i.test(el.getAttribute('aria-label') || label(el)));
    // Some versions put role=button on the icon inside the actual button.
    return one([...new Set(candidates.map(el=>el.closest('button') || el))]);
  }
  function isFresh(v) {
    if (v.ace===before.ace || before.panels.has(v.panel) || (v.panel.id && before.ids.has(v.panel.id)))
      return false;
    if (before.bar && v.bar && v.bar!==before.bar && before.bar.isConnected) return false;
    if (!v.selected || before.entries.includes(v.selected)) return false;
    const controls=v.selected.getAttribute('aria-controls');
    if (controls && controls!==v.panel.id) return false;
    if (fields(v.selected).some((id,i)=>id && before.keys[i].has(id))) return false;
    // A new selected query header or a new panel linked to that header is
    // required. Never populate an old query on a mere selection change.
    return v.entries.length>before.entries.length || (v.panel.id && controls===v.panel.id);
  }
  return (op,value)=>{
    if (location.origin!==origin || !/\/(?:sqllab|sql-lab)\/?$/i.test(location.pathname) ||
        location.username || location.password || all(document,'input[type=password]').length) return fail('site');
    if (op!=='restore' && all(document,'[role=dialog][aria-modal=true],.ant-modal-content').length)
      return fail('dialog');
    const v=view();
    if (op==='start') {
      if (!v) return null;
      before={...v,panels:new Set(document.querySelectorAll(panelSelector)),ids:new Set(),
        keys:[0,1,2].map(i=>new Set(v.entries.map(tab=>fields(tab)[i])))};
      for (const panel of before.panels) if (panel.id) before.ids.add(panel.id);
      for (const tab of document.querySelectorAll(tabSelector)) {
        const id=tab.getAttribute('aria-controls');
        if (id) before.ids.add(id);
      }
      for (const el of document.querySelectorAll('a[href]')) oldExports.add(el.href);
      return true;
    }
    const matchesContext=context=>Object.entries(context || {}).every(([key,expected])=>{
      if (!['database','catalog','schema'].includes(key)) return false;
      const region=one(all(document,'[data-test="'+key+'-select"],[data-test="'+key+'"]'));
      const field=region && one(all(region,'.ant-select-selection-item'));
      return field && label(field)===expected;
    });
    if (op==='context') return matchesContext(value);
    if (op==='fresh' && pool.length) return !!v && isFresh(v);
    if (op==='new') {
      if (!v || v.panel!==before.panel || v.ace!==before.ace) return fail('tab');
      const add=addControl(v);
      if (!enabled(add)) return false;
      add.click();
      return true;
    }
    if (op==='pin') {
      if (!v?.selected || !v.panel.id || v.selected.getAttribute('aria-controls')!==v.panel.id ||
          !v.ace.env?.editor || !enabled(v.selected)) return fail('tab');
      if (pool.length) {
        if (!isFresh(v) || exportsIn(v.panel).length || pool.some(x=>x.panel===v.panel)) return fail('tab');
        const contents=norm(v.ace.env.editor.getValue()).trim();
        if (contents && !/^(?:-- Note: Unless you save your query,[^\n]*\n\s*)?SELECT \.\.\.$/i.test(contents))
          return fail('occupied');
      }
      const editor=v.ace.env.editor;
      pool.push({panel:v.panel,ace:v.ace,editor,tab:v.selected,initial:norm(editor.getValue())});
      return true;
    }
    if (op==='switch') {
      const lane=pool[value];
      if (!v || !pool.some(x=>x.panel===v.panel && x.tab===v.selected) ||
          !v.entries.includes(lane.tab) || !enabled(lane.tab) ||
          lane.tab.getAttribute('aria-controls')!==lane.panel.id) return fail('tab');
      if (lane.tab!==v.selected) lane.tab.click();
      return true;
    }
    if (op==='resume') {
      const lane=pool[value];
      if (v?.panel!==lane.panel || v.selected!==lane.tab) return null;
      if (v.ace!==lane.ace || v.ace.env.editor!==lane.editor ||
          norm(lane.editor.getValue())!==(lane.stage?.expected ?? lane.initial)) return fail('changed');
      current=lane;
      ({stage,submitted,sql,limit,link}=lane);
      return true;
    }
    if (op==='park') {
      if (!pool.includes(current) || v?.panel!==current.panel || v.selected!==current.tab) return fail('tab');
      Object.assign(current,{stage,submitted,sql,limit,link});
      return true;
    }
    if (pool.length && current && (v?.panel!==current.panel || v.selected!==current.tab)) return fail('tab');
    if (!v) return current ? fail('tab') : null;
    const {panel,ace}=v;
    const editor=ace.env?.editor;
    if (current && (current.panel!==panel || current.ace!==ace || current.editor!==editor)) return fail('tab');
    if (!editor || editor.getReadOnly?.()) return current ? fail('editor') : null;
    if (op==='fresh') return !!isFresh(v);
    if (op==='place') {
      if (!isFresh(v)) return fail('tab');
      const contents=norm(editor.getValue()).trim();
      if (contents && !/^(?:-- Note: Unless you save your query,[^\n]*\n\s*)?SELECT \.\.\.$/i.test(contents))
        return fail('occupied');
      if (exportsIn(panel).length) return fail('stale');
      current={panel,ace,editor};
      sql=value.sql;
      limit=value.limit;
      editor.setValue(sql,-1);
      return true;
    }
    const buttons=ctrl(panel,'button');
    const stopping=()=>buttons.some(el=>/^stop(?: query)?$/i.test(label(el)));
    const icon=kind=>v.selected?.querySelector('.anticon-'+kind+'-circle,[aria-label="'+kind+'-circle"]');
    const errorCss='.ant-alert-error,[data-test=error-message],.alert-danger';
    if (op==='results') {
      const tab=one(ctrl(panel,'[role=tab]').filter(el=>/^results$/i.test(label(el))));
      if (!enabled(tab) || stopping()) return fail('busy');
      if (tab.getAttribute('aria-selected')!=='true') tab.click();
      return true;
    }
    if (op==='append') {
      const results=one(ctrl(panel,'[role=tab]').filter(el=>/^results$/i.test(label(el))));
      if (!results || results.getAttribute('aria-selected')!=='true') return null;
      if (!v.selected || stage || stopping() || !editor.session?.insert ||
          !editor.selection?.setRange || !editor.getSelectionRange) return fail('busy');
      if (!current) current={panel,ace,editor};
      if (panel.id && v.selected.getAttribute('aria-controls') &&
          panel.id!==v.selected.getAttribute('aria-controls')) return fail('tab');
      // Keep pre-existing SQL in the editor. Only the appended range is selectable.
      const original=norm(editor.getValue());
      const previous=editor.getSelectionRange().clone();
      const row=editor.session.getLength()-1;
      const start={row,column:editor.session.getLine(row).length};
      const suffix='\n\n'+value.sql;
      const end=editor.session.insert(start,suffix);
      const inserted=previous.clone();
      inserted.setStart(start.row,start.column);
      inserted.setEnd(end.row,end.column);
      const range=inserted.clone();
      range.setStart(row+2,0);
      sql=value.sql;
      limit=value.limit;
      submitted=false;
      link=null;
      stage={original,expected:original+suffix,previous,inserted,range,exporting:value.exporting};
      return true;
    }
    if (!current || norm(editor.getValue())!==(stage ? stage.expected : sql)) return fail('changed');
    if (op==='restore') {
      if (!stage) return fail('changed');
      editor.session.remove(stage.inserted);
      editor.selection.setRange(stage.previous);
      const restored=norm(editor.getValue())===stage.original;
      stage=null;
      return restored || fail('changed');
    }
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
      if (stage) editor.selection.setRange(stage.range);
      else editor.selectAll();
      return true;
    }
    if (op==='ready' || op==='run') {
      if (!correct) return fail('limit');
      if (submitted || (!stage && exportsIn(panel).length)) return fail('stale');
      if (norm(editor.getSelectedText())!==sql) return fail('selection');
      const run=one(buttons.filter(el=>/^run (?:selection|selected(?: query| text| sql)?)$/i.test(label(el))));
      if (!enabled(run)) return null;
      if (op==='run') {
        if (!matchesContext(value)) return fail('context');
        // Check and dispatch together. Never fall back to plain Run.
        if (stage) {
          stage.success=icon('check');
          stage.failed=icon('close');
          stage.errors=new Set(all(panel,errorCss));
          for (const el of exportsIn(panel)) if (el.href) oldExports.add(el.href);
        }
        submitted=true;
        run.click();
      }
      return true;
    }
    if (op==='result') {
      if (!submitted) return fail('stale');
      // React may recycle the same status icon for running and success.
      if (stage && !icon('check')) stage.success=null;
      if (stage && !icon('close')) stage.failed=null;
      if (stopping()) return null;
      const failed=icon('close');
      if (stage && failed && stage.failed!==failed) return fail('query');
      const results=one(ctrl(panel,'[role=tab]').filter(el=>/^results$/i.test(label(el))));
      const area=panelFor(results);
      if (!area || !panel.contains(area) || !visible(area) || results.getAttribute('aria-selected')!=='true') return null;
      if (all(area,'[aria-busy=true],.ant-spin-spinning,[role=progressbar]').length) return null;
      const errors=all(area,errorCss);
      if (errors.some(el=>!stage?.errors.has(el))) return fail('query');
      if (errors.length) return null;
      const success=icon('check');
      const confirmed=stage && success && stage.success!==success;
      const empty=all(area,'.ant-alert-warning,.ant-alert-info,[role=alert]').some(el=>
        /no (?:rows|data|results)|returned (?:no|zero|0) rows|query was stopped/i.test(label(el)));
      if (empty && (!stage || confirmed)) return stage && !stage.exporting ? true : fail('empty');
      const links=exportsIn(area);
      if (!links.length) return confirmed && !stage.exporting ? true : null;
      const el=one(links);
      if (!enabled(el) || !el.matches('a[href]')) return fail('stale');
      if (oldExports.has(el.href)) return stage ? null : fail('stale');
      const url=new URL(el.href);
      if (url.origin!==origin || url.username || url.password ||
          !/\/(?:sqllab\/export|superset\/csv)\/[\w.-]+\/?$/.test(url.pathname) ||
          url.search || url.hash) return fail('export');
      const echoes=all(area,'pre code,code').filter(el=>!el.closest('table,[role=grid],[role=row]'));
      if (pool.length && (echoes.length!==1 || norm(echoes[0].textContent).trim()!==sql)) return fail('mismatch');
      if (echoes.length && !echoes.some(el=>norm(el.textContent).trim()===sql)) return fail('mismatch');
      if (stage && !confirmed && !echoes.length) return null;
      if (stage && !stage.exporting) return true;
      if (link && link!==el.href) return fail('stale');
      link=el.href;
      return {url:link,selector:'#'+CSS.escape(area.id)+' a[href="'+CSS.escape(el.getAttribute('href'))+'"]'};
    }
    return fail('site');
  };
}

const reasons={
  context:'Database, catalog or schema changed before Run. Check your SQL Lab profile.',
  busy:'The editor is busy or has no verified active query tab.',
  dialog:'A site dialog is open. Review it in SQL Lab before trying again.',
  site:'The SQL Lab site or login changed.', new:'Could not isolate the SQL Lab + button. Try interactive mode and choose m.',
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

async function waitFor(test,ms,reason,optional=false) {
  const end=Date.now()+ms;
  do {
    const value=await test();
    if (value) return value;
    await delay(ms>30000 ? 350 : 100);
  } while (Date.now()<end);
  if (optional) return false;
  throw new Stop(reason);
}

export async function runPage(page,job,ask,say=console.error,checkpoint) {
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
    const state=response.result?.value;
    requireThat(!response.exceptionDetails && state!==undefined,'The editor changed or does not support this action.');
    if (state?.fail) throw new Stop(reasons[state.fail] || reasons.site);
    return state;
  };
  const setLimit=async()=>{
    await action('limit');
    await waitFor(()=>action('choose'),6000,reasons.limit);
    await waitFor(()=>action('verified'),6000,reasons.limit);
  };
  const restoreLimit=async()=>{
    try {
      if (!await action('verified')) await setLimit();
    } catch {
      say('Could not restore the post-run LIMIT. Every new run sets it again.');
    }
  };
  let attempted=false;
  try {
    await waitFor(()=>action('start'),10000,'No single visible SQL Lab editor panel. Finish loading the editor.');
    if (job.parallel) {
      const width=job.parallel;
      requireThat(Number.isInteger(width) && width>=2 && width<=6 && job.each && !job.noExport &&
        job.steps?.every(s=>s.kind==='select' || (s.kind==='create' && !s.group && typeof checkpoint==='function')),reasons.site);
      const batches=[];
      for (const step of job.steps) {
        const last=batches.at(-1);
        if (step.group && last?.length<width && last[0].group===step.group) last.push(step);
        else batches.push([step]);
      }
      const count=batches.reduce((size,batch)=>Math.max(size,batch.length),1);
      const activate=async lane=>{
        await action('switch',lane);
        await waitFor(()=>action('resume',lane),6000,reasons.tab);
      };
      // Reserve the existing editor plus distinct empty editors before the first submission.
      await action('pin');
      for (let lane=1;lane<count;lane++) {
        await action('start');
        requireThat(await action('new'),reasons.new);
        await waitFor(()=>action('fresh'),6000,reasons.tab);
        await action('pin');
      }
      for (let lane=0;lane<count;lane++) {
        await activate(lane);
        await action('results');
        requireThat(await action('context',job.context),reasons.context);
      }
      const exports=new Set();
      for (const batch of batches) {
        const edited=new Set();
        const deadlines=[];
        try {
          for (const [lane,step] of batch.entries()) {
            await activate(lane);
            await action('results');
            await waitFor(()=>action('append',{sql:step.sql,limit,exporting:step.kind==='select'}),6000,reasons.editor);
            await action('park');
            edited.add(lane);
            await setLimit();
            await action('select');
            await waitFor(()=>action('ready'),6000,reasons.selection);
            if (step.kind==='create') await checkpoint(step.number,'pending');
            attempted=true;
            requireThat(await action('run',job.context),reasons.selection);
            deadlines.push(Date.now()+timeout);
            await action('park');
            say('Stage '+step.number+' submitted in editor '+(lane+1)+'.');
          }
          // Keep browser focus and downloads serial while SQL Lab runs the group concurrently.
          for (const [lane,step] of batch.entries()) {
            await activate(lane);
            const file=await waitFor(()=>action('result'),Math.max(1,deadlines[lane]-Date.now()),reasons.stale);
            if (step.kind==='create') {
              requireThat(file===true,reasons.stale);
              await checkpoint(step.number,'done');
            } else {
              requireThat(file?.url && !exports.has(file.url),reasons.stale);
              exports.add(file.url);
              await page.download(page.locator(file.selector),'stage-'+step.number+'.csv',{timeout,expectedUrl:file.url});
            }
            await restoreLimit();
            await action('restore');
            await action('park');
            edited.delete(lane);
            say('Stage '+step.number+' complete.');
          }
          attempted=false;
        } finally {
          for (const lane of edited) {
            try {
              await activate(lane);
              await action('restore');
              await action('park');
            } catch {
              say('The editor changed. Inspect the selection and Query history locally.');
            }
          }
        }
      }
      await activate(0);
      return;
    }
    if (job.steps) {
      await action('results');
      for (const step of job.steps) {
        const {number,kind}=step;
        const exporting=kind==='select' && (job.each || step===job.steps.at(-1)) && !job.noExport;
        if (job.context && Object.keys(job.context).length)
          requireThat(await action('context',job.context),'Database, catalog or schema does not match the configured profile.');
        say('Stage '+number+' '+kind.toUpperCase()+' | LIMIT '+limit);
        await waitFor(()=>action('append',{sql:step.sql,limit,exporting}),6000,reasons.editor);
        try {
          await setLimit();
          await action('select');
          await waitFor(()=>action('ready'),6000,reasons.selection);
          if (kind==='create') await checkpoint(number,'pending');
          attempted=true;
          requireThat(await action('run',job.context),reasons.selection);
          const result=await waitFor(()=>action('result'),timeout,'No fresh success signal. Check Query history.');
          if (kind==='create') await checkpoint(number,'done');
          attempted=false;
          if (exporting) {
            await page.download(page.locator(result.selector),job.each ? 'stage-'+number+'.csv' : 'result.csv',{timeout,expectedUrl:result.url});
          }
          say('Stage '+number+' complete.');
          if (step===job.steps.at(-1)) await restoreLimit();
        } finally {
          await action('restore');
        }
      }
      return;
    }
    // During layout the inline and overflow add buttons can both be visible.
    // 'new' returns false only before dispatch. A click is never retried.
    const clicked=!job.manual && await waitFor(()=>action('new'),2500,reasons.new,!job.yes);
    const fresh=()=>action('fresh');
    const missing='Could not verify a new SQL Lab editor. Existing tabs were left unchanged.';
    let ready=false;
    if (clicked) {
      say('Requested a new SQL Lab query tab. Waiting for its editor.');
      ready=await waitFor(fresh,job.yes?20000:8000,missing,!job.yes);
    }
    if (!clicked && !job.manual) say('No unique New tab button. The browser will stay open for manual setup.');
    while (!ready) {
      const answer=await ask('If needed, click the circled + at the right of the SQL Lab query tabs. Leave the new editor untouched. Enter to check, q to quit.');
      if (answer!=='') throw new Stop('Cancelled before Run.');
      ready=await waitFor(fresh,3000,missing,true);
      if (!ready) say(missing);
    }
    requireThat(await action('place',{sql,limit}),reasons.tab);
    await setLimit();
    await action('select');
    await waitFor(()=>action('ready'),6000,reasons.selection);
    say('Verified the new query tab, complete selection and LIMIT '+limit+'.');
    if (job.prepare) { say('Preparation complete. No query submitted.'); return; }
    if (!job.yes) requireThat(await ask('Review SQL, database, catalog and schema in the new tab. Type run to submit once, Enter to cancel.')==='run','Cancelled before Run.');
    requireThat(await action('ready'),reasons.selection);
    attempted=true;
    requireThat(await action('run',job.context),reasons.selection);
    say('Submitted once. Waiting for a new Download to CSV link in Results.');
    const file=await waitFor(()=>action('result'),timeout,'No verified CSV appeared. Check Results, empty rows and export permission.');
    await page.download(page.locator(file.selector),'result.csv',{timeout,expectedUrl:file.url});
    await restoreLimit();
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
    let page;
    if (job.steps) {
      const matches=await app.pages({urlFilter:address=>labOrigin(address)===origin &&
        new URL(address).pathname.replace(/\/$/,'')===new URL(job.url).pathname.replace(/\/$/,'')});
      requireThat(matches.length<=1,'Keep only one matching SQL Lab browser page in this AutoWeb profile.');
      page=matches[0];
    }
    if (!page) {
      const blanks=job.steps ? await app.pages({urlFilter:address=>address==='about:blank'}) : [];
      page=blanks[0] || await app.newPage();
      await page.send('Network.disable');
      await page.goto(job.url);
    } else await page.send('Network.disable');
    await page.activate();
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
    const choice=await ask('Check '+found.origin+'. Enter for a new SQL Lab query tab, m to open it yourself, q to cancel.');
    if (choice!=='' && choice!=='m') throw new Stop('Cancelled.');
    requireThat(labOrigin(await found.page.url())===found.origin,reasons.site);
    return {page:found.page,origin:found.origin,manual:choice==='m'};
  }
  throw new Stop('Browser closed.');
}

async function execute(job,ask,say,checkpoint) {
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
      app=await Browser.launch({browser:job.browser,profile:job.reuse?'sql-lab':null,headless:job.silent===true,
        timeout:20000,launchTimeout:120000,downloadDir:job.prepare || job.noExport ? undefined : job.folder});
      const {page,origin,manual}=await choosePage(app,job,ask,say);
      started=true;
      await runPage(page,{...job,origin,manual},ask,say,checkpoint);
      if (job.prepare && !job.yes && !app.signal.aborted)
        await ask('Review the selection and LIMIT in the browser. Enter to close without submitting.');
      return;
    } catch (error) {
      if (started && !job.yes && !app.signal.aborted && !error.message.startsWith('Cancelled')) {
        say(error instanceof Stop ? error.message : 'Unable to complete the browser action.');
        await ask('Review the browser before closing. Do not click Run. Enter to close.');
        throw new Stop('Check stopped.');
      }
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
    },message=>{
      console.error(message);
      const match=/^Stage (\d+) (submitted|complete|SELECT|CREATE)\b/.exec(message);
      if(match)console.log(JSON.stringify({progress:Number(match[1]),phase:match[2]}));
    },async (stage,status)=>{
      console.log(JSON.stringify({stage,status}));
      requireThat(await read()==='ok','Unable to record CREATE progress.');
    });
  } finally { reader.close(); }
}

if (process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  main().catch(error=>{
    // Only static diagnostics cross into History. Never forward page text or SQL.
    if (error instanceof Stop && Object.values(reasons).includes(error.message))
      console.log(JSON.stringify({diagnostic:error.message}));
    console.error(error instanceof Stop ? error.message :
      'Browser or download failed. Check the active SQL Lab page, site permissions and download settings.');
    process.exitCode=1;
  });
}

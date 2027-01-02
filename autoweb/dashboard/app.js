'use strict';
const $=q=>document.querySelector(q), view=$('#view'), modal=$('#modal');
const e=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const paths={
 Home:'M3 10 12 3 21 10V21H15V14H9V21H3Z', Automations:'M3 4H9V10H3ZM15 14H21V20H15ZM9 7H18V14',
 Schedule:'M5 5H19Q21 5 21 7V20H3V5ZM7 3V7M17 3V7M3 10H21M7 15H10M14 15H17',
 Inbox:'M3 13 6 4H18L21 13V20H3ZM3 13H9L10 16H14L15 13H21',
 Copilot:'M12 3L15 9L21 12L15 15L12 21L9 15L3 12L9 9Z',
 Library:'M4 5H20V21H4ZM3 3H21V7H3ZM9 11H15',
 Templates:'M3 3H10V10H3ZM14 3H21V10H14ZM3 14H10V21H3ZM14 14H21V21H14Z',
 Record:'M21 12A9 9 0 1 1 3 12A9 9 0 1 1 21 12M15 12A3 3 0 1 1 9 12A3 3 0 1 1 15 12',
 Approvals:'M12 2 21 6V12Q20 19 12 22Q4 19 3 12V6ZM8 12 11 15 16 9',
 History:'M3 10A9 9 0 1 1 4 17M3 4V10H9M12 7V12L16 14', Settings:'M3 6H9M13 6H21M3 18H13M17 18H21M9 3H13V9H9ZM13 15H17V21H13Z',
 plus:'M12 5V19M5 12H19', check:'M4 12 10 18 20 6', play:'M6 4 20 12 6 20Z',pause:'M8 5V19M16 5V19',
 stop:'M5 5H19V19H5Z',arrow:'M5 12H19M13 6 19 12 13 18', clock:'M21 12A9 9 0 1 1 3 12A9 9 0 1 1 21 12M12 6V12L16 14',
 report:'M5 3H15L19 7V21H5ZM9 16V13M12 16V9M15 16V11', moon:'M20 15A9 9 0 0 1 9 4A9 9 0 1 0 20 15Z'
};
const icon=k=>`<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8" aria-hidden="true"><path d="${paths[k]||paths.report}"/></svg>`;
const mark=k=>`<span class="mark">${icon(k)}</span>`;
const b=(cmd,label,id='',cls='',ic='')=>`<button type="button" class="${cls}" data-cmd="${cmd}" data-id="${e(id)}">${ic?icon(ic):''}${e(label)}</button>`;
const title=(head,hint,actions='')=>`<div class="row"><div><h1>${e(head)}</h1><p>${e(hint)}</p></div><div class="bar">${actions}</div></div>`;
const bar=(content)=>`<div class="bar">${content}</div>`;
const badge=(s,label=s)=>`<span class="badge ${e(s)}">${e(label)}</span>`;
const empty=(text,ic='Inbox')=>`<div class="empty">${mark(ic)}<p>${e(text)}</p></div>`;
const date=t=>new Date(t*1000).toLocaleString(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'});
const jobName=id=>state.jobs.find(j=>j.id===id)?.name || id;
const pretty=x=>JSON.stringify(x,null,2);
const clean=j=>{const {enabled,error,...job}=j;return structuredClone(job)};
let token=location.hash.slice(1)||sessionStorage.getItem('awRunner');
if(token)sessionStorage.setItem('awRunner',token);
history.replaceState(null,'','/');
document.documentElement.classList.toggle('dark',localStorage.getItem('awTheme')==='dark');
let state,meta,page='Home',timer,draft,original,revision,undo=[],redo=[],drag,cache='';
let search='',statusFilter='',refreshTicket=0,lastRefresh=0,versions=[];
let draftStart='',pendingNavigation;
function hasEdits(){
  return page==='Builder'&&(pretty(draft)!==draftStart||!!view.querySelector(':invalid'));
}
window.addEventListener('beforeunload',event=>{
  if(hasEdits()||page==='Builder'&&document.activeElement?.dataset.path){
    event.preventDefault();
    event.returnValue=true;
  }
});
async function api(action,args={}) {
  const res=await fetch('/api',{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify({action,...args})});
  if(res.status===403)sessionStorage.removeItem('awRunner');
  const data=await res.json();
  if(!res.ok)throw Error(data.error);
  return data.data;
}
function toast(text) {
  clearTimeout(timer);
  $('#toast').textContent=text;
  timer=setTimeout(()=>$('#toast').textContent='',5500);
}
function popup(label,html,buttons='') {
  modal.innerHTML=`<div class="row"><h2>${e(label)}</h2>${b('close','Close','','quiet small')}</div>${html}${bar(buttons)}<p id="poperror" role="alert"></p>`;
  if(!modal.open)modal.showModal();
}
function go(name) {
  page=name;
  render();
  window.scrollTo(0,0);
}
function desc(t) {
  const types={after_all:'After '+(t.jobs||[]).map(jobName).join(' + '),monthly:'Monthly · '+t.day,watch:'Watch '+t.pattern,after:'After '+jobName(t.job),interval:'Every '+t.minutes+' minutes',manual:'On demand',application:'App opens',startup:'At runner startup',weekdays:t.days?.length?'Selected days':'Weekdays',daily:'Daily'};
  const label=t.days?.length===7?'Daily':t.days?.length?t.days.map(d=>['Mon','Tue','Wed','Thu','Fri','Sat','Sun'][d]).join(', '):types[t.kind];
  return label+(t.time?' at '+t.time:'')+(t.window?' · Run window '+t.window:'');

}
function tile(label,n,ic) {
  return `<div class="tile"><div class="row">${label}${mark(ic)}</div><strong>${n}</strong></div>`;
}
function runSummary(r){
  const parts=[date(r.created)];
  if(r.step)parts.push('Step '+r.step);
  if(r.status==='running'&&state.estimates[r.job]!=null)parts.push('Usually '+state.estimates[r.job]+' s in total');
  if(r.started&&r.finished)parts.push(Math.max(0,r.finished-r.started).toFixed(1)+' s');
  if(r.message)parts.push(r.message);
  else if(r.status==='review')parts.push('Waiting for approval');
  else if(r.status==='uncertain')parts.push('Check the outcome before retrying');
  else if(r.status==='queued'){
    const job=state.jobs.find(j=>j.id===r.job);
    if(state.waiting[r.id]?.reason)parts.push(state.waiting[r.id].reason);
    if(state.paused)parts.push('Queue paused');
    else if(state.recording||state.recorderBrowser)parts.push('Waiting for recording to finish');
    else if(state.runs.some(other=>other.job===r.job&&['uncertain','held'].includes(other.status)))parts.push('Check earlier run in Approvals');
    else if(job?.trigger.window)parts.push('Run window '+job.trigger.window);
  }
  return parts.join(' · ');
}
function runs(list,placeholder='No runs here yet.') {
  return list.map(r=>`<div class="list">${mark(r.status==='done'?'check':'History')}<div><h3>${e(jobName(r.job))}</h3><small>${e(runSummary(r))}</small></div>${badge(r.status)}${b('inspect',r.status==='review'?'Review':'Details',r.id,'small')}${r.status==='review'?b('cancel','Reject',r.id,'small danger'):''}</div>`).join('')||empty(placeholder);
}
function scheduleText(j){
  const next=state.schedule[j.id];
  const estimate=state.estimates[j.id];
  return desc(j.trigger)+(next?' · Next '+date(next):'')+(estimate!=null?' · Usually '+estimate+' s':'');
}
function byNext(a,b){return (state.schedule[a.id]??Infinity)-(state.schedule[b.id]??Infinity)}
function jobList(jobs) {
  return jobs.map(j=>{
    const hold=state.runs.find(r=>r.job===j.id&&['uncertain','held'].includes(r.status));
    let action=b('queue','Run',j.id,'small','play');
    if(!j.enabled&&j.version===2&&!state.tested.includes(j.id))action=tool('test','Test',j.id,'primary small');
    else if(!j.enabled)action=b('enable','Enable',j.id,'small');
    else if(hold)action=b('inspect','Verify outcome',hold.id,'small danger');
    else if(j.trigger.kind==='after_all')action=b('edit','Prerequisites',j.id,'small');
    else if(j.trigger.kind==='after')action=b('options','Prerequisite',j.trigger.job,'small');
    else if(j.trigger.kind==='watch')action=b('run','Scan',j.id,'small','play');
    return `<div class="list">${mark(j.trigger.kind==='watch'?'Inbox':'Automations')}<div><h3>${e(j.name)}</h3><small>${e(scheduleText(j))} · ${j.steps.length} step${j.steps.length===1?'':'s'}${j.enabled?'':' · Disabled'}</small>${j.error?`<p class="callout">${e(j.error)}</p>`:''}</div>${bar(b('lib-favorite',state.library.favorites.includes(j.id)?'Unpin':'Pin',j.id,'small quiet')+b('edit','Edit',j.id,'small')+b('options','Options',j.id,'small')+action)}</div>`;
  }).join('')||empty('Create a task to see it here.','Automations');
}
function filterHistory(){
  const query=search.trim().toLowerCase();
  const list=state.runs.filter(r=>(!statusFilter||r.status===statusFilter)&&
    [jobName(r.job),r.job,r.status,r.message].some(x=>x?.toLowerCase().includes(query)));
  $('#runCount').textContent=list.length+' of '+state.runs.length;
  $('#runList').innerHTML=runs(list,search||statusFilter?'No matching runs. Change your filters.':'No runs here yet.');
}
function historyPanel(){
  const statuses=['running','queued','review','uncertain','held','failed','done','cancelled','expired','resolved'];
  return title('History','Active runs and the 300 most recent finished runs. Open Details for a receipt.')+
    `<section class="panel section"><div class="filters">
    <input type="search" id="historySearch" aria-label="Search runs" placeholder="Search tasks and messages" value="${e(search)}">
    <select id="historyStatus" aria-label="Run status"><option value="">All statuses</option>${statuses.map(k=>`<option value="${k}" ${statusFilter===k?'selected':''}>${k}</option>`).join('')}</select>
    <small id="runCount" aria-live="polite"></small></div><div id="runList"></div></section>`;
}
function cards(list) {
  return list.map(j=>`<div class="card">${mark(j.trigger.kind==='watch'?'Inbox':j.trigger.kind==='manual'?'report':'Schedule')}<h3>${e(j.name)}</h3><p>${e(j.steps.map(s=>meta.actions[s.op].label).join(' → '))}</p><small>${e(desc(j.trigger))}</small>${b('template','Use template',j.id,'','arrow')}</div>`).join('');
}
function dashboard(){
  const count=s=>state.runs.filter(r=>s.includes(r.status)).length;
  const first=state.jobs.length===0;
  const stats=tile('Completed today',state.completedToday,'check')+tile('In queue',count(['queued','running']),'clock')+tile('Needs review',count(['review','uncertain','held']),'Approvals')+tile('Active jobs',state.jobs.filter(j=>j.enabled).length,'Automations');
  return title('My day','Live activity and reports on this laptop.',aid('check','Check my computer')+b('nav','Record task','Record','','Record'))+
    homeStart()+`<div class="stats">${stats}</div>`+state.runs.map(waits).join("")+quickPanel()+
    (first?`<section class="welcome"><div><span class="eyebrow">Quick start &nbsp; / &nbsp; 1 minute</span><h2>Make your first report</h2><p>Turn three sample rows into an Excel workbook. No accounts or files needed.</p></div>${b('demo','Run sample','','primary','play')}</section>`:'')+
    `<div class="columns section"><section class="panel"><div class="row"><h2>Recent runs</h2>${b('nav','View history','History','small quiet','arrow')}</div>${runs(state.runs.slice(0,5))}</section>
    <section class="panel"><div class="row"><h2>Schedule</h2>${b('nav','Manage','Schedule','small quiet')}</div>${state.jobs.filter(j=>j.enabled&&j.trigger.kind!=='manual').sort(byNext).slice(0,4).map(j=>`<div class="list">${mark('clock')}<div><h3>${e(j.name)}</h3><small>${e(scheduleText(j))}</small></div></div>`).join('')||empty('Your scheduled tasks will appear here.','Schedule')}</section></div>
    <div class="row section"><h2>Start from a template</h2>${b('nav','All templates','Templates','quiet small','arrow')}</div><div class="grid section">${cards(meta.templates.slice(1,4))}</div>`;
}
let headerPaused;
function header(){
  // Preserve keyboard focus and pending clicks across asynchronous status updates.
  navigation();
  $('#crumb').textContent='Studio   /   '+page;
  if(headerPaused===!!state.paused)return;
  headerPaused=!!state.paused;
  $('#controls').innerHTML=b(state.paused?'resume':'pause',state.paused?'Resume':'Pause','','small compact')+b('theme','Theme','','small quiet','moon')+b('stop','Stop all','','small danger','stop')+b('new','New task','','primary','plus');
  $('#runner').innerHTML=badge(state.paused?'queued':'running',state.paused?'Queue paused':'Runner online')+
    `<p>Local workspace · ${e(meta.version)}</p>`+b(state.paused?'resume':'pause',state.paused?'Resume':'Pause queue','','small',state.paused?'play':'pause');
}
function render(){
  header();
  const tips=(state.paused?'Queue paused. Resume to start waiting jobs. ':state.recorderBrowser?'Browser recorder open. Finish or cancel in Record to start waiting jobs. ':!state.interactive?'Waiting for an unlocked session. ':'')+state.alert;
  if(page==='Builder')return build();
  if(page==='Record')return recorder();
  let html=additional();
  if(page==='Home')html=dashboard();
  if(page==='Create')html=createHub();
  if(page==='Recovery')html=recoveryView();
  if(page==='Copilot')html=copilotView();
  if(page==='Library')html=libraryView();
  if(page==='Templates')html=title('Templates','Start with an example. Review its settings before enabling it.')+`<div class="grid section">${cards(meta.templates)}</div>`;
  if(['Automations','Schedule','Inbox'].includes(page)){
    const list=state.jobs.filter(j=>page==='Automations'||(page==='Inbox'?j.trigger.kind==='watch':j.trigger.kind!=='manual'));
    if(page==='Schedule')list.sort(byNext);
    html=title(page,({Inbox:'Drop completed files in your watched folders. Originals stay in place.',Schedule:'Local time on this computer. Independent tasks can run together.',Automations:'Run, edit and manage your saved tasks.'})[page],
      page==='Inbox'?b('run','Scan now')+b('folder','Open inbox'):b('import','Import job')+b('nav','Templates','Templates'))+
      `<div class="panel section">${jobList(list)}</div>`;
    if(page==='Inbox')html+=`<div class="panel section"><h2>Default inbox</h2><pre>${e(state.root)}/Inbox</pre>${list.map(j=>`<p>${e(j.trigger.folder)} · ${e(j.trigger.pattern)}</p>`).join('')}</div>`;
  }
  if(page==='History')html=historyPanel();
  if(page==='Approvals')html=title(page,'Review inputs and verify uncertain actions before repeating them.')+
    `<section class="panel section">${runs(state.runs.filter(r=>['review','uncertain','held'].includes(r.status)),'All caught up. No runs need review.')}</section>`;
  if(page==='Settings'){
    const c=meta.capabilities;
    html=title('Settings','Your data and approvals stay on this computer.')+`<section class="panel section"><h2>Local workspace</h2><pre>${e(state.root)}</pre><p>Python ${e(c.python)} · Node ${e(c.node||'unavailable')} · Browsers ${e(c.browsers.join(', ')||'unavailable')}</p><p>${c.windows?(state.hotkey?'Emergency stop available with Ctrl+Alt+F10':'Emergency hotkey unavailable. Desktop jobs are blocked.'):'Windows desktop actions require Windows 11.'}</p>
    <div class="section"><h2>Parallel work</h2><p>${state.capacity.workers} workers · ${state.capacity.files} file jobs · ${state.capacity.websites} websites · ${state.capacity.python} Python</p>
    ${b('limits','Change limits')}</div>
    ${c.windows?b('startup',c.startup?'Disable start at sign-in':'Start at sign-in'):''}
    <div class="section">${bar(b('theme','Switch theme')+b('prune','Clean history')+b('diagnostics','Export diagnostics')+b('exit','Exit runner','','danger'))}</div></section>`;
  }
  if(page==='Settings')html+=bar(aid('check','Check my computer'))+preferencesView();
  if(page==='Schedule')html+=scheduling();
  if(page==='Approvals')html+=state.runs.map(waits).join('');
  view.innerHTML=(tips?`<div class="callout">${e(tips)}</div>`:'')+html;
  if(page==='Explore')filterTools();
  if(page==='History')filterHistory();
}

const labels={outputKey:'Output key for receipts',highlightBelow:'Highlight amounts below',pivot:'Add totals by group',bindings:'SQL dates or integers (JSON object)',alternatives:'Other approved wait controls (JSON list)',pairBy:'Pair reports by',numbers:'Numeric columns, comma separated',date:'Column with the report date (YYYY-MM-DD)',total:'Column to total',subject:'Subject of the unsent email',profile:'Browser profile (jobs or jobs-name)',template:'Reviewed SELECT with IN (:accounts)',batch:'IDs per batch (1–500)',parallel:'Verified SQL editors (1–6, default 1)',allowedColumns:'Permitted report columns, comma separated',skip:'Steps to skip',name:'Name',id:'Job ID',source:'Source file',kind:'Start this task',time:'Time',days:'Days (Mon = 0)',minutes:'Every N minutes',window:'Time window (09:00-17:00)',job:'After this task',catchup:'Catch up once after sleep',priority:'Priority (0–10)',expires:'Expire after minutes (0 = never)',timeout:'Time limit in seconds',control:'Control name or #automationId',folder:'Folder',pattern:'File pattern',app:'Full application path',title:'Exact window title',url:'Approved website URL',each:'Export each SELECT',create:'Allow reviewed CREATE TABLE AS',required:'Required columns, comma separated',key:'ID column',css:'CSS selector',file:'Second file',sheet:'Worksheet',minimum:'Minimum rows',expected:'Exact row count',nameOutput:'Report filename',args:'Arguments as a JSON list',flow:'Browser steps (JSON)',inputs:'Input values (JSON)',approvals:'Approved action names (JSON list)'};
const numeric=['parallel','batch','minutes','priority','expires','timeout','minimum','expected','x','y','endX','endY','width','height','size','skip','dpi','seconds','limit'];
const objects=['bindings','alternatives','flow','args','inputs','approvals','columns','days'];
const triggerNames={after_all:'After all selected tasks finish',monthly:'Monthly',manual:'When I click Run',watch:'When a file arrives or changes',daily:'Every day',weekdays:'On weekdays',interval:'Every few minutes',startup:'When AutoWeb starts',after:'After another task succeeds',application:'When an app opens'};
function field(path,k,v,choices){
  const title=(path.includes('.flow.')&&k==='key'?'Key to press':labels[k])||k.replace(/[A-Z]/g,m=>' '+m.toLowerCase()).replace(/^./,m=>m.toUpperCase());
  const attr=`data-path="${e(path)}"`,val=objects.includes(k)&&v!=null?pretty(v):v;
  if(k==='jobs'){
    const choices=state.jobs.filter(j=>j.id!==draft.id);
    return `<fieldset class="prereqs"><legend>Wait for every task</legend>${choices.map(j=>`<label><input type="checkbox" data-parent="${e(j.id)}" ${(v||[]).includes(j.id)?'checked':''}>${e(j.name)}</label>`).join('')||'<p>Save two other tasks first.</p>'}</fieldset>`;
  }
  if(k==='holidays')return `<label>Excluded dates, separated by commas<input ${attr} value="${e((v||[]).join(', '))}" placeholder="2027-01-01, 2027-05-01"></label>`;
  if(k==='days'){
    const days=v||(draft.trigger.kind==='weekdays'?[0,1,2,3,4]:[0,1,2,3,4,5,6]);
    return `<fieldset class="week"><legend>Run on</legend>${['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].map((name,i)=>
      `<label><input type="checkbox" data-day="${i}" ${days.includes(i)?'checked':''}>${name}</label>`).join('')}</fieldset>`;
  }
  if(k==='catchup'&&v==null)v=true;
  if(['pivot','catchup','descending','create','each'].includes(k))return `<label><input ${attr} type="checkbox" ${v?'checked':''}>${title}</label>`;
  const opts=choices||({pairBy:['arrival','date'],mode:['left','inner','missing','changes'],day:['first-weekday','last-weekday','last',...Array.from({length:31},(_,i)=>i+1)],browser:meta.capabilities.browsers.length?[...new Set([...meta.capabilities.browsers,'edge','chrome'])]:['edge','chrome'],kind:meta.triggers,action:meta.desktop,limit:meta.limits,operator:['+','-','*','/'],job:state.jobs.filter(j=>j.id!==draft?.id).map(j=>j.id)})[k];
  let input;
  if(opts)input=`<select ${attr}>${v==null?'<option value="">Choose…</option>':''}${opts.map(o=>`<option value="${e(o)}" ${v===o?'selected':''}>${e(k==='kind'?triggerNames[o]:k==='job'?jobName(o):o)}</option>`).join('')}</select>`;
  else if(objects.includes(k)||k==='message'||k==='template')input=`<textarea ${attr} spellcheck="false">${e(val)}</textarea>`;
  else input=`<input ${attr} type="${numeric.includes(k)?'number':k==='time'?'time':'text'}" value="${e(val)}" autocomplete="off">`;
  if(meta.capabilities.windows&&['source','folder','file','app'].includes(k)&&!path.includes('.flow.')){
    input+=b('choose','Browse…',path,'quiet small');
  }
  const kind=k==='source'?'file':k;
  const choicesHere=state.library.places.filter(x=>x.kind===kind);
  if(choicesHere.length&&['file','url','app','folder'].includes(kind)){
    input+=`<select aria-label="Use saved location" data-place="${e(path)}"><option value="">Use a saved location…</option>${choicesHere.map(x=>`<option value="${e(x.alias)}">${e(x.alias)}</option>`).join('')}</select>`;
  }
  return `<label>${title}${input}</label>`;
}
const fields=(path,obj,keys)=>`<div class="fields">${keys.split(' ').filter(Boolean).map(k=>field(path+k,k,obj[k])).join('')}</div>`;
function edit(job,replace=false){
  newDraftId();
  original=replace?job.id:null;
  revision=replace?state.revisions[job.id]:null;
  draft=clean(job);
  if(!replace&&draft.version===2&&draft.name&&(!draft.id||state.jobs.some(j=>j.id===draft.id))){
    const base=draft.name.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'').slice(0,54)||'task';
    let key=base,i=2;
    while(state.jobs.some(j=>j.id===key))key=base+'-'+i++;
    draft.id=key;
  }
  draftStart=replace?pretty(clean(state.jobs.find(j=>j.id===original))):'';

  undo=[];redo=[];
  go('Builder');
}
function actionFields(s,i,def){
  if(s.op==='web'&&Array.isArray(s.flow?.steps))return webFields(s,i);
  const p='steps.'+i+'.';
  if(s.op!=='desktop')return fields(p,s,def.fields.join(' ')+(s.outputKey||draft.version===2&&def.fields.includes('name')?' outputKey':''));
  const point='x y width height dpi';
  const extra={wait:'control seconds alternatives',invoke:'control',fill:'control value',move:'x y width height',
    click:point,double:point,drag:point+' endX endY',scroll:point+' value'};
  let html=fields(p,s,'action app'+(s.action==='launch'?'':' title')+' '+(extra[s.action]||''));
  if(s.action==='shortcut')html+=field(p+'value','value',s.value,['Ctrl+C','Ctrl+V','Ctrl+A','Ctrl+S','Ctrl+O','Enter','Tab','Escape','Down','Up']);
  if(s.action==='wait')html+='<p>Wait up to 15 seconds by default. Alternatives apply to read-only waits. An exact unique control is required for each write.</p>';
  if(s.action==='scroll')html+='<p>Use 120 to scroll up one notch or −120 to scroll down.</p>';
  return html;
}
function build(){
  const t=draft.trigger;
  let extra={after_all:'jobs pairBy',monthly:'time day holidays catchup',watch:'folder pattern',interval:'minutes catchup',daily:'time days holidays catchup',weekdays:'time days holidays catchup',application:'app',after:'job'}[t.kind]||'';
  if(draft.version===2)extra=extra.replace(' catchup','');
  view.innerHTML=title(original?'Edit task':'New task','Choose a trigger, add steps and preview the plan.',b('lib-keep','Keep draft')+b('undo','Undo')+b('redo','Redo')+b('plan','Preview')+b('save','Save task','','primary','check'))+
  `<div class="columns section"><div><section class="panel"><h2>1 &nbsp; Task setup</h2><small id="draftStatus">${state.library.autosave?'Autosave enabled':'Use Keep draft to save your progress.'}</small>${fields('',draft,'name id')}${fields('trigger.',t,'kind '+extra)}
  ${!['watch','after'].includes(t.kind)?field('source','source',draft.source):''}
  <p>Relative paths start in your local workspace. Leave the source blank for tasks without a file.</p>
  ${setupPanel()}
  ${draft.source!=null||draft.steps[0]?.op==='read'?inputPanel():''}
  <details><summary>Scheduling and limits</summary>${fields('',draft,'priority timeout expires')}${field('trigger.window','window',t.window)}</details></section>
  <section class="panel section"><div class="row"><h2>2 &nbsp; Actions</h2>${aid('reuse','Insert saved steps')}</div>${draft.steps.map((s,i)=>{
    const def=meta.actions[s.op];
    return `<details class="${['if_rows','otherwise','end_if'].includes(s.op)?'branch':''}" draggable="true" data-step="${i}" ${i===draft.steps.length-1?'open':''}><summary><span class="mark">${String(i+1).padStart(2,'0')}</span>${e(def.label)}</summary>
    ${def.review?'<p class="callout">Review required before the first live run.</p>':''}
    ${actionFields(s,i,def)}${grantPanel(s,i)}
    ${s.op==='match'?'<p>Match a CSV, TSV or JSONL by ID. Left keeps all input rows, inner keeps matches, missing lists unmatched rows and changes compares unique keys. Export to CSV, TSV, JSONL or Excel.</p>':''}
    ${s.op==='lookup'?'<p>Use a CSV with text IDs containing only digits. Pin the database, catalog and schema. The SELECT must return the ID column once per match. Results go to a local workbook.</p>':''}
    ${s.op==='sql'?'<p>Leave URL empty to use your existing SQL Lab configuration. Optional database, catalog and schema checks require an exact match.</p>':''}
    ${s.op==='python'?'<p>Python runs with your account permissions. Only approve code you have reviewed.</p>':''}
    ${bar((canSample(i)?tool('sampleRows','Preview rows to here',i):'')+b('up','Move up',i,'small')+b('down','Move down',i,'small')+b('duplicate','Duplicate',i,'small')+b('remove','Remove',i,'small danger'))}</details>`;
  }).join('')||empty('Pick an action from the library.','plus')}
  ${bar(b('plan','Preview steps')+b('save','Save task','','primary','check'))}</section></div>
  <section class="panel sticky"><details class="outline" open><summary>Flow outline · ${draft.steps.length} steps</summary><div id="branchPreview">${branchPreview()}</div></details>
  <h2>Action library</h2><p>Choose an action to add it to your task.</p><input type="search" id="search" aria-label="Search actions" placeholder="Search actions…"><div id="library">${Object.entries(meta.actions).map(([k,v])=>b('add',v.label,k,'add small quiet','plus')).join('')}</div></section></div>`;
  if(original)$('[data-path=id]').readOnly=true;
}
function change(fn){
  undo.push(structuredClone(draft));
  if(undo.length>60)undo.shift();
  redo=[];
  const before=draft.steps.slice();
  fn();
  if(draft.policy&&before.some((s,i)=>draft.steps[i]!==s)){
    const p=draft.policy;
    if(p.permissions)p.permissions=Object.fromEntries(draft.steps.flatMap((s,i)=>{
      const value=p.permissions[before.indexOf(s)+1];
      return value?[[i+1,value]]:[];
    }));
    if(p.pauseBefore)p.pauseBefore=draft.steps.flatMap((s,i)=>p.pauseBefore.includes(before.indexOf(s)+1)?[i+1]:[]);
  }
  scheduleDraft();
  if($('#branchPreview'))$('#branchPreview').innerHTML=branchPreview();
}
function move(i,j){
  if(j>=0&&j<draft.steps.length&&i!==j){
    change(()=>draft.steps.splice(j,0,draft.steps.splice(i,1)[0]));
    build();
  }
}
view.addEventListener('dragstart',ev=>{drag=ev.target.closest('[data-step]')?.dataset.step;});
view.addEventListener('dragover',ev=>{if(ev.target.closest('[data-step]'))ev.preventDefault()});
view.addEventListener('drop',ev=>{
  ev.preventDefault();
  const el=ev.target.closest('[data-step]');
  if(el&&drag!=null)move(+drag,+el.dataset.step);
  drag=null;
});
view.addEventListener('input',ev=>{
  if(ev.target.id==='historySearch'){search=ev.target.value;filterHistory()}
  if(ev.target.id==='search')for(const el of document.querySelectorAll('.add'))el.classList.toggle('hidden',!el.textContent.toLowerCase().includes(ev.target.value.toLowerCase()));
});
view.addEventListener('change',ev=>{
  const el=ev.target;
  if(el.id==='historyStatus'){statusFilter=el.value;filterHistory()}
  if(el.dataset.parent!==undefined){
    const selected=Array.from(view.querySelectorAll('[data-parent]:checked'),x=>x.dataset.parent);
    change(()=>{draft.trigger.jobs=selected});return;
  }
  if(el.dataset.day!==undefined){
    const days=Array.from(view.querySelectorAll('[data-day]:checked'),item=>+item.dataset.day);
    if(!days.length){el.checked=true;return toast('Choose at least one day.')}
    change(()=>{draft.trigger.days=days});return;
  }
  if(el.dataset.place&&el.value){
    const target=view.querySelector('[data-path="'+el.dataset.place+'"]');
    target.value=state.library.places.find(p=>p.alias===el.value).value;
    target.dispatchEvent(new Event('change',{bubbles:true}));
    return;
  }
  if(!el.dataset.path)return;
  const parts=el.dataset.path.split('.'),k=parts.pop(),obj=parts.reduce((a,k)=>a[k],draft);
  let v=el.type==='checkbox'?el.checked:el.value;
  if(k==='holidays'&&v)v=v.split(',').map(x=>x.trim()).filter(Boolean);
  if(v!==''&&numeric.includes(k))v=Number(v);
  if(objects.includes(k)&&v){
    try{v=JSON.parse(v)}catch{el.setCustomValidity('Check this JSON field.');el.reportValidity();return}
  }
  if(k==='flow'&&(!Array.isArray(v?.steps)||!v.steps.every(step=>typeof step?.action==='string'))){
    el.setCustomValidity('Use a workflow object with a steps array and an action in each step.');el.reportValidity();return;
  }
  el.setCustomValidity('');
  change(()=>{
    if(v==='')delete obj[k];else obj[k]=(k==='day'&&Number.isInteger(+v))?+v:v;
    if(k==='action'&&obj.op==='desktop'){
      for(const key of Object.keys(obj))if(!['op','action','app','title'].includes(key))delete obj[key];
    }
    if(k==='kind'){
      draft.trigger={kind:v,...({watch:{folder:'Inbox',pattern:'*.csv'},monthly:{time:'09:00',day:'last-weekday'},interval:{minutes:60},daily:{time:'09:00'},weekdays:{time:'09:00'}}[v]||{})};
      if(['watch','after'].includes(v))delete draft.source;
      if(v!=='watch'&&draft.policy){
        delete draft.policy.inputs;
        for(const [i,rule] of Object.entries(draft.policy.permissions||{}))if(rule==='inputs')delete draft.policy.permissions[i];
      }
    }
    if(k==='name'&&obj===draft&&!original&&!draft.id){
      draft.id=v.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'').slice(0,60);
      $('[data-path=id]').value=draft.id;
    }
  });
  if(k==='kind')build();
  if(k==='flow'||(k==='action'&&obj.op==='desktop')){build();openStep(+parts[1])}
  else if(parts[2]==='flow'){
    const advanced=$('[data-path="steps.'+parts[1]+'.flow"]');
    if(advanced?.validity.valid)advanced.value=pretty(draft.steps[parts[1]].flow);
  }
});

function recorder(){
  view.innerHTML=title('Record a task','Choose what AutoWeb can observe. Sign in before recording.')+
    `<div class="columns section"><section class="panel"><h2>Browser recorder</h2><p>Open an approved site, start recording, then perform the steps in the new window. Entered values become variables.</p>
    ${fields('unused.',{browser:meta.capabilities.browsers[0]||'edge'},'browser url').replaceAll('data-path="unused.','id="record-')}
    ${bar(b('record-open','Open website')+b('record-start','Start recording','','primary')+b('record-stop','Finish')+b('record-cancel','Cancel'))}<p id="recmsg"></p></section>
    <section class="panel"><h2>Windows recorder</h2><p>Select up to eight unique windows. Switch between them as you work. Hover over each control and press Ctrl+Alt+F8 to capture it. No typing is recorded.</p>
    ${meta.capabilities.windows?b('windows','List windows')+'<div id="windowList"></div><p id="captureInfo"></p>'+b('disarm','Finish and edit'):'<p>Available on Windows 11.</p>'}</section></div>`;
  updateRecorder();
}
function updateRecorder(){
  if(!$('#record-url'))return;
  const {recording,recorderBrowser:browser,recorderStarted:started}=state;
  const busy=Boolean(recording||browser||state.runs.some(r=>r.status==='running'));
  if(browser)$('#record-browser').value=browser;
  $('#record-browser').disabled=$('#record-url').disabled=!!browser;
  const rules={'record-open':busy,'record-start':!browser||started,'record-stop':!started,'record-cancel':!browser,
    windows:busy,arm:busy,disarm:!recording};
  for(const [cmd,disabled] of Object.entries(rules)){
    const el=$('[data-cmd="'+cmd+'"]');
    if(el)el.disabled=disabled||el.hasAttribute('aria-busy');
  }
  $('#recmsg').textContent=started?'Recording. Perform the steps, then choose Finish.':
    browser?'Finish signing in, then start recording. Waiting jobs resume when you finish or cancel.':
    busy?'Finish the current run or capture first.':'';
  if($('#captureInfo'))$('#captureInfo').textContent=state.alert;
}
function download(name,text,type='text/plain'){
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([text],{type}));
  a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000);
}
function newJob(steps=[]){edit({id:'',name:'',version:1,trigger:{kind:'manual'},steps})}
function showTimeline(list){
  const root=$('#timeline');
  if(!root)return;
  for(const item of list){
    const entry=document.createElement('p');
    entry.textContent=item.step+' · '+meta.actions[item.action].label+' · '+(item.end?Math.round((item.end-item.start)*1000)+' ms':'Unconfirmed');
    root.append(entry);
  }
}
let inspected;
async function inspect(id){
  const {run,job,review,timeline}=await api('inspect',{id});
  inspected=run;
  const approval=run.status==='review', uncertain=run.status==='uncertain';
  const warning=approval?'Review every action and the exact file. Python can act with your full account permissions. Delivery may share data externally. Only approve authorized work.':uncertain?'Check the application and verify the outcome before clearing this hold. Resolving does not repeat the action.':'';
  popup(job.name,`<p>${date(run.created)} · ${e(run.status)} · Step ${run.step}</p><p>${e(run.message)}</p>${warning?`<div class="callout">${warning}</div>`:''}
    ${run.files?.length?'<pre>'+e(run.files.map(f=>f.name+' → '+f.path).join('\n'))+'</pre>':''}
    ${run.status==='done'&&run.files?.length?bar(run.files.map(f=>aid('download','Save '+f.name,id+':'+f.name)).join('')):''}
    ${run.checkpoints?.length?'<pre>'+e(pretty(run.checkpoints))+'</pre>':''}
    ${run.guidance?`<p class="callout">${e(run.guidance)}</p>`:''}
    ${run.sqlDate?'<p>SQL date for {{today}} is '+e(run.sqlDate)+'. Retries keep this date.</p>':''}
    ${run.source?`<pre>${e(run.source)}\nSHA-256  ${e(run.sha)}</pre>`:''}${review?`<pre>${e(review)}</pre>`:''}
    ${Object.keys(run.inputs||{}).length?`<details><summary>Verified secondary tables</summary><pre>${e(pretty(run.inputs))}</pre></details>`:''}
    ${Object.keys(run.counts||{}).length?`<p>${Object.entries(run.counts).map(([k,v])=>e(k)+' '+e(v)).join(' · ')}</p>`:''}
    ${run.output?`<pre>${e(run.output)}</pre>`:''}<div id="timeline"></div><details ${approval?'open':''}><summary>Job definition</summary><pre>${e(pretty(job))}</pre></details>`,
    (['failed','held','uncertain'].includes(run.status)?tool('repair','Ask Copilot for a revision',id):'')+
    (run.status==='held'?tool('accept','Accept after review',id)+tool('dismiss','Keep isolated',id):'')+
    (approval?b('decide','Approve once','once','primary')+b('decide',job.version===2?'Remember selected steps':'Trust exact revision','always'):'')+
    (run.status==='running'?b('cancelRun','Stop this run',id,'danger'):'')+
    (uncertain?b('decide','I verified the outcome','resolved'):'')+
    (['review','queued'].includes(run.status)?b('decide','Cancel run','cancel','danger'):'')+
    (!run.retryBlocked&&job.trigger.kind!=='after_all'&&!run.event?.startsWith('trial/')&&!run.event?.startsWith('copilot/')&&['resolved','failed','expired','cancelled'].includes(run.status)?b('retry','Queue a new attempt',id):'')+
    (run.output&&meta.capabilities.windows?b('folder','Show folder',id):''));
  showTimeline(timeline);
}


async function click(cmd,id){
  const j=state.jobs.find(j=>j.id===id);
  const n=Number(id);
  if(['nav','new'].includes(cmd)&&hasEdits()){
    pendingNavigation={cmd,id};
    return popup('Discard your draft?','<p>Save this task first if you want to keep your changes.</p>',
      b('close','Keep editing','','primary')+b('leaveDraft','Keep draft and leave')+b('discard','Discard changes','','danger'));
  }
  if(cmd.startsWith('assist-'))return assistant(cmd.slice(7),id);
  if(cmd.startsWith('aw-'))return extras(cmd.slice(3),id);
  if(cmd.startsWith('lib-'))return libraryCommand(cmd.slice(4),id);
  if(cmd.startsWith('cp-'))return copilotCommand(cmd,id);
  switch(cmd){
    case 'cancelRun':await api(cmd,{id});modal.close();break;
    case 'limits':return popup('Worker limits',Object.entries(state.capacity).map(([k,v])=>
      `<label>${e(k)}<input type="number" min="1" max="${k==='workers'?8:k==='python'?2:4}" data-limit="${e(k)}" value="${v}"></label>`).join('')+
      '<p>Changes apply to new runs. Desktop actions run alone. Shared browser profiles and SQL Lab wait for an exclusive slot.</p>',b('limitSave','Save limits','','primary'));
    case 'limitSave':await api('capacity',{limits:Object.fromEntries([...modal.querySelectorAll('[data-limit]')].map(el=>[el.dataset.limit,+el.value]))});modal.close();break;
    case 'leaveDraft':
      await keepDraft();modal.close();await refresh(true);
      if(pendingNavigation.cmd==='new'){go('Automations');return wizard()}
      return go(pendingNavigation.id);
    case 'jump':return openStep(n);
    case 'discard':
      await deleteDraft();modal.close();
      if(pendingNavigation.cmd==='new'){
        go('Automations');
        return wizard();
      }
      return go(pendingNavigation.id);
    case 'nav':return go(id);
    case 'theme':localStorage.setItem('awTheme',document.documentElement.classList.toggle('dark')?'dark':'light');return;
    case 'new':return wizard();
    case 'blank':modal.close();return newJob();
    case 'guided':modal.close();return go(id);
    case 'template':{
      modal.close();
      const job=structuredClone(meta.templates.find(j=>j.id===id));
      let index=1;
      while(state.jobs.some(j=>j.id===job.id))job.id=id+'-'+(++index);
      if(index>1)job.name+=' '+index;
      return edit(job);
    }
    case 'edit':return edit(j,true);
    case 'close':return modal.close();
    case 'add':change(()=>draft.steps.push({op:id,...({if_rows:{minimum:1},match:{mode:'left',name:'matched.xlsx'},web:{browser:'edge',flow:{version:2,url:'',steps:[]},inputs:{},approvals:['recorded']},sql:{browser:'edge',limit:10},delay:{seconds:1},export:{name:'report.xlsx'},validate:{minimum:1},python:{args:[]}}[id]||{})}));build();[...document.querySelectorAll('[data-step]')].at(-1).scrollIntoView({block:'center'});return;
    case 'browserAdd':{
      const arg=$('#action'+n).value;
      const step={action:arg};
      if(['fill','click','check','uncheck','download','press','select'].includes(arg))step.approval='recorded';
      change(()=>{
        const s=draft.steps[n];
        s.flow.steps.push(step);
        if(step.approval)s.approvals=[...new Set([...(s.approvals||[]),'recorded'])];
      });
      build();openStep(n);return;
    }
    case 'browserRemove':{
      const [i,k]=id.split(':').map(Number);
      change(()=>draft.steps[i].flow.steps.splice(k,1));build();openStep(i);return;
    }
    case 'remove':change(()=>draft.steps.splice(n,1));return build();
    case 'duplicate':change(()=>draft.steps.splice(n,0,structuredClone(draft.steps[n])));return build();
    case 'up':return move(n,n-1);
    case 'down':return move(n,n+1);
    case 'undo':if(undo.length){redo.push(draft);draft=undo.pop();build();scheduleDraft()}return;
    case 'redo':if(redo.length){undo.push(draft);draft=redo.pop();build();scheduleDraft()}return;
    case 'plan':
    case 'save':{
      const invalid=view.querySelector(':invalid');
      if(invalid){invalid.reportValidity();return}
      const actions=await api('plan',{job:draft});
      return popup(cmd==='save'?'Save this automation?':'Offline preview',`<p>${e(draft.name)} · ${e(desc(draft.trigger))}</p>
        ${summaryPanel(draft)}${difference(draft,state.jobs.find(j=>j.id===original))}
        ${actions.map(s=>`<div class="list">${s.step}. ${e(s.action)} ${s.review?badge('review','Review'):''}</div>`).join('')}
        <p>No actions executed. A preview checks the definition, not live controls or query results.</p>`,
        cmd==='save'&&draft.version===2?b('commit','Save for testing','off','primary'):cmd==='save'?b('commit','Save disabled','off')+b('commit','Save and enable','on','primary'):'');
    }
    case 'commit':await api('save',{job:draft,replace:original,revision,enabled:id==='on'});await deleteDraft().catch(()=>toast('Task saved. Review drafts in Library.'));modal.close();page='Automations';toast('Task saved');break;
    case 'demo':{
      const job=meta.templates[0];
      await api('save',{job,enabled:true});
      await api('queue',{id:job.id});toast('Sample report queued');break;
    }
    case 'inspect':return inspect(id);
    case 'cancel':await api('cancel',{id});break;
    case 'decide':await api('review',{id:inspected.id,token:inspected.approval,decision:id});modal.close();break;
    case 'options':{
      versions=await api('versions',{id});
      return popup(j.name,`${summaryPanel(j)}${j.version===2?tool('test','Supervised test',id)+(state.linked.includes(id)?tool('unlink','Stop Teams feedback',id):tool('link','Link Teams feedback',id)):''}${bar(b(j.enabled?'disable':'enable',j.enabled?'Disable':'Enable',id)+b('revoke','Revoke trust',id)+b('clone','Duplicate',id))}<h3 class="section">Export</h3><p>Definitions may contain local paths and private values. Keep them on approved storage.</p>${bar(['JSON','Python','JavaScript'].map(k=>b('export'+k,k,id)).join(''))}
        <h3 class="section">Versions</h3>${versions.map((v,i)=>`<div class="list">${date(v.saved)} ${aid('compare','Compare',id+':'+i)} ${b('restore','Open revision',id+':'+i,'small')}</div>`).join('')}`);
    }
    case 'restore':{
      const [key,i]=id.split(':');
      if(versions[i]?.job.id!==key)throw Error('Reopen task options.');
      modal.close();return edit(versions[i].job,true);
    }
    case 'clone':modal.close();return edit({...j,id:'',name:j.name+' copy'});
    case 'exportJSON':return download(id+'.job.json',pretty(clean(j)));
    case 'exportPython':return download(id+'.py',`from autoweb.jobs.store import Store\n\nprint(Store().queue("${id}"))\n`);
    case 'exportJavaScript':return download(id+'.mjs',`import {execFileSync} from 'node:child_process';\nexecFileSync('python',['-m','autoweb','jobs','run','${id}'],{stdio:'inherit'});\n`);
    case 'prune':return popup('Clean local history','<p>Remove finished run details and staged input copies older than this many days. Output files, SQL journals, approvals, archives and duplicate markers stay in place.</p><input type="number" id="days" min="1" max="3650" value="30">',b('purge','Clean history','','danger'));
    case 'purge':toast((await api('prune',{days:Number($('#days').value)}))+' run records cleaned');modal.close();break;
    case 'choose':{
      const value=await api('choose',{kind:id.endsWith('folder')?'folder':'file'});
      if(value){const input=$('[data-path="'+id+'"]');input.value=value;input.dispatchEvent(new Event('change',{bubbles:true}))}
      return;
    }
    case 'retry':await api('retry',{id});modal.close();toast('Queued a new attempt. Check Approvals.');break;
    case 'diagnostics':return download('autoweb-diagnostics.json',pretty({version:meta.version,capabilities:meta.capabilities,checks,hotkey:state.hotkey,history:state.runs.map(({status,step})=>({status,step}))}));
    case 'import':return popup('Import a definition','<p>Imported jobs open as drafts. Review all steps before saving.</p><input type="file" id="importFile" accept=".json">',b('readFile','Open draft'));
    case 'readFile':{
      const file=$('#importFile').files[0];
      if(!file||file.size>1000000)throw Error('Choose a JSON file under 1 MB.');
      const job=JSON.parse(await file.text());
      if(job.version===3)return recipeInputs(job);
      await api('plan',{job});modal.close();return edit(job);
    }
    case 'enable':case 'disable':await api('enable',{id,enabled:cmd==='enable'});modal.close();break;
    case 'revoke':await api('revoke',{id});modal.close();toast('Future runs require review');break;
    case 'queue':{
      const status=await api(cmd,{id});toast(status==='review'?'Check Approvals to continue.':'Job queued');page=status==='review'?'Approvals':'History';break;
    }
    case 'folder':await api(cmd,{id});return;
    case 'startup':meta.capabilities.startup=await api(cmd,{enabled:!meta.capabilities.startup});break;
    case 'exit':await api('exit');clearInterval(poll);document.body.textContent='Runner stopped. You may close this tab.';return;
    case 'record-open':case 'record-start':case 'record-stop':case 'record-cancel':{
      const browser=state.recorderBrowser||$('#record-browser').value;
      const result=await api(cmd,{browser,url:$('#record-url').value});
      if(cmd==='record-stop'){
        const writes=['fill','press','click','download','check','uncheck','select'];
        for(const step of result.steps)if(writes.includes(step.action))step.approval='recorded';
        return edit({version:2,name:'Browser routine',id:'',trigger:{kind:'manual'},policy:{mode:'assisted'},
          steps:[{op:'web',flow:result,browser,inputs:{},approvals:['recorded']}]});
      }
      if(cmd==='record-cancel')toast('Recording cancelled.');
      break;
    }
    case 'windows':{
      const items=await api(cmd);
      $('#windowList').innerHTML=`<select id="window" multiple size="6" aria-label="Allowed windows">${items.map(w=>`<option value="${w.hwnd}">${e(w.title)} — ${e(w.app)}</option>`).join('')}</select><label><input id="named" type="checkbox" checked>Named controls only</label>${b('arm','Start capture')}`;return;
    }
    case 'arm':if(!$('#window')?.value)throw Error('Choose a window to capture.');await api('arm',{windows:Array.from($('#window').selectedOptions,o=>+o.value),named:$('#named').checked});toast('Capture armed. Press Ctrl+Alt+F8 on each target.');break;
    case 'disarm':{
      const steps=await api(cmd);
      if(!steps.length){toast('No controls captured.');break}
      return edit({version:2,name:'Windows routine',id:'',trigger:{kind:'manual'},policy:{mode:'interactive'},steps});
    }
    case 'run':case 'stop':case 'pause':case 'resume':await api(cmd);toast(cmd==='stop'?'Queue paused. Check interrupted operations.':'Runner updated');break;
  }
  await refresh(true);
}
document.addEventListener('click',async ev=>{
  const button=ev.target.closest('button[data-cmd]');
  if(!button)return;
  button.disabled=true;
  button.setAttribute('aria-busy','true');
  try{await click(button.dataset.cmd,button.dataset.id)}
  catch(err){if(modal.open)$('#poperror').textContent=err.message;else toast(err.message)}
  finally{
    button.removeAttribute('aria-busy');
    button.disabled=false;
    if(page==='Record')updateRecorder();
  }
});
async function refresh(force=false){
  const ticket=++refreshTicket;
  const updated=await api('state');
  if(ticket<lastRefresh)return;
  lastRefresh=ticket;
  state=updated;
  const next=JSON.stringify(state);
  if(force||next!==cache){
    if(['Builder','Record','Create'].includes(page)){
      header();
      if(page==='Record')updateRecorder();
    }else if(page==='History'&&$('#historySearch')&&!force){
      header();
      filterHistory();
    }else render();
  }
  cache=next;
}
let poll;
(async()=>{
  try{
    meta=await api('init');
    await refresh(true);
    poll=setInterval(()=>refresh().catch(()=>toast('Disconnected. Reopen Studio from the runner.')),2500);
  }catch(err){view.textContent=err.message}
})();

function wizard(){
  popup('How would you like to start?',`<p>Choose a starting point. You can change every step before saving.</p>
    <div class="list">${mark('report')}<div><h3>I have a file</h3><p>Run SQL, review Python or organize a download.</p></div>${b('guided','Choose a template','Templates')}</div>
    <div class="list">${mark('Record')}<div><h3>Show AutoWeb what I do</h3><p>Record browser steps or capture Windows controls.</p></div>${b('guided','Record','Record')}</div>
    <div class="list">${mark('Schedule')}<div><h3>Make a scheduled report</h3><p>Choose your SQL file, row limit and time.</p></div>${b('template','Set up report','daily-sql-report')}</div>
    <div class="list">${mark('plus')}<div><h3>Build from scratch</h3><p>Pick individual actions from the library.</p></div>${b('blank','Blank task','','primary')}</div>`);
}
function openStep(i){const el=$('[data-step="'+i+'"]');el.open=true;el.scrollIntoView({block:'center'})}
function webFields(s,i){
  const p='steps.'+i+'.',options={wait:'css',click:'css expect',fill:'css variable',select:'css variable',press:'css key',
    text:'css as',download:'css file',check:'css',uncheck:'css',if:'css',else:'',each:'',end:'',try:'',catch:'',navigate:'url'};
  return fields(p,s,'browser profile')+field(p+'flow.url','url',s.flow.url)+
    `<p>Each repeats for all table rows. Use row.id to read the ID column. End closes a loop or branch.</p>`+
    s.flow.steps.map((step,k)=>`<details><summary>${k+1}. ${e(step.action)} &nbsp; ${e(step.css||step.variable)}</summary>
      ${fields(p+'flow.steps.'+k+'.',step,Object.hasOwn(options,step.action)?options[step.action]:'')}
      ${b('browserRemove','Remove action',i+':'+k,'danger small')}</details>`).join('')+
    `<div class="fields"><select aria-label="Browser action" id="action${i}">${Object.keys(options).map(k=>`<option>${k}</option>`).join('')}</select>${b('browserAdd','Add browser action',i)}</div>`+
    `<details><summary>Variables and advanced settings</summary>${fields(p,s,'inputs approvals flow')}</details>`;
}

function copilotView(){
  const c=state.copilot, entries=Object.entries(c.catalog);
  const active=['connecting','waiting','queued','review','running','sending'].includes(c.phase);
  const titleBar=title('Copilot','Allow one private request to use a short list of local tasks.',
    active?b('cp-stop','Stop session','','danger','stop'):b('cp-start','New request','','primary','plus'));
  const controls=b('cp-check','Check Teams')+b('cp-map','Connect a chat');
  const progress=c.request?`<section class="panel section">
    <div class="row"><h2>${e(c.connector)} · Round ${c.round} of ${c.maximum}</h2>${badge(c.phase)}</div>
    <p>${e(c.message)}</p>
    ${active?`<p>Share the request document, then start your message with this prefix.</p><pre>AutoWeb ${e(c.request)} </pre>`:''}
    ${bar((active?b('cp-doc','Download instructions'):'')+
      (c.phase==='waiting'&&c.connector==='manual'?b('cp-submit','Review reply','','primary'):'')+
      (c.rid?b('inspect','View run',c.rid):'')+
      (c.phase==='review'?b('nav','Open Approvals','Approvals'):'') )}
    ${c.packet?`<h3>${c.connector==='manual'?'Return packet · review before sharing':'Latest return packet'}</h3><pre>${e(c.packet)}</pre>`:''}
    ${c.receipts.map(x=>`<div class="row"><p>Round ${x.round} · ${e(x.task)} · ${x.returned?'Receipt verified':'Local only'}</p>${b('inspect','Details',x.rid,'small quiet')}</div>`).join('')}
    </section>`:'';
  return titleBar+progress+draftPanel()+`<div class="columns section"><section class="panel">
    <div class="row"><h2>Permitted tasks</h2>${active?'':b('cp-register','Register task','','small','plus')}</div>
    ${entries.length?entries.map(([alias,id])=>`<div class="row section"><div><h3>${e(alias)}</h3><small>${e(jobName(id))}</small></div>
       ${active?'':b('cp-forget','Remove',alias,'small quiet')}</div>`).join(''):
      '<p>Run First report on Home. Register that task here with a short public name, then create a manual request.</p>'}
    <p class="section">Each task can run once per request. Changes to its input, definition or release require a new registration.</p>
    ${active?'':b('cp-lookup','Build a SQL lookup','','quiet small','report')}
    </section><section class="panel"><h2>Connection check</h2>
    <p>Manual handoff works offline. Automatic replies need a private chat and verified controls. Check with synthetic data first.</p>
    <pre>AutoWeb check A. Reply with exactly AutoWeb check B</pre>
    ${bar(controls)}<p>${c.configured.length?'Configured locally · '+e(c.configured.join(', ')):'No live connection configured.'}</p>
    <p>File return is off by default. Verify the recipient and permitted data before enabling sharing.</p></section></div>`;
}

async function copilotCommand(cmd,id){
  const c=state.copilot, aliases=Object.keys(c.catalog);
  const send=(op,args={})=>api('copilot',{op,...args});
  switch(cmd){
    case 'cp-lookup':modal.close();return edit({version:2,id:'',name:'CSV lookup',trigger:{kind:'manual'},policy:{mode:'assisted'},steps:[{op:'lookup',name:'balance_report.xlsx',key:'account_number',batch:100,
      browser:'edge',template:'SELECT account_number, balance FROM approved_view WHERE account_number IN (:accounts)'}]});
    case 'cp-doc':return download('AutoWeb-Copilot-Instructions.md',c.instructions);
    case 'cp-check':{
      const r=await send('check',{connector:id||'teams'});
      return popup('Conversation check',`<p>${r.ready?'Synthetic markers verified. A real send still needs a receipt.':'Use a private pop-out with the synthetic messages. Configure verified controls or use manual handoff.'}</p><pre>${e(pretty(r))}</pre>`);
    }
    case 'cp-map':return popup('Private chat setup',`<p>Choose an approved private conversation. Use only identifiers you verified on this computer. Read docs/copilot.md before mapping controls.</p>
      ${['teams','web'].map(k=>`<div class="row section"><h3>${k==='teams'?'Teams pop-out':'Edge web chat'}</h3>${badge(c.tested.includes(k)?'done':'queued',c.tested.includes(k)?'Receipt verified':c.configured.includes(k)?'Test needed':'Disconnected')}</div>
      ${bar(b('cp-config','Set up',k)+ (c.configured.includes(k)?b('cp-check','Check controls',k)+b('cp-remove','Disconnect',k,'danger') :''))}`).join('')}
      <p>After mapping, run the synthetic test from the installed folder only with permission to send a test message.</p><pre>python -m autoweb copilot check --connector teams --verify-return</pre>`);
    case 'cp-config':{
      const native=id==='teams';
      const items=['identity','conversation','human','assistant','complete','composer','send','attachment'];
      if(!native)items.push('file','sentFile');
      const names=['Signed-in account','Unique private thread','Latest outgoing message','Latest Copilot reply','Reply complete','Message box','Send button','Pending attachment','File input (optional)','Latest sent filename (optional)'];
      return popup(native?'Map Teams controls':'Map a web conversation',`
      <p>Use a synthetic chat. Enter the exact labels for the account and conversation.</p>
      <div class="fields"><label>Account label<input id="mapAccount"></label><label>Conversation label<input id="mapThread"></label></div>
      ${native?'<label>Full Teams executable path<input id="mapApp"></label><label>Exact pop-out title<input id="mapTitle"></label>':'<label>Exact private conversation URL<input id="mapUrl" type="url"></label>'}
      <h3>${native?'Windows Automation IDs':'CSS selectors'}</h3>
      <div class="fields">${items.map((key,i)=>`<label>${names[i]}<input data-control="${key}" autocomplete="off"></label>`).join('')}</div>
      <label><input type="checkbox" id="mapPrivate"> I verified this is a private Copilot conversation and each control has the stated role.</label>
      <p>Saving clears earlier test receipts. No message is sent.</p>`,b('cp-save','Save local mapping',id,'primary'));
    }
    case 'cp-save':{
      const config={connector:id,account:$('#mapAccount').value,thread:$('#mapThread').value,private:$('#mapPrivate').checked,
        controls:Object.fromEntries([...modal.querySelectorAll('[data-control]')].filter(el=>el.value).map(el=>[el.dataset.control,el.value])),
        ...(id==='teams'?{app:$('#mapApp').value,title:$('#mapTitle').value}:{url:$('#mapUrl').value})};
      await send('configure',{connector:id,config});break;
    }
    case 'cp-remove':await send('disconnect',{connector:id});break;
    case 'cp-register':{
      const jobs=state.jobs.filter(x=>x.trigger.kind==='manual'&&x.enabled);
      if(!jobs.length)throw Error('Enable a manual task first. Try First report on Home.');
      return popup('Register a reviewed task',`<label>Enabled task<select id="cpJob">${jobs.map(j=>`<option value="${e(j.id)}">${e(j.name)} · ${e(j.id)}</option>`).join('')}</select></label>
      <label>Public task alias<input id="cpAlias" placeholder="daily_report"></label>
      <label>Public input alias for SQL lookups only<input id="cpInput" placeholder="reports/x.csv"></label>
      <details><summary>Optional CSV return policy for verified Edge chats</summary>
      <p>Uploading shares data immediately. Allow only non-sensitive columns approved for this private chat. A separate Windows attachment test and request permission are required.</p>
      <label>Approved columns, separated by commas<input id="cpCols" placeholder="region,total"></label>
      <label>Maximum shared rows<input type="number" id="cpMax" min="1" max="10000" value="100"></label></details>
      <p>Only register jobs you trust. Each request document includes public aliases and the lookup key and output name. Use generic names.</p>`,b('cp-add','Register','','primary'));
    }
    case 'cp-add':await send('register',{alias:$('#cpAlias').value,id:$('#cpJob').value,source:$('#cpInput').value,columns:$('#cpCols').value,maxRows:+$('#cpMax').value});break;
    case 'cp-forget':await send('forget',{alias:id});break;
    case 'cp-start':
      if(!aliases.length)throw Error('Register a task first.');
      return popup('New request',`<label>Connection<select id="cpMode"><option value="manual">Manual handoff</option>${c.configured.map(k=>`<option value="${e(k)}">${e(k)} · private chat</option>`).join('')}</select></label>
        <label>Maximum rounds<input id="cpRounds" type="number" min="1" max="5" value="5"></label>
        <h3>Allow these tasks for this request</h3>${aliases.map(k=>`<label><input type="checkbox" data-cp-task="${e(k)}"> ${e(k)} · ${e(jobName(c.catalog[k]))}</label>`).join('')}
        <label><input type="checkbox" id="cpSummary"> Allow status and lookup counts to be returned</label>
        ${c.fileTested?Object.entries(c.sharing).map(([k,x])=>`<label><input type="checkbox" data-return-file="${e(k)}"> Share ${e(k)} via web · ${e(x.columns.join(', '))} · up to ${x.maximum} rows</label>`).join(''):''}
        <p>Automatic mode sends a summary to the pinned chat. A CSV is uploaded only for explicitly selected file returns. Manual handoff stays local.</p>`,b('cp-begin','Start request','','primary'));
    case 'cp-begin':await send('start',{connector:$('#cpMode').value,maximum:+$('#cpRounds').value,
        files:[...modal.querySelectorAll('[data-return-file]:checked')].map(x=>x.dataset.returnFile),tasks:[...modal.querySelectorAll('[data-cp-task]:checked')].map(x=>x.dataset.cpTask),summary:$('#cpSummary').checked});break;
    case 'cp-submit':return popup('Review Copilot reply',`<p>${c.design?'Paste the complete JSON proposal to review it locally. No actions run on import.':'Confirm the task is correct for this request. Paste only the complete JSON object. Valid tasks enter the local queue.'}</p><label>Load a local JSON reply<input type="file" id="cpFile" accept=".json"></label><textarea id="cpReply" rows="9" spellcheck="false" aria-label="Copilot reply"></textarea>`,b('cp-run',c.design?'Check proposal':'Verify and queue','','primary'));
    case 'cp-run':await send('submit',{response:$('#cpReply').value});break;
    case 'cp-stop':await send('stop');break;
  }
  modal.close();
  await refresh(true);
}
modal.addEventListener('change',async event=>{
  if(event.target.id!=='cpFile')return;
  const file=event.target.files[0],reply=$('#cpReply');
  reply.value='';
  try{
    if(!file||file.size>16384||!file.name.toLowerCase().endsWith('.json'))throw Error();
    reply.value=await file.text();
    reply.focus();
  }catch{if($('#poperror'))$('#poperror').textContent='Choose a JSON reply up to 16 KiB.'}
});

let draftId='',draftSeq=0,draftTimer;
const libraryApi=(op,data={})=>api('library',{op,...data});
function newDraftId(){
  clearTimeout(draftTimer);
  draftId=crypto.randomUUID().replaceAll('-','');
  draftSeq=0;
}
async function keepDraft(){
  clearTimeout(draftTimer);
  const id=draftId;
  const saved=await libraryApi('draft',{id,sequence:++draftSeq,job:draft,original,revision});
  if(id===draftId&&saved&&$('#draftStatus'))$('#draftStatus').textContent='Draft saved on this computer';
}
function scheduleDraft(){
  clearTimeout(draftTimer);
  if($('#draftStatus'))$('#draftStatus').textContent='Unsaved changes';
  if(state.library.autosave)draftTimer=setTimeout(()=>keepDraft().catch(err=>toast(err.message)),600);
}
async function deleteDraft(){
  clearTimeout(draftTimer);
  if(draftSeq)await libraryApi('deleteDraft',{id:draftId});
  draftSeq=0;
}
function draftList(){
  return state.library.drafts.map(d=>`<div class="list">${mark('report')}<div><h3>${e(d.name)}</h3><small>${date(d.updated)}</small></div>
    ${bar(b('lib-openDraft','Resume',d.id,'small')+b('lib-deleteDraft','Discard',d.id,'small danger'))}</div>`).join('')||empty('No drafts saved on this computer.');
}
function libraryView(){
  const {places,autosave}=state.library;
  const tasks=state.jobs.filter(j=>state.library.favorites.includes(j.id));
  return title('Library','Save local locations, work in progress and reusable tasks.',b('lib-new','Add location','','primary','plus'))+
    `<div class="columns section">
    <section class="panel"><h2>Saved locations</h2><p>Choose an alias in the builder to copy its value. Editing a location cannot change a saved task.</p>
    ${places.map(x=>`<div class="list"><div><h3>${e(x.alias)}</h3><small>${e(x.kind)} · ${e(x.value)}</small></div>${b('lib-forget','Remove',x.alias,'small quiet')}</div>`).join('')||empty('Add a file, website, folder or Windows application.')}</section>
    <section class="panel"><div class="row"><h2>Drafts</h2>${b('lib-auto',autosave?'Turn off autosave':'Enable autosave','','small')}</div><p>Drafts stay on this computer for up to 30 days. Keep passwords and keys out of task definitions.</p>${draftList()}</section></div>
    <section class="panel section"><h2>Reusable tasks</h2><p>Pin a task in Automations, then edit a copy here. Copies include the steps and locations. Each needs its own approvals.</p>
    ${tasks.map(j=>`<div class="list">${mark('Automations')}<div><h3>${e(j.name)}</h3><small>${j.steps.map(s=>e(meta.actions[s.op].label)).join(' → ')}</small></div>${bar(b('clone','Use as template',j.id,'small')+b('lib-favorite','Unpin',j.id,'quiet small'))}</div>`).join('')||empty('Pin your first reusable task in Automations.')}</section>`;
}
function quickPanel(){
  const pinned=state.jobs.filter(j=>state.library.favorites.includes(j.id)&&j.enabled&&j.trigger.kind==='manual');
  const active=state.runs.filter(r=>r.status==='running');
  const drafts=state.library.drafts;
  return (pinned.length?`<section class="panel section"><div class="row"><h2>Quick run</h2>${b('nav','Manage pins','Library','small quiet')}</div>
    ${bar(pinned.map(j=>b('queue',j.name,j.id,'','play')).join(''))}</section>`:'')+
    (active.length?`<section class="panel section"><div class="row"><h2>In progress</h2>${badge('running',active.length+' / '+state.capacity.workers+' workers')}</div>
    ${active.map(r=>{const job=state.jobs.find(x=>x.id===r.job),n=job?.steps.length||1;
      return `<div class="list"><div><h3>${e(jobName(r.job))}</h3><small>${e(runSummary(r))} · ${n} actions</small><progress value="${r.step}" max="${n}" aria-label="Current step"></progress></div>
        ${b('inspect','Details',r.id,'small')}${b('cancelRun','Stop run',r.id,'small danger')}</div>`}).join('')}</section>`:'')+
    (drafts.length?`<section class="panel section row"><div><h3>Continue editing ${e(drafts[0].name)}</h3><p>Draft saved ${date(drafts[0].updated)}</p></div>${bar(b('lib-openDraft','Resume',drafts[0].id,'small')+b('nav','All drafts','Library','small quiet'))}</section>`:'');
}
async function libraryCommand(cmd,id){
  if(cmd==='new')return popup('Add a location',`<label>Short name<input id="placeName" placeholder="reports"></label>
      <label>Type<select id="placeKind"><option value="file">File</option><option value="folder">Folder</option>
      <option value="app">Windows application</option><option value="url">Website</option></select></label>
      <label>Full path or approved HTTPS address<input autocomplete="off" id="placeValue"></label>
      ${meta.capabilities.windows?b('lib-browse','Browse…','','small'):''}
      <p>Do not save secrets or links containing access tokens.</p>`,b('lib-place','Save location','','primary'));
  if(cmd==='browse'){
    const kind=$('#placeKind').value;
    if(kind==='url')throw Error('Enter a clean website address.');
    const path=await api('choose',{kind:kind==='folder'?'folder':'file'});
    if(path)$('#placeValue').value=path;
    return;
  }
  if(cmd==='keep'){await keepDraft();return toast('Draft saved in Library')}
  if(cmd==='openDraft'){
    const saved=await libraryApi(cmd,{id});
    await refresh(true);
    const clash=saved.original&&state.revisions[saved.original]!==saved.revision;
    if(clash){saved.job.id='';saved.job.name+=' copy';toast('Saved task changed. Recovered as a new copy.')}
    edit(saved.job,!!saved.original&&!clash);
    draftId=id;draftSeq=saved.sequence;
    return;
  }
  if(cmd==='favorite')await libraryApi(cmd,{id,enabled:!state.library.favorites.includes(id)});
  else if(cmd==='place')await libraryApi(cmd,{id:$('#placeName').value,kind:$('#placeKind').value,value:$('#placeValue').value});
  else if(cmd==='autosave'||cmd==='auto')await libraryApi('autosave',{enabled:!state.library.autosave});
  else await libraryApi(cmd,{id});
  modal.close();
  await refresh(true);
}
function branchPreview(){
  let depth=0;
  return draft.steps.map((s,i)=>{
    if(['otherwise','end_if'].includes(s.op))depth=Math.max(0,depth-1);
    const label=s.op==='if_rows'?'If rows ≥ '+(s.minimum??'?'):meta.actions[s.op].label;
    const html='<div class="flowNode">'+b('jump',String(i+1)+'. '+('↳ '.repeat(depth))+label,i,'quiet small')+'</div>';
    if(s.op==='if_rows'||s.op==='otherwise')depth=Math.min(8,depth+1);
    return html;
  }).join('');
}

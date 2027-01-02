'use strict';
// Rendering functions run after app.js loads the shared authenticated Studio client.
let routePreview;
const desk=(op,id='',args={})=>api('console',{op,id,...args});
const designApi=(op,id='',args={})=>api('copilot',{op,id,...args});
const tool=(cmd,label,id='',cls='small')=>b('aw-'+cmd,label,id,cls);
const opt=(k,v,choices)=>`<select id="${k}">${Object.entries(choices).map(([key,title])=>`<option value="${e(key)}" ${v===key?'selected':''}>${e(title)}</option>`).join('')}</select>`;
const tick=(k,label,on)=>`<label class="tick"><input type="checkbox" id="${k}" ${on?'checked':''}>${e(label)}</label>`;
const promptField=(k,label,v='',hint='')=>`<label>${e(label)}<input id="${k}" value="${e(v)}" placeholder="${e(hint)}"></label>`;
const goals=[
 ['Excel & CSV','Make a formatted workbook from a local table.','report','csv excel workbook chart convert file'],
 ['SQL Lab','Run a reviewed query and check its results.','History','run sql query database download daily'],
 ['Compare files','Find changes between two large tables.','Library','compare reconcile two csv files difference changes match join'],
 ['Website','Test a page or record browser steps.','Record','browser edge chrome web scrape extract monitor'],
 ['Windows','Capture a named application control.','Templates','windows app desktop Excel refresh popup'],
 ['Copilot','Turn a Teams request into a draft.','Copilot','assistant copilot propose python generate'],
 ['First report','Practice using three local sample rows.','check','tutorial sample first starter learn schedule recurring repeat daily weekly']
];
const lessons=[
 ['First report','Start from the sample. Preview the steps, save, then choose Test.','The workbook contains North 36 and South 12.','Check the group key and amount column.',6],
 ['CSV to Excel','Start with a small CSV. Pick a text label and a numeric column.','Open Reports and check the Summary and Data sheets.','Keep leading zeroes in text columns.',0],
 ['SQL Lab','Practice with a permitted SELECT 1 AS demo in a local SQL file. Use a limit of 10.','Expect one result. Inspect the effective SQL date.','Never resubmit an uncertain query. Check history first.',1],
 ['Catch up after sleep','Set a weekday schedule on the sample. Use Latest only and check the Schedule page.','Missed dates remain available for individual recovery.','A sleeping computer resumes work after wake.',6],
 ['Browser recording','Open Record, select a browser, finish sign-in and record one safe read.','Preview the recorded actions before testing.','Repeat a missing selection using a unique label.',3],
 ['Windows controls','Choose a disposable window in Record. Capture a named control with Ctrl+Alt+F8.','Check the exact application, window and control.','Ctrl+Alt+F10 stops automation. Use only on an unlocked desktop.',4],
 ['Design with Copilot','Choose New draft in Copilot and start a manual request. Use the sample JSON in your instructions.','Review the resulting proposal and move it to the builder.','A proposal cannot grant itself permission.',5],
 ['Validate data','Add Check columns to the sample after Load. Require region and amount, then require four rows to practice a failure.','A failed sample will have no report. Correct the count and test again.','Check History for the failing step.',6],
 ['Parallel jobs','Save two independent copies of the sample. Test each. Create a third task and select After all.','It starts once both prerequisites succeed.','Enable the third task before running the other two.',6],
 ['Complete a routine','Start with CSV to Excel. Add a draft email and a weekday trigger, then run a supervised test.','An unsent .eml file appears next to the workbook.','Open the draft locally and attach the approved workbook yourself.',0]
];
function homeStart(){
  return `<section class="launchpad"><div><small>CREATE A WORKFLOW</small><h2>What would you like to do?</h2>
   <p>Start with a goal, try the sample or review a proposal from Teams.</p>
   ${bar(b('nav','Describe a task','Create','primary')+tool('guide','Guided setup')+b('nav','Explore all tools','Explore')+b('nav','Design with Copilot','Copilot'))}</div>
   <div class="route"><strong>01</strong> Choose a task <strong>02</strong> Test it yourself <strong>03</strong> Set your schedule</div></section>`;
}
function goalsView(){
  return `<div class="grid section">${goals.map(([name,help,ic,keywords],i)=>`<article class="card" data-terms="${e(keywords+' '+name+' '+help)}">${mark(ic)}<h3>${e(name)}</h3><p>${e(help)}</p>${tool('goal','Get started',i)}</article>`).join('')}</div>`;
}
function discover(){
  return title('Explore','Find a starting point or look up any action.',b('nav','Practice lessons','Academy'))+
   `<label class="section">Find a tool<input type="search" value="${e(searchTools)}" id="toolSearch" placeholder="Try compare two CSV files, SQL, Excel or schedule"></label>`+
   goalsView()+`<h2 class="section">Action reference</h2><section class="panel section">${Object.entries(meta.actions).map(([k,v])=>{
     const foreground=['desktop','deliver','python'].includes(k);
     const web=['monitor','web','lookup','sql','download'].includes(k);
     const help=foreground?'Plan an unlocked session. Check the target and permissions.':web?'Requires an approved site. Test silent mode before scheduling.':'Runs locally. Keep enough free storage for the inputs and output.';
     return `<details data-terms="${e(k+' '+v.label+' '+v.fields.join(' '))}"><summary>${e(v.label)}</summary>
       <p>${e(help)} ${v.review?'Review required.':''}</p><p>Fields · ${e(v.fields.join(', ')||'None')}</p>
       <p>${e(actionTip(k))}</p>${tool('try','Open example',k)}</details>`}).join('')}</section><p class="section" id="noTools" hidden>No matches. Try a shorter search.</p>`;
}
const actionNotes={
  checkpoint:'Save local rows for an explicit retry. Changed inputs or a modified checkpoint block reuse.',
  delta:'Compare unique IDs with this task’s last successful regular run. Only new and changed rows continue. An optional numeric column adds previous_value, difference and change. Its previous value stays in the local workspace. The first run includes everything.',
  collect:'Use as the first step of After all. It combines the last table from each prerequisite. Enter Data for Excel reports with a summary sheet. Choose date matching for late reports.',
  match:'Start with a primary file and a reference. A unique ID links the rows. Choose changes for a difference report.',
  stream:'Validate a large file and write the result directly to disk. Use Read before further table work.',
  sample:'Creates three rows with region and amount. No input file is needed.',
  read:'Load the current input or the last exported table. Select a worksheet by name for Excel.',
  validate:'Reject missing fields, duplicate identifiers or an unexpected number of rows.',
  quality:'Check finite numbers, an ISO date matching the report day or a numeric total.',
  workbook:'Build a workbook with a chart of the first 50 records. Add grouped totals or flag values below a threshold.',
  mail:'Create an unsent .eml file without recipients. No mail leaves this computer.',
  clean:'Remove duplicate rows and trim spaces. Pick an ID to deduplicate by one field.',
  filter:'Keep rows with a matching value in the chosen column.',sort:'Order the working table by one column.',
  map:'Keep and rename fields. Enter a JSON object mapping input names to output names.',
  calculate:'Add the result of an arithmetic operation on two columns to each row.',group:'Produce counts and totals by a category, such as region.',
  compare:'Compare two tables using a unique key.',join:'Add fields from another table using matching identifiers.',
  merge:'Append rows with compatible headers.',combine:'Read all matching tables in order. They must have matching columns.',
  export:'Write the current table inside a unique run folder. Use a plain filename such as totals.xlsx.',
  split:'Create several numbered CSVs, each with up to the chosen number of rows.',
  archive:'Keep a copy of the original input in Archive.',copy:'Copy the source under a new name inside this run.',
  lookup:'Use a CSV of numeric text IDs with a reviewed SELECT. Check missing IDs in the resulting workbook.',
  sql:'Select a local SQL file and an approved SQL Lab site. CREATE needs separate permission. For {{param.n}}, try bindings {"n":10}. Dates use YYYY-MM-DD.',
  python:'Review the complete source. The child process has your account permissions. Output is captured to text files.',
  monitor:'Check that expected text appears in one selected field.',download:'Wait for a file from an approved page and save it to the run folder.',
  web:'Record a browser routine or enter a reviewed workflow. Each row can supply recorded inputs.',
  desktop:'Pin a specific Windows application and title. Favour a named control over screen coordinates.',
  delay:'Wait a bounded number of seconds. For website changes use a recorded wait instead.',
  if_rows:'Start a branch based on the current table size. Add actions and End condition.',
  otherwise:'Run these steps when the previous condition was false.',end_if:'Continue after both sides of the branch.',
  guard:'Skip a fixed number of following steps when there are too few rows.',
  handoff:'Create a local summary alongside the report. Review before sharing.',
  deliver:'Attach only a fresh, approved export to a verified destination. Upload itself shares data.'
};
function actionTip(k){return actionNotes[k]||'Open an example and preview the configured steps.'}
let searchTools='';
function filterTools(){
  const tokens=searchTools.toLowerCase().split(/\s+/).filter(x=>x&&!['and','to','a','two','my','an','the','i','want'].includes(x));
  let show=0;
  for(const el of document.querySelectorAll('[data-terms]')){
    el.hidden=!tokens.every(x=>el.dataset.terms.toLowerCase().includes(x));if(!el.hidden)show++;
  }
  if($('#noTools'))$('#noTools').hidden=!!show;
}
document.addEventListener('input',ev=>{
  if(ev.target.id==='toolSearch'){searchTools=ev.target.value;filterTools()}
});
function academy(){
 return title('Academy','Practice with local examples and mark lessons complete at your own pace.')+
 `<div class="panel section">${state.lessons.length} of 10 lessons complete <progress max="10" value="${state.lessons.length}"></progress></div><div class="grid section">`+
 lessons.map(([name,body,success,repair,g],i)=>`<article class="card"><small>${state.lessons.includes(String(i))?'Completed':'Lesson '+(i+1)}</small><h3>${e(name)}</h3><p>${e(body)}</p><details><summary>Expected result and help</summary><p>${e(success)}</p><p>${e(repair)}</p></details>${bar(tool('goal','Practice',g)+tool('lesson','Mark done',i,'quiet small'))}</article>`).join('')+'</div>';
}
function waits(r){
  const wait=state.waiting[r.id];
  if(!wait||r.status!=='queued'||!wait.reason)return '';
  return `<section class="panel section"><h3>${e(jobName(r.job))}</h3><p>${e(wait.reason)} ${wait.wake>0?'Next check '+date(wait.wake):''}</p>
    ${bar((wait.wake<0?tool('start','Start now',r.id,'primary')+tool('later','Postpone 15 min',r.id):tool('recheck','Check now',r.id))+b('inspect','Details',r.id))}</section>`;
}
function scheduling(){
  const rows=state.occurrences;
  return `<section class="panel section"><h2>Scheduled dates</h2><p>Times use your laptop clock. Recovered work keeps its original report date.</p>
   ${rows.map((r,i)=>`<div class="row section"><div><strong>${e(jobName(r.job))}</strong><p>${date(r.due)} · ${e(r.state)}</p></div>
   ${['missed','skipped','expired','choose'].includes(r.state)&&!r.run?bar(tool('recover','Recover date',i)+(r.state==='choose'?tool('skip','Skip',i):'')):''}</div>`).join('')||empty('Scheduled dates appear after their due time.')}</section>`;
}
function draftPanel(){
 const c=state.copilot;
 return `<section class="panel section"><div class="row"><div><small>WORKFLOW DESIGNER</small><h2>Ask Copilot for a new workflow</h2></div>
 ${bar(tool('master','Master guide')+tool('design','New draft','','primary'))}</div><p>Start a request, then share the generated instructions with Copilot. Only drafts arrive here. Check code before testing.</p>
 ${c.proposals.map(x=>`<div class="row section"><h3>${e(x.name)}</h3>${tool('proposal','Review proposal',x.id)}</div>`).join('')}</section>`;
}
function preferencesView(){
 const p=state.preferences;
 return `<section class="panel section"><div class="row"><h2>Working on this laptop</h2>${tool('preferences','Change preferences')}</div>
 <p>${e(p.mode)} · Up to ${state.budget.workers} workers · ${p.dnd?'Do not disturb':'Alerts on'} ${e(state.budget.reason)}</p>
 <p>${e(p.backup||'Choose a backup folder outside the AutoWeb workspace.')}</p>
 ${p.backup?tool('backup','Back up now'):''}
 ${state.backups.map(x=>`<div class="row"><p>${date(x.at)}</p>${tool('snapshot','Preview restore',x.sha)}</div>`).join('')}</section>`;
}
function additional(){
 const active=state.runs.filter(r=>['running','queued','review','uncertain','held'].includes(r.status));
 if(page==='Activity')return title('Live activity','Every active run, including work waiting for you.')+
   active.map(waits).join('')+`<section class="panel section">${runs(active,'Nothing running right now.')}</section>`;
 if(page==='Reports')return title('Reports','Open an output or preview up to 20 rows on this computer.')+
   `<section class="panel section">${state.runs.filter(r=>r.output&&['done','held'].includes(r.status)).map(r=>`<div class="list">${mark('report')}<div><h3>${e(jobName(r.job))}</h3><small>${date(r.finished)} · ${e(r.status)} ${e(state.feedback[r.id]||'')}</small></div>${bar(tool('report','Preview',r.id)+(r.status==='done'?aid('report','File options',r.id):'')+b('inspect','Details',r.id,'small'))}</div>`).join('')||empty('Run a sample from Home to create your first report.')}</section>`;
 if(page==='Connections')return title('Connections','Your saved locations and the connections available on this laptop.')+
   `<div class="grid section"><article class="card"><h3>Installed browsers</h3><p>${e(meta.capabilities.browsers.join(', ')||'No standard browser detected')}</p>${b('nav','Record a task','Record')}</article>
   <article class="card"><h3>Private chat</h3><p>Verified · ${e(state.copilot.tested.join(', ')||'None yet')}</p>${b('nav','Set up Copilot','Copilot')}</article>
   <article class="card"><h3>Local aliases</h3><p>${state.library.places.length} saved locations</p>${b('nav','Manage in Library','Library')}</article></div>`;
 if(page==='Troubleshooting')return title('Troubleshooting','Check the failing step before retrying. Never repeat an uncertain submission.',b('diagnostics','Export diagnostics'))+
   `<section class="panel section"><h2>This laptop</h2><p>Python ${e(meta.capabilities.python)} · Node ${e(meta.capabilities.node)} · ${state.interactive?'Unlocked':'Locked'} · Emergency stop ${state.hotkey?'available':'unavailable'}</p>
   <p>${e(state.alert||state.budget.reason||'No coordinator warnings.')}</p>${state.jobs.filter(j=>j.error).map(j=>`<p>${e(j.name)} · ${e(j.error)}</p>`).join('')}</section>`+
   `<section class="panel section"><h2>Check these runs</h2>${runs(state.runs.filter(r=>['failed','uncertain','expired','held'].includes(r.status)),'No recent problems.')}</section>`;
 if(page==='Academy')return academy();
 if(page==='Explore')return discover();
 return '';
}

function setupPanel(){
 if(draft.version!==2)return `<div class="section">${tool('upgrade','Add background and recovery settings')}<p>Enables supervised testing for this task.</p></div>`;
 const p=draft.policy||{},t=draft.trigger;
 return `<details open class="section"><summary>Everyday settings</summary>
 <label>Execution ${opt('execution',p.mode||'assisted',{assisted:'Assisted · ask before opening',silent:'Silent · no visible browser',interactive:'Interactive · visible test'})}</label>
 ${tick('lockedMode','Allow tested silent reads while locked',p.locked)}
 ${tick('network','Check approved sites before startup',p.network!==false)}
 ${['interval','daily','monthly','weekdays'].includes(t.kind)?`<label>Missed reports ${opt('missed',p.missed||(t.catchup===false?'skip':'latest'),{latest:'Latest only',all:'Recover a limited backlog',ask:'Ask on return',skip:'Skip missed runs'})}</label>
 ${promptField('backlog','Automatic backlog limit',p.limit||10)}${promptField('deadline','Deadline in minutes after due time',p.deadline||'')}`:''}
 ${t.kind==='watch'?`<label>Matching files ${opt('selection',p.inputs||'latest',{latest:'Newest complete file',each:'Every new file',ask:'Ask before each file',combine:'Combine with the first step'})}</label>
 ${promptField('csvColumns','Approved CSV columns in order',p.columns?.join(', ')||'')}`:''}
 <label>Resource use ${opt('resources',p.resources||'adaptive',{adaptive:'Use laptop speed settings',light:'Run this task alone'})}</label>
 <label>Report folders ${opt('layout',p.layout||'run',{run:'Per run',daily:'Daily',weekly:'Weekly',monthly:'Monthly'})}</label>
 ${tick('anomaly','Hold unusual report sizes for review',p.anomaly!==false)}
 ${promptField('deviation','Row count change to flag (%)',p.threshold||50)}
 ${tick('notification','Notify me when this report finishes',p.notify!==false)}
 <label>Private Teams feedback ${opt('shareMode',p.sharing||'local',{local:'Local only',summary:'Approved counts and status',offer:'Counts and a local attachment preview'})}</label><small>Link a verified Teams chat separately in task options. Attachments require manual review.</small>
 </details>`;
}
function grantPanel(s,i){
 if(draft.version!==2)return '';
 const choices={ask:'Ask for this run',repeat:'Remember exact revision',manual:'Manual runs only',disabled:'Block until edited'};
 if(s.op==='lookup'&&draft.trigger.kind==='watch')choices.inputs='Allow approved CSV schema';
 return `<p>${e(actionTip(s.op))}</p>${meta.actions[s.op].review||s.op==='monitor'?`<label>Permission ${opt('stepGrant-'+i,draft.policy?.permissions?.[i+1]||'ask',choices)}</label>`:''}
 ${tick('pause-'+i,'Require review before starting this run',draft.policy?.pauseBefore?.includes(i+1))}`;
}
document.addEventListener('change',ev=>{
 if(page!=='Builder'||draft.version!==2||!view.contains(ev.target))return;
 const el=ev.target,k=el.id;
 const keys={execution:'mode',resources:'resources',lockedMode:'locked',network:'network',missed:'missed',backlog:'limit',deadline:'deadline',
             selection:'inputs',csvColumns:'columns',layout:'layout',anomaly:'anomaly',deviation:'threshold',notification:'notify',shareMode:'sharing'};
 if(!Object.hasOwn(keys,k)&&!k.startsWith('stepGrant-')&&!k.startsWith('pause-'))return;
 change(()=>{
   const p=draft.policy??={};
   if(k.startsWith('stepGrant-')){(p.permissions??={})[+k.split('-')[1]+1]=el.value;return}
   if(k.startsWith('pause-')){
     const checked=new Set(p.pauseBefore||[]),n=+k.split('-')[1]+1;
     el.checked?checked.add(n):checked.delete(n);p.pauseBefore=[...checked];return;
   }
   let v=el.type==='checkbox'?el.checked:el.value;
   if(v===''){delete p[keys[k]];return}
   if(['deadline','backlog','deviation'].includes(k))v=Number(v);
   if(k==='csvColumns')v=v.split(',').map(s=>s.trim()).filter(Boolean);
   p[keys[k]]=v;
 });
});
let chosen,proposal,repairRun;
function canSample(i){
 const supported=['read','sample','clean','filter','map','calculate','sort','group','validate','quality'];
 return ['sample','read'].includes(draft.steps[0]?.op)&&draft.steps.slice(0,i+1).every(s=>supported.includes(s.op));
}
function beginGuide(id,suggested=false){
 if(!suggested){goalHint='';selectedSchedule='manual';scheduleAt='09:00'}
 const i=Number(id);
 if(i===3||i===4){modal.close();return go('Record')}
 if(i===5){modal.close();return go('Copilot')}
 chosen=i;
 const files=i===1?promptField('guideFile','SQL file','','C:\\Reports\\query.sql')+promptField('guideUrl','Approved SQL Lab URL'):
  i===6?'':promptField('guideFile','Input CSV')+(i===2?promptField('reference','Previous CSV'):'')+
  promptField('keyCol',i===2?'Unique identifier':'Label column',i===2?'id':'region')+(i===0?promptField('amountCol','Amount column','amount'):'');
 return popup(goals[i][0],`<p>1 · Choose inputs and output. The builder opens next so you can review actions, timing and permissions.</p>${files}
 ${promptField('guideName','Task name',goals[i][0]+' report')}${promptField('guideOutput','Output filename','report.xlsx')}
 <label>When ${opt('guideWhen',selectedSchedule,{manual:'On demand',daily:'Daily',weekdays:'Weekdays'})}</label>${promptField('guideTime','Time if scheduled',scheduleAt)}
 ${i===0?tick('guidePivot','Add a sheet of grouped totals',/pivot|group|total/.test(goalHint)):''}
 <p>2 · Save for testing. 3 · Run a supervised test and verify the result before you activate the schedule.</p>`,tool('create','Open in builder','','primary'));
}
function fromGuide(){
 const name=$('#guideName').value;
 const job={name,id:name.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'').slice(0,60),
   version:2,policy:{mode:chosen===1?'assisted':'silent'},trigger:{kind:'manual'},steps:[]};
 const out=$('#guideOutput').value;
 const kind=$('#guideWhen').value;
 if(kind!=='manual')job.trigger={kind,time:$('#guideTime').value};
 if(chosen!==6)job.source=$('#guideFile').value;
 const key=$('#keyCol')?.value;
 if(chosen===0)job.steps=[{op:'read'},{op:'workbook',name:out,column:$('#amountCol').value,key,pivot:$('#guidePivot').checked}];
 if(chosen===1)job.steps=[{op:'sql',url:$('#guideUrl').value,browser:'edge',limit:10},{op:'read'},{op:'validate'},{op:'export',name:out}];
 if(chosen===2)job.steps=[{op:'match',file:$('#reference').value,mode:'changes',key,name:out}];
 if(chosen===6)job.steps=[{op:'sample'},{op:'group',key:'region',column:'amount'},{op:'export',name:out}];
 modal.close();edit(job);
}
function exampleStep(op){
 const t=meta.templates.find(j=>j.steps.some(s=>s.op===op));
 if(t&&op!=='lookup')return edit({...structuredClone(t),version:2,id:'',policy:{mode:'assisted'}});
 const workbook={op:'workbook',key:'region',column:'amount',name:'chart.xlsx'};
 const examples={delta:{op,key:'region'},quality:{op,numbers:'amount',total:'amount',equals:'48'},workbook,mail:{op,subject:'Weekly report',message:'Please review the attached report.'},
    filter:{op,column:'region',equals:'North'},sort:{op,column:'amount'},clean:{op},map:{op,columns:{amount:'value'}},
    calculate:{op,left:'amount',right:'amount',column:'double',operator:'+'},delay:{op,seconds:1},split:{op,size:2},
    guard:{op,minimum:1,skip:1},match:{op,file:'Inbox/old.csv',key:'id',name:'joined.csv',mode:'left'},
    join:{op,key:'id',file:'Inbox/second.csv'},merge:{op,file:'Inbox/second.csv'},stream:{op,name:'large.xlsx'}};
 const input=['match','stream','join','merge'].includes(op);
 const job={version:2,id:'',name:meta.actions[op].label,trigger:{kind:'manual'},policy:{mode:'assisted'},steps:[{op:'sample'},examples[op]||{op}]};
 if(input){job.source='Inbox/input.csv';job.steps[0]={op:'read'}}
 if(['match','stream'].includes(op))job.steps.shift();
 if(['if_rows','otherwise','end_if'].includes(op))job.steps=[{op:'sample'},{op:'if_rows',minimum:2},workbook,{op:'otherwise'},{op:'export',name:'small.xlsx'},{op:'end_if'}];
 if(op==='delta')job.steps.splice(1,0,{op:'group',key:'region',column:'amount'});
 if(op==='collect'){job.steps=[{op}];job.trigger={kind:'after_all',jobs:[],pairBy:'date'}}
 if(op==='lookup')return copilotCommand('cp-lookup','');
 if(!['if_rows','otherwise','end_if','workbook','match','stream'].includes(op))job.steps.push({op:'export',name:'sample.xlsx'});
 edit(job);
}
async function extras(cmd,id){
 const job=state.jobs.find(j=>j.id===id);
 switch(cmd){
 case 'sampleRows':{
   const preview=await desk('sampleRows','',{job:{...clean(draft),steps:draft.steps.slice(0,+id+1)}});
   return popup('Preview after step '+(+id+1),`<p>Up to 100 local input rows. Checks apply to this sample. Nothing saved.</p><pre>${e(pretty(preview))}</pre>`);
 }
 case 'guide':return popup('Choose your goal',goalsView());
 case 'goal':return beginGuide(id);
 case 'create':return fromGuide();
 case 'try':return exampleStep(id);
 case 'upgrade':change(()=>{draft.version=2;draft.policy={mode:'assisted'}});build();return;
 case 'test':return popup('Test '+job.name,`<p>This is a real run. ${job.trigger.kind==='after'?'The latest successful local output from the prerequisite is used, including a test output. ':''}External actions can take effect. Review each step. Scheduling remains off until the test passes and you enable it.</p><pre>${e(pretty(clean(job)))}</pre>`,tool('confirmTest','Queue supervised test',id,'primary'));
 case 'confirmTest':{
   const status=await desk('test',id);
   page=status==='review'?'Approvals':'Activity';toast('Test queued. Check the result before enabling.');break;
 }
 case 'start':case 'later':case 'recheck':case 'accept':case 'dismiss':case 'lesson':case 'backup':
   await desk(cmd,id);break;
 case 'recover':case 'skip':{
   const r=state.occurrences[+id];await desk(cmd,r.job,{anchor:r.anchor,due:r.due});break;
 }
 case 'report':{
   const rows=await desk('report',id);
   return popup('Local preview',`<p>First 20 rows and 25 columns. Values are shortened. No attachment has been sent.</p><pre>${e(pretty(rows))}</pre>`,b('inspect','Details',id));
 }
 case 'master':return download('Copilot-Designer.md',await desk('master'));
 case 'repair':case 'design':repairRun=cmd==='repair'?id:null;
   return popup('Prepare a workflow request',`${repairRun?'<p>The request includes action names, status and step number. The error text, file names and contents stay here. Check any uncertain action before testing the replacement.</p>':''}<p>Select only aliases you want Copilot to see. The document omits private paths and URLs.</p>
    ${state.library.places.map(p=>tick('alias-'+p.alias,p.alias+' · '+p.kind,false)).join('')}
    <label>Approved terminology and schema descriptions<textarea id="terms" maxlength="2000" placeholder="Example: region means sales area"></textarea></label>
    <p>Use only approved definitions. Keep real records, credentials and private addresses out.</p>
    ${tool('loadTerms','Load saved terms')}${tick('keepTerms','Remember these terms locally',false)}
    <label>Get the reply ${opt('designSource','manual',{manual:'Paste or import a reply',teams:'Verified Teams pop-out'})}</label>
    <p>Teams needs an unlocked, verified private conversation. A proposal never runs on arrival.</p>`,tool('begin','Start request','','primary'));
 case 'loadTerms':$('#terms').value=await desk('terms');return;
 case 'begin':
    await designApi('design','',{terms:$('#terms').value,remember:$('#keepTerms').checked,repair:repairRun,connector:$('#designSource').value,aliases:state.library.places.filter(x=>$('#alias-'+x.alias)?.checked).map(x=>x.alias)});page='Copilot';break;
 case 'proposal':{
   proposal=await designApi('preview',id);
   return popup('Review workflow proposal',`<p>Check every field. This draft has no permissions. It will open as a new task.</p>
    ${proposal.repair?`<p>Original · ${e(proposal.repair.actions.join(' → '))}</p><p>Proposed · ${e(proposal.job.steps.map(s=>s.op).join(' → '))}</p>`:''}
    ${summaryPanel(proposal.job)}<pre>${e(pretty(proposal.job))}</pre>${proposal.script?`<p>Source proposed by Copilot. Python has your account permissions. Only store reviewed, approved code.</p><pre>${e(proposal.script.text)}</pre>${tick('reviewCode','I reviewed this source and want a local copy',false)}`:''}`,
     tool('discard','Reject',id,'danger')+tool('adopt','Open draft',id,'primary'));
 }
 case 'discard':await designApi('discard',id,{pin:proposal.pin});break;
 case 'adopt':{
   const key=await designApi('adopt',id,{pin:proposal.pin,codeReviewed:!!$('#reviewCode')?.checked});
   modal.close();return libraryCommand('openDraft',key);
 }
 case 'link':routePreview=await desk('destination',id);return popup('Share with a verified Teams chat?',`<p>Task <strong>${e(routePreview.name)}</strong></p><p>Account <strong>${e(routePreview.account)}</strong> · Private conversation <strong>${e(routePreview.thread)}</strong></p><p>Link this revision to the account and conversation above. Future successful runs may send status and row counts when unlocked. If you enabled error help, failures send a step number and action name. No content or files are sent automatically.</p>`,tool('connect','Link this revision',id,'primary'));
 case 'connect':case 'unlink':await desk('link',id,{enable:cmd==='connect',pin:routePreview?.pin});break;
 case 'preferences':{
   const p=state.preferences;
   return popup('Your laptop',`<label>Speed ${opt('speed',p.mode,{adaptive:'Balanced · adaptive',light:'Quiet · one job',fast:'Performance · configured limits'})}</label>
    ${tick('dnd','Do not disturb · hold interactive tasks and mute alerts',p.dnd)}
    ${promptField('quiet','Quiet hours',p.quiet,'22:00-07:00')}
    ${tick('errors','Ask for help using fixed error summaries on linked Teams tasks',p.errors)}
    ${promptField('backupFolder','Local backup folder',p.backup)}
    <p>Back up definitions only. Use a private folder outside the runner. Re-enter sensitive fields after restoring. Keep approved source files separately.</p>`,tool('savePrefs','Save preferences','','primary'));
 }
 case 'savePrefs':await desk('preferences','',{values:{mode:$('#speed').value,dnd:$('#dnd').checked,errors:$('#errors').checked,quiet:$('#quiet').value,backup:$('#backupFolder').value.trim()}});break;
 case 'snapshot':{
   const x=await desk('preview',id);
   return popup('Restore preview',`<p>Existing tasks stay untouched. Recovered drafts need new IDs and testing. ${x.localOnly.length} local tasks are absent from this backup.</p>
   <label>Restore as drafts ${opt('restoreChoice','*',{'*':'All tasks',...Object.fromEntries(x.items.map(it=>[it.job.id,it.job.name]))})}</label>
   ${x.items.map(it=>`<div class="section"><strong>${e(it.job.name)} · ${e(it.state)}</strong><p>Re-enter · ${e(it.reenter.join(', ')||'No removed fields')}</p></div>`).join('')}`,tool('restore','Restore to Library',id,'primary'));
 }
 case 'restore':await desk('restore',id,{selection:$('#restoreChoice').value});page='Library';break;
 }
 modal.close();await refresh(true);
}

'use strict';
// Public navigation is grouped by intent. Existing routes and draft guards stay shared.
const sections={
  Home:['Academy'],Create:['Explore','Templates','Record','Copilot'],
  Automations:['Schedule','Inbox','Library'],Activity:['Approvals','History','Recovery'],
  Reports:[],Settings:['Connections','Troubleshooting']
};
let advanced=localStorage.getItem('awLayout')==='advanced';
let checks=[],recipeForm,goalHint='',selectedSchedule='manual',scheduleAt='09:00';
const aid=(name,label,id='',cls='small')=>b('assist-'+name,label,id,cls);
function navigation(){
  const root=page==='Builder'?'Create':Object.keys(sections).find(k=>k===page||sections[k].includes(page));
  const nav=$('#nav'),tabs=$('#subnav');
  if(!nav.childElementCount){
    nav.innerHTML=Object.keys(sections).map(k=>b('nav',k,k,'',({Create:'plus',Activity:'History'})[k]||k)).join('');
  }
  const pin=root+'-'+advanced;
  if(tabs.dataset.group!==pin){
    tabs.dataset.group=pin;
    const links=advanced?Object.values(sections).flat():sections[root]||[];
    tabs.innerHTML=links.map(k=>b('nav',k,k,'small quiet')).join('');
    tabs.hidden=!links.length;
    $('#mode').innerHTML=aid('search','Find a tool  ·  Ctrl K')+aid('mode',advanced?'Use simple layout':'Show all tools');
  }
  for(const item of document.querySelectorAll('nav button')){
    const here=item.dataset.id===page;
    item.classList.toggle('active',here||item.dataset.id===root);
    if(here)item.setAttribute('aria-current','page');
    else item.removeAttribute('aria-current');
  }
}

function createHub(){
  return title('Create','Start with a sentence or a recipe. Every route opens a draft for your review.',aid('recipe','Try a recipe')+b('import','Import recipe'))+
    `<section class="panel section"><h2>Describe your task</h2>
      <p>Local suggestions use keywords and timing. For complex requests, use the Copilot designer. Leave private details out.</p>
      <label>What would help you today?<input id="intent" type="text" maxlength="400" placeholder="Make a sales chart from a CSV every weekday at 09:30"></label>
      ${bar(aid('suggest','Suggest steps','','primary')+tool('guide','Guided setup')+b('nav','Ask Copilot','Copilot'))}</section>
    <h2 class="section">Choose a starting point</h2>${goalsView()}
    <section class="panel section"><h2>Reuse a process</h2><p>Combine recorded steps from saved browser and Windows tasks in the builder. Copies need their own permissions.</p>
    ${bar(b('nav','Record','Record')+b('nav','Library','Library')+aid('recipeFile','Download sample recipe'))}</section>`;
}

function suggest(){
  const text=$('#intent').value.trim().toLowerCase();
  if(!text)return toast('Describe a task or choose a starting point.');
  const scores=[
    /excel|csv|table|chart|workbook|file|pivot/,/sql|query|queries|database/,
    /compare|difference|reconcil|yesterday|prior/,/website|browser|download|portal|web page/,
    /windows|desktop|application/,/copilot|teams|chat/,/example|practice|sample/
  ];
  const ids=[5,4,1,2,3,0,6].filter(i=>scores[i].test(text));
  selectedSchedule=/weekday|monday to friday/.test(text)?'weekdays':/daily|every day/.test(text)?'daily':'manual';
  scheduleAt=text.match(/\b(?:[01]\d|2[0-3]):[0-5]\d\b/)?.[0]||'09:00';
  goalHint=text;
  const list=ids.length?ids:[0,1,2,3,4,5,6];
  popup('Choose the closest match',`<p>${ids.length?'Choose a starting point and review any missing steps.':'Try one of these guided examples.'} Timing for reports · ${e(selectedSchedule)} ${selectedSchedule==='manual'?'':e(scheduleAt)}</p>`+
    list.map(i=>`<div class="list"><div><h3>${e(goals[i][0])}</h3><p>${e(goals[i][1])}</p></div>${aid('pick','Choose',i)}</div>`).join('')+
    (/balance|lookup|accounts/.test(text)?`<p>For numeric IDs in a CSV and a reviewed SELECT, use the lookup template.</p>${b('cp-lookup','CSV lookup')}`:''));
}

function palette(query=''){
  const terms=query.toLowerCase().trim().split(/\s+/);
  const entries=[...Object.entries(sections).flatMap(([k,v])=>[k,...v]).map(k=>[k,'route',k]),
    ...Object.entries(meta.actions).map(([k,x])=>[x.label+' · '+k,'action',k])];
  $('#palette').innerHTML=entries.filter(([s])=>terms.every(w=>s.toLowerCase().includes(w))).map(([s,kind,k])=>
    aid(kind,s,k,'quiet')).join('')||'<p>Try a shorter search or browse Explore.</p>';
}
document.addEventListener('keydown',event=>{
  if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='k'&&!modal.open&&state){
    event.preventDefault();assistant('search','');
  }else if(event.key==='Enter'&&event.target.id==='intent'){suggest()}
});
document.addEventListener('input',event=>{
  if(event.target.id==='findTool')palette(event.target.value);
});

function summaryPanel(job){
  const p=job.policy||{},steps=job.steps;
  const sites=steps.filter(s=>['web','sql','lookup','monitor','download','deliver'].includes(s.op));
  const attended=steps.some(s=>['python','desktop','deliver'].includes(s.op));
  const locations=[...new Set([job.source,job.trigger.folder,...steps.flatMap(s=>[s.app,s.folder,s.file,s.url,s.flow?.url])].filter(Boolean))];
  const outputs=steps.filter(s=>s.name).map(s=>(s.outputKey?s.outputKey+' → ':'')+s.name);
  if(steps.some(s=>s.op==='sql'))outputs.push('SQL results if returned');
  const approvals=steps.flatMap((s,i)=>meta.actions[s.op].review||s.op==='monitor'||p.pauseBefore?.includes(i+1)||p.permissions?.[i+1]?
    ['Step '+(i+1)+' · '+(p.pauseBefore?.includes(i+1)?'ask':p.permissions?.[i+1]||'ask')]:[]);
  const details=[
    ['When',desc(job.trigger)+(state.schedule[job.id]&&job.enabled?' · Next '+date(state.schedule[job.id]):'')],
    ['While you work',attended?'Requires an unlocked session':sites.length?(p.mode==='silent'?'Background browser · fails closed if unavailable':'Visible browser'):'Local background work'],
    ['Inputs and apps',locations.join(' · ')||'No external input specified'],
    ['Approval',approvals.join(', ')||'Local steps only'],
    ['Result',outputs.length?'Output / '+outputs.join(', '):'Activity → Details'],
    ['On interruption','Verify uncertain actions in Recovery. Missed dates · '+(p.missed||(job.trigger.catchup===false?'skip':'latest'))]
  ];
  return '<dl class="facts">'+details.map(([k,v])=>`<dt>${e(k)}</dt><dd>${e(v)}</dd>`).join('')+'</dl>';
}
function difference(job,prior){
  if(!prior)return '';
  const fields=['trigger','source','policy','timeout','priority','expires','name','version'];
  const changes=fields.filter(k=>pretty(job[k])!==pretty(prior[k]));
  for(let i=0;i<Math.max(job.steps.length,prior.steps.length);i++){
    const a=prior.steps[i],c=job.steps[i];
    if(pretty(a)!==pretty(c))changes.push('Step '+(i+1)+' · '+(a?.op||'new')+' → '+(c?.op||'removed')+(a?.op===c?.op?' (settings changed)':''));
  }
  return `<p class="callout">${e(changes.length?'Changes · '+changes.join(', '):'No changes to the saved version.')}</p>`;
}

function recoveryView(){
  const failed=state.runs.filter(r=>['failed','uncertain','held','expired'].includes(r.status));
  return title('Recovery','Resolve outstanding results before retrying. A finished external action may have succeeded even if a receipt is missing.',aid('check','Check my computer'))+
    `<section class="panel section"><h2>Needs attention</h2>${runs(failed,'No recent failures or holds.')}
    ${state.jobs.filter(j=>j.error).map(j=>`<div class="list"><div><h3>${e(j.name)}</h3><p>${e(j.error)}</p></div>${b('edit','Review',j.id)}</div>`).join('')}</section>`+
    state.runs.map(waits).join('')+scheduling();
}
function checkPanel(){
  popup('Check my computer',`<p>Local checks only. Test each browser mode separately. Visible tests open a temporary blank window. No work site or saved profile is used.</p>
    ${checks.map(x=>`<div class="list"><div><h3>${e(x.label)}</h3><small>${e(x.advice)} ${x.seconds!=null?e(x.seconds)+' s':''}</small></div>${badge(x.ok?'done':'queued',x.ok?'Passed':'Check')}</div>`).join('')}
    ${meta.capabilities.browsers.map(browser=>bar(['silent','visible'].map(mode=>aid('probe','Test '+browser+' · '+mode,browser+'/'+mode)).join(''))).join('')}
    <p>Diagnostics include capability names, versions, check results, statuses and step numbers. Paths, queries and raw errors stay out.</p>`,b('diagnostics','Export diagnostics'));
}

const exampleRecipe={
 version:3,id:'regional-summary',name:'Regional summary',trigger:{kind:'manual'},policy:{mode:'silent'},
 parameters:{filename:{label:'Workbook name',type:'filename',default:'regional.xlsx'},minimum:{label:'Minimum rows',type:'integer',default:1}},
 components:{checked:[{op:'sample'},{op:'validate',required:'region,amount',minimum:{$param:'minimum'}},{op:'checkpoint'}]},
 steps:[{use:'checked'},{op:'workbook',key:'region',column:'amount',pivot:true,highlightBelow:'15',name:{$param:'filename'}}],outputs:{regional:4}
};
function recipeInputs(job){
  recipeForm=job;
  const fields=Object.entries(job.parameters||{});
  if(fields.length>64)throw Error('Use at most 64 inputs.');
  popup('Fill in the recipe',`<p>${e(job.name)} · Review the expanded steps in the builder before testing.</p>`+
    fields.map(([name,field],i)=>`<label>${e(field.label||name)} · ${e(field.type)}
      <input id="param-${i}" value="${e(field.default)}" autocomplete="off"></label>`).join(''),aid('expand','Review steps','','primary'));
}
function inputPanel(){
  return `<section class="section"><h3>Column mapping</h3><p>Drop a CSV or TSV to detect its headers locally. Set the original source path above for future runs.</p>
   <input type="file" id="columnFile" accept=".csv,.tsv"><div id="mappings"></div></section>`;
}
document.addEventListener('change',async event=>{
  if(event.target.id!=='columnFile')return;
  const file=event.target.files[0],panel=$('#mappings');
  if(!file)return;
  panel.textContent='Checking headers…';
  try{
    const line=(await file.slice(0,65536).text()).split(/\r?\n/,1)[0];
    if(!line||line.length>=65535||!/\.([ct]sv)$/i.test(file.name))throw Error('Choose a CSV or TSV with a simple header row.');
    const fields=await desk('columns','',{line,tsv:/\.tsv$/i.test(file.name)});
    if(event.target.files[0]!==file)return;
    panel.innerHTML=fields.map(x=>`<label>${e(x)}<input data-column="${e(x)}" value="${e(x)}"></label>`).join('')+
      '<p>Clear an output name to omit that column.</p>'+aid('map','Add mapping step');
  }catch(error){panel.textContent=error.message}
});

async function assistant(cmd,id){
  switch(cmd){
    case 'mode':
      advanced=!advanced;
      localStorage.setItem('awLayout',advanced?'advanced':'simple');
      return navigation();
    case 'search':
      popup('Find a tool','<input type="search" id="findTool" aria-label="Find a tool" placeholder="Search pages and actions"><div id="palette"></div>');
      palette();$('#findTool').focus();return;
    case 'route':modal.close();return click('nav',id);
    case 'action':modal.close();return page==='Builder'?click('add',id):exampleStep(id);
    case 'suggest':return suggest();
    case 'pick':return beginGuide(id,true);
    case 'check':
      checks=await api('readiness');return checkPanel();
    case 'probe':{
      const [browser,mode]=id.split('/');
      const result=await api('readiness',{browser,mode});
      checks=checks.filter(x=>x.label!==result.label).concat(result);
      if(modal.open&&modal.querySelector('[data-cmd=assist-probe]'))checkPanel();
      return;
    }
    case 'report':{
      const other=state.runs.filter(r=>r.status==='done'&&r.output&&r.id!==id);
      return popup('Verified report',`<p>Choose an approved location. Download saves a copy through this browser. Archive copies to your local Archive folder. The original stays in place. These controls support tables up to 8 MiB.</p>
        ${bar(aid('download','Download a copy',id)+aid('archive','Archive a copy',id))}
        ${other.length?`<h3 class="section">Compare to a previous report</h3><label>Earlier output<select id="previousFile">${other.map(r=>`<option value="${e(r.id)}">${e(jobName(r.job))} · ${date(r.finished)}</option>`).join('')}</select></label>
        ${promptField('compareKey','Unique ID column','id')}<p>Excel comparisons use the Data sheet.</p>${aid('diff','Compare rows',id)}`:''}
        <p role="status" id="reportResult"></p>`);
    }
    case 'archive':{
      const path=await desk('archiveReport',id);
      if($('#reportResult'))$('#reportResult').textContent='Saved '+path;
      return;
    }
    case 'diff':{
      const result=await desk('compareReports',id,{other:$('#previousFile').value,column:$('#compareKey').value});
      if($('#reportResult'))$('#reportResult').textContent=result.added+' added · '+result.removed+' removed · '+result.changed+' changed';
      return;
    }
    case 'download':{
      const [rid,key]=id.split(':');
      const file=await desk('downloadReport',rid,{key});
      const bytes=Uint8Array.from(atob(file.body),x=>x.charCodeAt(0));
      return download(file.name,bytes,'application/octet-stream');
    }
    case 'recipe':return recipeInputs(exampleRecipe);
    case 'recipeFile':return download('regional.recipe.json',pretty(exampleRecipe));
    case 'expand':{
      const values=Object.fromEntries(Object.entries(recipeForm.parameters||{}).map(([name,field],i)=>{
        const v=$('#param-'+i).value;
        return [name,field.type==='integer'&&v!==''?Number(v):v];
      }));
      const job=await api('compile',{job:recipeForm,values});
      modal.close();return edit(job);
    }
    case 'reuse':{
      const tasks=state.jobs.filter(j=>j.id!==original);
      if(!tasks.length)throw Error('Save a routine first. You can start with a recording.');
      return popup('Insert saved steps',`<p>Copy only the actions into this draft. Check every path and permission. Triggers, source files and grants stay with the original.</p>
        ${tasks.map(j=>`<div class="list"><div><h3>${e(j.name)}</h3><p>${e(j.steps.map(s=>meta.actions[s.op].label).join(' → '))}</p></div>${aid('insert','Insert',j.id)}</div>`).join('')}`);
    }
    case 'insert':{
      const task=state.jobs.find(j=>j.id===id);
      if(!task||task.steps.length+draft.steps.length>200)throw Error('Choose a shorter task.');
      change(()=>draft.steps.push(...structuredClone(task.steps)));
      modal.close();build();return;
    }
    case 'map':{
      const entries=[...view.querySelectorAll('[data-column]')].map(el=>[el.dataset.column,el.value.trim()]).filter(([,v])=>v);
      if(!entries.length||new Set(entries.map(([,v])=>v)).size!==entries.length)throw Error('Give the retained columns distinct names.');
      change(()=>{
        if(!draft.steps.length)draft.steps.push({op:'read'});
        draft.steps.push({op:'map',columns:Object.fromEntries(entries)});
      });
      build();return;
    }
    case 'compare':{
      const [key,i]=id.split(':'),current=state.jobs.find(j=>j.id===key),previous=versions[i]?.job;
      if(!current||previous?.id!==key)throw Error('Open task options again.');
      return popup('Compare versions',difference(current,previous)+`<details><summary>Saved revision</summary><pre>${e(pretty(previous))}</pre></details><details><summary>Current</summary><pre>${e(pretty(clean(current)))}</pre></details>`,b('restore','Open saved revision',id));
    }
  }
}

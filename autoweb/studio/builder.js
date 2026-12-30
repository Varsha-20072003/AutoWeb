'use strict';
get('report').onclick=async()=>{
  const {html}=await request('/report');
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob([html],{type:'text/html'}));
  link.download='autoweb-report.html';
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
};
get('reviewBatch').onclick=()=>send('recovery');
for (const command of ['lookup','confirmed','prevented']) get(command).onclick=async()=>{
  const raw=get('rowId').value;
  if (!raw.trim()) return get('rowId').focus();
  const id=get('idType').value==='Text'?raw:Number(raw);
  if (command==='lookup') return send('recovery',{value:{id}});
  const receipt=get('receipt').value.trim();
  if (!receipt) return get('receipt').focus();
  if (confirm('Record '+command+' for ID '+raw+'? Verify this decision against the destination first.')) {
    if (await send('recovery',{value:{id,outcome:command,receipt}})) get('receipt').value='';
  }
};

const fields={
  click:['css','approval','expect'], fill:['css','variable','approval'],select:['css','variable','approval'],
  check:['css','approval'],uncheck:['css','approval'],press:['css','key','approval'],
  wait:['css'],text:['css','as'],assert:['condition'],download:['css','file','approval'],
  navigate:['url'],tab:['tab','url'],switch:['tab'],set:['as','value','variable'],
  emit:['fields'],each:[],if:['css','variable','equals'],try:[],else:[],catch:[],end:[]
};
const prompts={css:'CSS selector',variable:'Input or row.Column',as:'Output variable',key:'Shortcut',
  expect:'New confirmation text',approval:'Approval name',condition:'Condition (JSON)',timeout:'Timeout in ms',
  fields:'Columns (JSON)',file:'Download name',tab:'Tab name',url:'Same-origin URL',value:'Public constant',
  equals:'Equals',fallbacks:'Fallback selectors, one per line'};
const notes={if:'Use a selector for existence, or a variable and a comparison value.',each:'Runs once per input row. Reference a column as row.ID.',
  try:'Catches missing controls and read timeouts only.',set:'Choose a public constant or a variable. Never store secrets here.',
  emit:'Map output columns to variables. Emitted data may be stored in a project.'};
const branches={if:['else','end'],each:['end'],try:['catch','end']};
const actions=Object.keys(fields).filter(a=>!['else','catch','end'].includes(a));
for (const a of actions) {
  const option=node('option',a);
  option.value=a;
  get('action').append(option);
}
let draft=[], selected=0, dragged=-1, startUrl, draftRevision;
const builder=get('builder'), hint=get('hint'), help=hint.textContent;
const readers=[];
const fresh=action=>({action,id:'s_'+crypto.randomUUID().replaceAll('-','')});

function editStatus(state,message) {
  builder.dataset.edit=state;
  hint.textContent=message;
}
// A value can change without an input event. Read our own fields before the
// editor replaces them, and leave invalid JSON in place for correction.
function commitFields() {
  for (const read of readers) read();
  const bad=get('fields').querySelector(':invalid');
  if (!bad) return true;
  editStatus('error','Correct the invalid field in step '+(selected+1)+' before continuing.');
  bad.reportValidity();
  return false;
}

function move(from,to) {
  if (from<0 || from>=draft.length || to<0 || to>=draft.length || from===to) return;
  if (!commitFields()) return;
  draft.splice(to,0,draft.splice(from,1)[0]);
  selected=to;
  editor();
}
function showList() {
  let depth=0;
  get('draft').replaceChildren(...draft.map((s,i)=>{
    if (['end','else','catch'].includes(s.action)) depth=Math.max(0,depth-1);
    const row=node('button','');
    row.className='item';
    row.draggable=true;
    row.setAttribute('aria-pressed',i===selected);
    row.append(node('span','⠿  '+(i+1)),node('strong','　'.repeat(Math.min(depth,4))+s.action),
      node('code',s.css || s.variable || s.tab || s.as || ''));
    if (branches[s.action] || ['else','catch'].includes(s.action)) depth++;
    row.onclick=()=>{if (commitFields()) {selected=i;editor();}};
    row.ondragstart=e=>{dragged=i;e.dataTransfer.setData('text/plain',String(i));};
    row.ondragend=()=>{dragged=-1;};
    row.ondragover=e=>{e.preventDefault();row.classList.add('over');};
    row.ondragleave=()=>row.classList.remove('over');
    row.ondrop=e=>{e.preventDefault();move(dragged,i);dragged=-1;};
    return row;
  }));
}

function editor() {
  readers.length=0;
  editStatus('editing',help);
  showList();
  const step=draft[selected], panel=get('fields');
  panel.replaceChildren();
  get('tools').hidden=!step;
  get('editTitle').textContent=step?'STEP '+(selected+1)+'  /  '+step.action.toUpperCase():'EMPTY WORKFLOW';
  get('up').disabled=selected===0;
  get('down').disabled=selected>=draft.length-1;
  if (!step) return panel.append(node('p','Add a step to start.'));
  get('draft').children[selected]?.scrollIntoView({block:'nearest'});
  if (notes[step.action]) panel.append(node('p',notes[step.action]));
  const names=[...fields[step.action]];
  if (names.includes('css') && step.action!=='if') names.push('fallbacks');
  if (names.includes('css') || step.action==='assert') names.push('timeout');
  for (const k of names) {
    const label=node('label',prompts[k]);
    const json=['condition','fields'].includes(k);
    const input=node(json || k==='fallbacks'?'textarea':'input','');
    input.id='prop-'+k;
    input.autocomplete='off';
    input.spellcheck=false;
    input.value=k==='fallbacks' ? (step[k] ?? []).join('\n') : json ? JSON.stringify(step[k] ?? {},null,2) : (step[k] ?? '');
    let previous=input.value;
    const read=()=>{
      const v=input.value;
      if (v===previous) return;
      previous=v;
      input.setCustomValidity('');
      if (!v) delete step[k];
      else if (json) {
        try {step[k]=JSON.parse(v);} catch {input.setCustomValidity('Enter valid JSON');}
      } else step[k]=k==='timeout'?Number(v):k==='fallbacks'?v.split('\n').map(s=>s.trim()).filter(Boolean):v;
      return true;
    };
    readers.push(read);
    input.oninput=input.onchange=()=>{if (read()) {editStatus('editing',help);showList();}};
    label.append(input);
    panel.append(label);
  }
}
get('build').onclick=async()=>{
  get('build').disabled=true;
  draftRevision=revision;
  try {
    const flow=await request('/workflow');
    draft=flow.steps;
    startUrl=flow.url;
    selected=Math.max(0,draft.length-1);
    builder.showModal();
    editor();
  } catch (error) {
    if (error.status===403) return expired();
    get('notice').textContent='Could not open the workflow. Check the Studio connection and try Build again.';
  } finally {
    get('build').disabled=get('status').dataset.state!=='ready';
  }
};
get('add').onclick=()=>{
  if (!commitFields()) return;
  const action=get('action').value;
  const step=fresh(action);
  if (['navigate','tab'].includes(action)) step.url=startUrl;
  if (action==='press') step.key='Enter';
  if (action==='assert') step.condition={ready:true};
  if (action==='emit') step.fields={ID:'row.ID'};
  selected=Math.min(selected+1,draft.length);
  draft.splice(selected,0,step,...(branches[action] ?? []).map(fresh));
  editor();
};
get('up').onclick=()=>move(selected,selected-1);
get('down').onclick=()=>move(selected,selected+1);
get('remove').onclick=()=>{
  draft.splice(selected,1);
  selected=Math.max(0,Math.min(selected,draft.length-1));
  editor();
};
get('discard').onclick=()=>builder.close();
builder.oncancel=event=>{if (builder.dataset.edit==='saving') event.preventDefault();};
get('apply').onclick=async()=>{
  if (builder.dataset.edit==='saving' || !commitFields()) return;
  const missing=draft.findIndex(s=>fields[s.action].includes('css') && s.action!=='if' && !s.css?.trim());
  if (missing>=0) {
    selected=missing;
    editor();
    editStatus('error','Enter a CSS selector for step '+(missing+1)+'.');
    get('prop-css').focus();
    return;
  }
  editStatus('saving','Applying changes…');
  const grid=builder.querySelector('.edit-grid');
  grid.inert=get('discard').disabled=get('apply').disabled=true;
  try {
    if (await send('edit',{value:draft,revision:draftRevision})) {
      editStatus('applied',help);
      builder.close();
    } else editStatus('error',get('notice').textContent);
  } finally {
    grid.inert=false;
    if (get('status').dataset.state!=='offline') get('discard').disabled=get('apply').disabled=false;
    else builder.close();
  }
};

'use strict';
const get = id => document.getElementById(id);
const token = location.hash.slice(1);
history.replaceState(null,'',location.pathname);
let revision = -1, lastStep = -1;
function node(tag, text) {
  const item = document.createElement(tag);
  item.textContent = text;
  return item;
}

async function request(path, body) {
  const response = await fetch(path, {
    headers:{Authorization:'Bearer '+token, 'Content-Type':'application/json'},
    method:body ? 'POST':'GET', body:body && JSON.stringify(body)
  });
  if (!response.ok) throw Error('Studio request failed. Check the session and command.');
  return response.json();
}

async function send(command, options = {}) {
  get('notice').textContent = '';
  try { render(await request('/command',{command,...options})); }
  catch (error) { get('notice').textContent = error.message; }
}
for (const cmd of ['run','step','pause','retry','stop','pick']) get(cmd).onclick = () => send(cmd);

get('accept').onclick=()=>send('review');
get('suggest').onclick=()=>send('suggest',{index:lastStep,value:get('query').value});
get('export').onclick=async()=>{
  const data=await request('/workflow');
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
  link.download='reviewed-workflow.json';
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
};

function variables(items) {
  if (get('variables').dataset.state === JSON.stringify(items)) return;
  get('variables').dataset.state = JSON.stringify(items);
  get('variables').replaceChildren();
  if (!items.length) get('variables').textContent = 'No inputs required';
  for (const {name,ready} of items) {
    const row = document.createElement('div');
    row.className = 'variable';
    const label = node('label',name + (ready ? ' · Set' : ' · Required'));
    const input = document.createElement('input');
    label.htmlFor = input.id = 'var-'+name;
    input.type = 'password';
    input.autocomplete = 'off';
    input.placeholder = ready ? '••••••••' : 'Local value';
    const button = node('button',ready ? 'Update' : 'Set');
    button.onclick = () => { send('set',{name,value:input.value}); input.value = ''; };
    input.onkeydown = e => { if (e.key === 'Enter') button.click(); };
    row.append(label,input,button);
    get('variables').append(row);
  }
}

function render(state) {
  if (state.revision <= revision) return;
  revision = state.revision;
  const {steps,index,status} = state;
  const active = ['paused','ready'].includes(status);
  get('browser').textContent = state.browser + ' · Local';
  get('title').textContent = state.origin;
  get('status').textContent = get('status').dataset.state = status;
  get('progress').textContent = index+' / '+steps.length;
  get('meter').max = steps.length;
  get('meter').value = index;
  get('run').disabled = get('step').disabled = !active || !!state.skipped;
  get('review').hidden = !state.skipped;
  get('omitted').textContent = state.skipped+' interactions omitted. Check the recorded steps before replay.';
  get('repair').hidden = !index || !(status==='paused' || state.canRetry);
  const choices = state.locator ? [{css:state.locator,score:'Picked'},...state.repairs] : state.repairs;
  get('choices').replaceChildren(...choices.map(({css,score})=>{
    const button=node('button',score+' · Use '+css);
    button.onclick=()=>send('repair',{index,value:css});
    return button;
  }));
  get('pause').disabled = status !== 'running';
  get('pick').disabled = !index || !['paused','error'].includes(status);
  get('stop').disabled = status==='stopped';
  get('retry').hidden = !(status === 'error' && state.canRetry);
  get('caption').textContent = 'CURRENT TARGET';
  get('target').textContent = steps[index]?.css || '—';
  if (status==='stopped') {
    get('variables').replaceChildren();
    get('query').value='';
    get('export').disabled=true;
  } else variables(state.variables);
  if (!state.images.length) document.querySelector('img').removeAttribute('src');
  get('steps').replaceChildren(...steps.map((step,i) => {
    const row = document.createElement('div');
    row.className = 'row' + (index===i ? ' current' : '');
    const bp = node('button',String(i+1).padStart(2,'0'));
    bp.setAttribute('aria-label','Breakpoint step '+(i+1));
    bp.setAttribute('aria-pressed',String(state.breaks.includes(i)));
    bp.onclick = () => send('break',{index:i});
    row.append(bp,node('strong',step.action),node('code',step.css),
      node('span',i<index ? '✓ '+step.ms+' ms' : i===index ? '▸' : ''));
    return row;
  }));
  if (index !== lastStep) get('steps').children[index]?.scrollIntoView({block:'nearest'});
  lastStep = index;
  get('events').replaceChildren(...state.events.map(event => {
    const line = document.createElement('div');
    line.append(node('time',new Date(event.time).toLocaleTimeString('en-GB')),event.message);
    return line;
  }));
  get('events').scrollTop = get('events').scrollHeight;
  get('snapshots').hidden = !state.images.length;
  get('images').replaceChildren(...state.images.map(id => {
    const button = node('button',id+1);
    button.onclick = async () => {
      const {data} = await request('/image/'+id);
      const image = document.querySelector('img');
      if (data) { image.src = 'data:image/jpeg;base64,'+data; image.hidden = false; }
    };
    return button;
  }));
}
async function refresh() {
  try {
    render(await request('/state'));
    if (get('status').dataset.state!=='stopped') setTimeout(refresh,350);
  } catch {
    if (get('status').dataset.state==='stopped') return;
    get('status').textContent = 'Offline';
    document.querySelector('img').removeAttribute('src');
    get('variables').replaceChildren();
    get('notice').textContent = 'Session unavailable. Open the full URL printed by the CLI.';
    for (const button of document.querySelectorAll('button')) button.disabled = true;
  }
}
refresh();

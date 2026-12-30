'use strict';
const get = id => document.getElementById(id);
const storageKey = 'autoweb-studio:' + location.host;
const hashToken = location.hash.slice(1);
if (hashToken) {
  try { sessionStorage.setItem(storageKey, hashToken); } catch {}
  history.replaceState(null,'',location.pathname);
}
const token = hashToken || (() => { try { return sessionStorage.getItem(storageKey) || ''; } catch { return ''; } })();
const clearToken = () => { try { sessionStorage.removeItem(storageKey); } catch {} };
let revision = -1, lastStep = -1, disconnectedAt = null, lastPing = 0;
function node(tag, text) {
  const item = document.createElement(tag);
  item.textContent = text;
  return item;
}

async function request(path, body) {
  const response = await fetch(path, {
    signal:path==='/state' ? AbortSignal.timeout(5000) :
      path==='/workflow' || body?.command==='edit' ? AbortSignal.timeout(15000) : undefined,
    headers:{...(path==='/state' && disconnectedAt===null ? {'X-AutoWeb-Revision':String(revision)}:{}),Authorization:'Bearer '+token, 'Content-Type':'application/json'},
    method:body ? 'POST':'GET', body:body && JSON.stringify(body)
  });
  if (!response.ok) {
    let payload = {};
    try { payload = await response.json(); } catch {}
    const {error} = payload;
    const err = Error(error==='Workflow' ? 'Check required fields and the order of branches.' :
      error==='StaleEdit' ? 'The session changed. Cancel and reopen Build to review the latest workflow.' :
      error || 'Session unavailable');
    err.status = response.status;
    throw err;
  }
  return response.json();
}

function heartbeat() {
  if (!token || ['offline','stopped'].includes(get('status').dataset.state) || Date.now()-lastPing<30000) return;
  lastPing = Date.now();
  fetch('/ping',{method:'POST',signal:AbortSignal.timeout(5000),headers:{Authorization:'Bearer '+token}}).catch(()=>{});
}
window.addEventListener('pointerdown', heartbeat, {passive:true});
window.addEventListener('keydown', heartbeat, {passive:true});

async function send(command, options = {}) {
  // Only the local editor can submit a revision-checked draft during a poll
  // failure. It never executes a step, and a missing reply is never retried.
  const editing=command==='edit' && Number.isInteger(options.revision);
  if (disconnectedAt!==null && !editing && !['stop','pause'].includes(command)) {
    get('notice').textContent = 'Wait for Studio to reconnect and check the current step.';
    return false;
  }
  get('notice').textContent = '';
  try { render(await request('/command',{command,...options})); return true; }
  catch (error) {
    if (error.status===403) return expired();
    get('notice').textContent = error.status ? error.message :
      editing ? 'Could not confirm the edit. Check the current steps before applying changes again.' :
      'Command response lost. Check the target and current step before continuing.';
  }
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
  if (state.revision < revision || (state.revision===revision && !state.steps)) return;
  revision = state.revision;
  const {steps,index,status} = state;
  get('build').disabled=status!=='ready';
  get('preview').hidden=!state.preview;
  get('meta').textContent=(state.strict?'Strict':'Standard')+' · '+state.records+' data rows · '+state.stats.ms+' ms';
  get('count').textContent=state.stats.network.length;
  get('network').replaceChildren(...state.stats.network.slice().reverse().map(event=>{
    const row=node('tr','');
    if (event.failed) row.className='failed';
    for (const v of [event.endpoint,event.method,event.status || 'Failed',event.ms+' ms']) row.append(node('td',v));
    return row;
  }));
  get('recovery').hidden=!state.recovery || status==='stopped';
  if (state.review) {
    get('totals').textContent=Object.entries(state.review.counts).map(([k,v])=>k+' '+v).join('   ·   ');
    get('matches').textContent=state.review.records.map(r=>r.token.slice(0,16)+'   '+r.status).join('\n') || 'No records to review';
  }
  const active = ['paused','ready'].includes(status);
  get('browser').textContent = state.browser + ' · Local';
  get('title').textContent = state.origin;
  get('status').textContent = get('status').dataset.state = status;
  get('progress').textContent = index+' / '+steps.length;
  get('meter').max = steps.length;
  get('meter').value = index;
  get('run').disabled = get('step').disabled = !active || !!state.skipped || disconnectedAt!==null;
  get('review').hidden = !state.skipped;
  get('omitted').textContent = state.skipped+' interactions omitted. Check the recorded steps before replay.';
  get('repair').hidden = !steps[index]?.css || !index || !(status==='paused' || state.canRetry);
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
  get('target').textContent = steps[index]?.css || steps[index]?.action || '—';
  if (status==='stopped') {
    clearToken();
    get('report').disabled=true;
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
    row.append(bp,node('strong',step.action),node('code',step.css || step.variable || step.tab || step.as || ''),
      node('span',i===index ? '▸' : step.ms!=null ? '✓ '+step.ms+' ms' : ''));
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
function offline(message) {
  get('builder').close();
  get('status').dataset.state = 'offline';
  get('status').textContent = 'Offline';
  document.querySelector('img').removeAttribute('src');
  get('variables').replaceChildren();
  get('notice').textContent = message;
  for (const button of document.querySelectorAll('button')) button.disabled = true;
}
function expired() {
  clearToken();
  offline('Session ended or invalid link. Use the full URL printed by the CLI, or start Studio again.');
}
async function refresh() {
  const status = get('status');
  if (['stopped','offline'].includes(status.dataset.state)) return;
  if (!token) return offline('Missing session token. Open the full Studio URL (including #...) printed in the terminal.');
  try {
    const state = await request('/state');
    if (['stopped','offline'].includes(status.dataset.state)) return;
    disconnectedAt = null;
    render(state);
    if (status.dataset.state!=='stopped') setTimeout(refresh,document.hidden?2000:350);
  } catch (error) {
    if (['stopped','offline'].includes(status.dataset.state)) return;
    if (error.status===403) return expired();
    // Retry only status reads. A command whose reply was lost may have run.
    disconnectedAt ??= Date.now();
    const elapsed = Date.now()-disconnectedAt;
    if (elapsed>=30000) return offline('Connection lost. If Studio is still running, refresh this tab. Otherwise restart Studio from the terminal.');
    status.textContent = 'Reconnecting…';
    get('run').disabled = get('step').disabled = true;
    setTimeout(refresh,elapsed<5000 ? 750 : 2000);
  }
}
refresh();

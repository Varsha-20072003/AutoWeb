import {originOf} from '../safety/permissions.mjs';
import {check} from '../engine/transport.mjs';
import {validateCondition} from '../engine/waits.mjs';

const name=v=>typeof v==='string' && /^[a-zA-Z_][a-zA-Z_0-9]{0,63}$/.test(v);
const ref=v=>name(v) || typeof v==='string' && /^row\.[^\r\n]{1,128}$/.test(v);
const text=v=>typeof v==='string' && v.trim() && v.length<=2048;
export const targets=['click','fill','select','check','uncheck','text','wait','press','download'];
export const writes=new Set(['click','fill','select','check','uncheck','press','download']);
export const reads=new Set(['text','wait','assert','if']);
const actions=new Set([...targets,'assert','set','emit','if','else','end','each','try','catch','navigate','tab','switch']);
const required=(ok,description)=>check(ok,'Workflow',description);
const object=value=>value && typeof value==='object' && !Array.isArray(value);

function validateStep(step,origin) {
  const {action,css,variable,approval,expect,as,fallbacks}=step;
  required(actions.has(action),'Unknown workflow action');
  if (targets.includes(action)) required(text(css),'Supply a CSS selector');
  if (fallbacks!==undefined) required(targets.includes(action) && Array.isArray(fallbacks) && fallbacks.length<=5 &&
    fallbacks.every(text) && new Set([css,...fallbacks]).size===1+fallbacks.length,'Choose up to five distinct fallback selectors');
  if (approval!=null) required(writes.has(action) && typeof approval==='string' && /^[a-zA-Z0-9_.-]{1,80}$/.test(approval),'Invalid approval');
  if (expect!=null) required(action==='click' && text(expect),'Supply a click confirmation');
  if (step.timeout!=null) required(Number.isInteger(step.timeout) && step.timeout>0 && step.timeout<=3600000,'Invalid step timeout');
  if (variable!=null) required(['fill','select','if','set'].includes(action) && ref(variable),'Invalid variable');
  if (as!=null) required(['set','text'].includes(action) && name(as),'Invalid result name');
  if (['fill','select'].includes(action)) required(ref(variable),'Supply a variable');
  if (action==='assert') validateCondition(step.condition);
  if (action==='if') required(css!=null ? text(css) && variable==null :
    ref(variable) && ['number','boolean','string'].includes(typeof step.equals),'Choose a selector or variable comparison');
  if (action==='set') required(name(as) && (variable ? step.value===undefined :
    ['number','boolean','string'].includes(typeof step.value)),'Supply an output name and one source');
  if (action==='emit') required(object(step.fields) && Object.keys(step.fields).length &&
    Object.entries(step.fields).every(([k,v])=>text(k) && ref(v)),'Map each column to a variable');
  if (action==='press') required(typeof step.key==='string' &&
    /^(Enter|Tab|Escape|ArrowUp|ArrowDown|ArrowLeft|ArrowRight|Home|End|Backspace|Delete|Control\+a|Control\+Enter|Shift\+Tab)$/.test(step.key),'Unsupported shortcut');
  if (action==='download') required(text(step.file) && /^[a-zA-Z0-9_.-]+$/.test(step.file),'Choose a simple download name');
  if (['tab','switch'].includes(action)) required(name(step.tab),'Name the tab');
  if (['navigate','tab'].includes(action)) required(text(step.url) && originOf(step.url)===origin,'Navigation must stay on the workflow origin');
}

export function compile(flow) {
  required(object(flow) && flow.version===2 && text(flow.url) && Array.isArray(flow.steps),'Expected a version 2 workflow');
  const origin=originOf(flow.url);
  required(flow.strict===undefined || typeof flow.strict==='boolean','Invalid strict mode');
  required(flow.skipped==null || Number.isSafeInteger(flow.skipped) && flow.skipped>=0,'Invalid skipped count');
  const blocks=flow.blocks ?? {};
  required(object(blocks) && Object.keys(blocks).every(k=>name(k) && Array.isArray(blocks[k])),'Invalid reusable blocks');
  const steps=[], stack=[], jumps=new Map(), ids=new Set();
  let visited=0;
  function append(list,path=[]) {
    const base=stack.length;
    for (const source of list) {
      required(++visited<=1000 && path.length<=10 && stack.length<=32 && object(source),'Workflow too large or malformed');
      if (source.action==='call') {
        required(name(source.block) && Object.hasOwn(blocks,source.block) && !path.includes(source.block),'Missing or recursive block');
        append(blocks[source.block],[...path,source.block]);
        continue;
      }
      validateStep(source,origin);
      const i=steps.length+1;
      const id=path.length || source.id==null ? 'step_'+i : source.id;
      required(name(id) && !ids.has(id),'Step IDs must be unique identifiers');
      ids.add(id);
      const step={...source,id};
      const {action}=step;
      const top=stack.at(-1);
      if (['if','each','try'].includes(action)) {
        stack.push({action,index:i});
      } else if (['else','catch'].includes(action)) {
        required(stack.length>base && !top.mid && top.action===(action==='catch'?'try':'if'),'Misplaced branch');
        top.mid=i;
      } else if (action==='end') {
        required(stack.length>base && (top.action!=='try' || top.mid),'Unexpected end or missing catch');
        stack.pop();
        jumps.set(top.index,{...top,end:i});
        if (top.mid) jumps.set(top.mid,{end:i});
        jumps.set(i,{start:top.index,loop:top.action==='each'});
      }
      steps.push(step);
    }
    required(stack.length===base,'Unclosed workflow block');
  }
  append(flow.steps);
  const assigned=new Set(steps.map(s=>s.as).filter(Boolean));
  const inputs=new Set();
  for (const s of steps) {
    for (const k of [s.variable,...Object.values(s.action==='emit'?s.fields:{})])
      if (k && !k.startsWith('row.') && !assigned.has(k)) inputs.add(k);
  }
  return {steps,jumps,inputs:[...inputs]};
}

export function migrate(flow) {
  required(flow?.version===1 || flow?.version===2,'Unknown workflow version');
  const plan=structuredClone({...flow,version:2});
  const {steps}=compile(plan);
  delete plan.blocks;
  return {...plan,steps};
}

export function generatePlan(flow,language,browser) {
  const {inputs,steps}=compile(flow);
  const dataSource=steps.some(s=>s.action==='each');
  const downloads=steps.some(s=>s.action==='download');
  const python=language==='python', origin=JSON.stringify(originOf(flow.url)), q=JSON.stringify;
  const data=q(q(flow));
  const grants=python?'os.environ.get("AW_APPROVALS", "").split(",")':'(process.env.AW_APPROVALS || "").split(",")';
  const args=inputs.map(k=>q(k)+': '+(python?'os.environ':'process.env')+'['+q('AW_'+k)+']').join(', ');
  return python ? [
    'from autoweb import Browser, read_data','import json, os',
    'flow = json.loads('+data+')',
    ...(dataSource?['rows = read_data(os.environ["AW_DATA"])']:[]),
    'with Browser('+q(browser)+(downloads?', download_dir=os.environ["AW_DOWNLOAD_DIR"]':'')+', origins=['+origin+'], strict='+ (flow.strict?'True':'False')+', approvals={'+origin+': '+grants+'}) as browser:',
    '    result = browser.run_workflow(flow, inputs={'+args+'}'+(dataSource?', rows=rows':'')+')',''
  ].join('\n') : [
    "import { Browser, readData } from './autoweb/index.mjs';",
    'const flow = JSON.parse('+data+');',
    ...(dataSource?['if (!process.env.AW_DATA) throw Error("Set AW_DATA");','const rows=await readData(process.env.AW_DATA);']:[]),
    ...(downloads?['if (!process.env.AW_DOWNLOAD_DIR) throw Error("Set AW_DOWNLOAD_DIR");']:[]),
    'const browser = await Browser.launch({browser:'+q(browser)+(downloads?', downloadDir:process.env.AW_DOWNLOAD_DIR':'')+', origins:['+origin+'], strict:'+!!flow.strict+', approvals:{['+origin+']:'+grants+'}});',
    'try {','  const result = await browser.runWorkflow(flow,{inputs:{'+args+'}'+(dataSource?',rows':'')+'});','} finally { await browser.close(); }',''
  ].join('\n');
}

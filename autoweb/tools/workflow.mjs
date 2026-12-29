import {compile,generatePlan} from './plan.mjs';
import { check } from '../engine/transport.mjs';
import { originOf } from '../safety/permissions.mjs';

const methods = new Set(['fill','click','check','uncheck','select','wait','text']);

export function validate(flow) {
  if (flow?.version===2) { compile(flow); return flow; }
  check(flow?.version === 1 && typeof flow.url === 'string' && Array.isArray(flow.steps) &&
    flow.steps.length <= 1000, 'Workflow','Expected a version 1 workflow with at most 1000 steps');
  originOf(flow.url);
  check(flow.strict===undefined || typeof flow.strict==='boolean','Workflow','Invalid strict flag');
  check(flow.skipped == null || Number.isSafeInteger(flow.skipped) && flow.skipped >= 0,
    'Workflow','Invalid omitted step count');
  for (const step of flow.steps) {
    check(methods.has(step?.action) && typeof step.css === 'string' && step.css.trim(),
      'Workflow','Unsupported action or missing CSS selector');
    if (step.approval != null) check(!['text','wait'].includes(step.action) &&
      typeof step.approval === 'string' && /^[a-zA-Z0-9_.-]{1,80}$/.test(step.approval),
      'Workflow','Invalid action approval');
    if (step.expect != null) check(step.action === 'click' && typeof step.expect==='string' && step.expect.trim(),
      'Workflow','Expected a visible text confirmation for a click');
    if (['fill','select'].includes(step.action)) {
      check(typeof step.variable === 'string' && /^[a-zA-Z_][a-zA-Z0-9_]{0,63}$/.test(step.variable),
        'Workflow','Supply a variable name for every fill or select');
    } else check(step.variable === undefined, 'Workflow','Only fill and select accept variables');
  }
  return flow;
}

export function generate(flow, language='python', browser='edge') {
  validate(flow);
  check(['python','javascript'].includes(language) && ['edge','chrome','chromium'].includes(browser),
    'Options','Choose python or javascript, and an installed browser');
  if (flow.version===2) return generatePlan(flow,language,browser);
  const python = language === 'python';
  const q = JSON.stringify;
  const url = q(flow.url), origin = q(originOf(flow.url));
  const needsApproval = flow.steps.some(s=>s.approval);
  const lines = python ? [
    'from autoweb import Browser', 'import os', '',
    'with Browser(' + q(browser) + ', origins=[' + origin + ']' +
      (flow.strict ? ', strict=True' : '') + (needsApproval ? ', approvals={' + origin + ': os.environ.get("AW_APPROVALS", "").split(",")}' : '') + ') as browser:',
    '    page = browser.new_page()', '    page.goto(' + url + ')'
  ] : [
    "import { Browser } from './autoweb/index.mjs';", '',
    'const browser = await Browser.launch({browser:' + q(browser) + ', origins:[' + origin + ']' +
      (flow.strict ? ', strict:true' : '') + (needsApproval ? ', approvals:{['+origin+']:(process.env.AW_APPROVALS || "").split(",")}' : '') + '});',
    'try {','  const page = await browser.newPage();','  await page.goto(' + url + ');'
  ];
  if (flow.skipped) {
    lines.unshift(python ? 'raise RuntimeError("Recording has omitted steps. Review the script before removing this guard.")' :
      'throw Error("Recording has omitted steps. Review the script before removing this guard.");');
  }
  for (const variable of new Set(flow.steps.map(s=>s.variable).filter(Boolean))) {
    const key = q('AW_' + variable);
    lines.push(python ? '    if ' + key + ' not in os.environ: raise ValueError("Missing workflow variable " + ' + key + ')' :
      '  if (process.env[' + key + '] === undefined) throw Error("Missing workflow variable " + ' + key + ');');
  }
  for (const {action,css,variable,approval,expect} of flow.steps) {
    const arg = variable ? (python ? 'os.environ' : 'process.env') + '[' + q('AW_' + variable) + ']' : '';
    const params=Object.entries({approval,expect}).filter(([,v])=>v!=null);
    const extra=python ? params.map(([k,v])=>k+'='+q(v)) : params.length ? [q(Object.fromEntries(params))] : [];
    const call = 'page.locator(' + q(css) + ').' + action + '(' + [arg,...extra].filter(Boolean).join(', ') + ')';
    lines.push(python ? '    ' + call : '  await ' + call + ';');
  }
  if (!python) lines.push('} finally {','  await browser.close();','}');
  return lines.join('\n') + '\n';
}

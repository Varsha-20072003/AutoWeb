import { check } from '../engine/transport.mjs';
import { originOf } from '../safety/permissions.mjs';

const methods = new Set(['fill','click','check','uncheck','select','wait','text']);

export function validate(flow) {
  check(flow?.version === 1 && typeof flow.url === 'string' && Array.isArray(flow.steps) &&
    flow.steps.length <= 1000, 'Workflow','Expected a version 1 workflow with at most 1000 steps');
  originOf(flow.url);
  for (const step of flow.steps) {
    check(methods.has(step?.action) && typeof step.css === 'string' && step.css.trim(),
      'Workflow','Unsupported action or missing CSS selector');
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
  const python = language === 'python';
  const q = JSON.stringify;
  const url = q(flow.url), origin = q(originOf(flow.url));
  const lines = python ? [
    'from autoweb import Browser', 'import os', '',
    'with Browser(' + q(browser) + ', origins=[' + origin + ']) as browser:',
    '    page = browser.new_page()', '    page.goto(' + url + ')'
  ] : [
    "import { Browser } from './autoweb/index.mjs';", '',
    'const browser = await Browser.launch({browser:' + q(browser) + ', origins:[' + origin + ']});',
    'try {','  const page = await browser.newPage();','  await page.goto(' + url + ');'
  ];
  for (const variable of new Set(flow.steps.map(s=>s.variable).filter(Boolean))) {
    const key = q('AW_' + variable);
    lines.push(python ? '    if ' + key + ' not in os.environ: raise ValueError("Missing workflow variable " + ' + key + ')' :
      '  if (process.env[' + key + '] === undefined) throw Error("Missing workflow variable " + ' + key + ');');
  }
  for (const {action,css,variable} of flow.steps) {
    const arg = variable ? (python ? 'os.environ' : 'process.env') + '[' + q('AW_' + variable) + ']' : '';
    const call = 'page.locator(' + q(css) + ').' + action + '(' + arg + ')';
    lines.push(python ? '    ' + call : '  await ' + call + ';');
  }
  if (!python) lines.push('} finally {','  await browser.close();','}');
  return lines.join('\n') + '\n';
}

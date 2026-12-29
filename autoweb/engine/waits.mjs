import { check } from './transport.mjs';
import { operation } from './operation.mjs';

export function validateCondition(input) {
  const rule = typeof input === 'string' ? {text:input} : input;
  const names = ['text','url','visible','hidden','enabled','ready','stable','idle','table','value','checked'];
  check(rule && typeof rule==='object' && !Array.isArray(rule) &&
    Object.keys(rule).length && Object.keys(rule).every(k=>names.includes(k)), 'Options','Invalid wait condition');
  for (const [name,value] of Object.entries(rule)) {
    let valid;
    if (name==='ready') valid=value===true;
    else if (['stable','idle'].includes(name)) valid=Number.isInteger(value) && value>0;
    else if (['table','value','checked'].includes(name)) {
      valid=typeof value?.css==='string' && value.css.trim() &&
        (name==='table' ? Number.isInteger(value.rows) && value.rows>=0 : typeof value.is===(name==='checked'?'boolean':'string'));
    } else valid=typeof value==='string' && value.trim();
    check(valid,'Options','Invalid '+name+' condition');
  }
  return rule;
}

function satisfied(rule,origin) {
  if (location.origin!==origin) return false;
  const shown = node => node.checkVisibility({visibilityProperty:true,opacityProperty:true}) &&
    Boolean(node.getClientRects().length);
  const matches = css => [...document.querySelectorAll(css)].filter(shown);
  if (rule.stable) {
    if (!globalThis.__awChanges) {
      const changes = globalThis.__awChanges = {last:performance.now()};
      new MutationObserver(()=>changes.last=performance.now()).observe(document,
        {subtree:true,attributes:true,childList:true,characterData:true});
    }
    if (performance.now()-globalThis.__awChanges.last<rule.stable) return false;
  }
  if (rule.ready && document.readyState!=='complete') return false;
  if (rule.url && !location.href.includes(rule.url)) return false;
  if (rule.text && !document.body?.innerText.includes(rule.text)) return false;
  if (rule.hidden && matches(rule.hidden).length) return false;
  if (rule.visible && matches(rule.visible).length!==1) return false;
  if (rule.enabled) {
    const nodes = matches(rule.enabled);
    if (nodes.length!==1 || nodes[0].matches(':disabled') || nodes[0].closest('[aria-disabled=true i],[inert]')) return false;
  }
  for (const prop of ['checked','value']) {
    if (!rule[prop]) continue;
    const nodes=matches(rule[prop].css);
    if (nodes.length!==1 || nodes[0][prop]!==rule[prop].is) return false;
  }
  if (rule.table) {
    const nodes=matches(rule.table.css);
    if (nodes.length!==1 || nodes[0].closest('[aria-busy=true i]')) return false;
    const rows=nodes[0].querySelectorAll('tr,[role=row]');
    if ([...rows].filter(r=>shown(r) && r.querySelector('td,[role=cell],[role=gridcell]')).length<rule.table.rows) return false;
  }
  return true;
}

export function waitUntil(page,input,{timeout,signal}={}) {
  const rule=validateCondition(input);
  const limit=timeout ?? page.browser.timeout;
  return operation({timeout:limit,signal},async()=>{
    const start=performance.now();
    await page.until(async()=>{
      if (rule.idle && (performance.now()-start<rule.idle || !page.networkIdle(rule.idle))) return false;
      try {
        const ok = await page.evaluate(satisfied,[rule,await page.origin()]);
        return ok && (!rule.idle || page.networkIdle(rule.idle));
      } catch (e) {
        if (e.code==='Protocol' && /context|navigat|frame/i.test(e.message)) return false;
        throw e;
      }
    },limit);
  });
}

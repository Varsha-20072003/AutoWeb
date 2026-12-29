import { randomUUID } from 'node:crypto';
import { check } from '../engine/transport.mjs';

// Runs only in this tab's isolated world on the selected origin. Never read input values.
function observe(origin, binding, extended) {
  if (window !== top || location.origin !== origin || window.__awRecording) return;
  const controller = new AbortController();
  const badge = document.createElement('div');
  const shadow = badge.attachShadow({mode:'closed'});
  badge.style.cssText = 'all:initial;position:fixed;right:14px;top:14px;z-index:2147483647;pointer-events:none';
  const label = document.createElement('span');
  label.style.cssText = 'font:bold 13px system-ui;background:#311424;color:#fff;border:2px solid #ff6986;border-radius:9px;padding:6px 10px';
  label.textContent = '● AutoWeb recording';
  shadow.append(label);
  function show() { document.documentElement?.append(badge); }
  if (document.documentElement) show();
  else document.addEventListener('DOMContentLoaded',show,{once:true,signal:controller.signal});
  window.__awRecording = () => { controller.abort(); badge.remove(); delete window.__awRecording; };

  function selector(el) {
    for (const attr of ['data-testid','id','name']) {
      const token = el.getAttribute(attr);
      if (!token || !/^[a-zA-Z_][a-zA-Z_.:-]{0,60}$/.test(token)) continue;
      const css = el.localName + '[' + attr + '="' + token + '"]';
      if (document.querySelectorAll(css).length === 1) return css;
    }
    let path = '';
    for (let n=el; n?.parentElement; n=n.parentElement) {
      const index = [...n.parentElement.children].indexOf(n) + 1;
      path = n.localName + ':nth-child(' + index + ')' + (path && ' > ' + path);
      if (document.querySelectorAll(path).length === 1) return path;
    }
    return null;
  }
  const edited=new WeakSet();
  function capture(event) {
    if (!event.isTrusted || !badge.isConnected || !event.target.closest) return;
    const el = event.target.closest('input,textarea,select,button,a[href],[role=button]');
    if (!el) return;
    if (extended && event.type==='input') {
      if (el.matches('select,input[type=checkbox],input[type=radio],input[type=file]') || edited.has(el)) return;
      edited.add(el);
    }
    if (extended && event.type==='change' && edited.delete(el)) return;
    const skip = () => window[binding](JSON.stringify({skipped:true}));
    const hints = [el.name,el.id,el.autocomplete,el.placeholder,el.getAttribute('aria-label')].join(' ');
    let action,key;
    if (event.type==='keydown') {
      if (event.repeat || event.altKey || event.metaKey) return;
      key=(event.ctrlKey?'Control+':'')+(event.shiftKey?'Shift+':'')+event.key;
      if (!['Enter','Escape','Tab','Control+a','Control+Enter','Shift+Tab'].includes(key)) return;
      if (el.matches('input[type=password],input[type=file],input[type=email]')) return skip();
      action='press';
    } else if (event.type === 'click') {
      if (!el.matches('button,a[href],[role=button],input[type=submit],input[type=button]')) return;
      action = extended && el.matches('a[download]') ? 'download' : 'click';
    } else if (el.matches('input[type=password],input[type=file],input[type=email]')) return skip();
    else if (el.matches('select')) action = 'select';
    else if (el.matches('input[type=checkbox],input[type=radio]')) action = el.checked ? 'check' : 'uncheck';
    else if (el.matches('textarea') || ['text','number','search','url'].includes(el.type)) action = 'fill';
    if (!action) return skip();
    const tokens = hints.replace(/([a-z])([A-Z])/g,'$1 $2').replace(/[^a-z0-9]+/gi,' ');
    if (el.closest('[data-autoweb-private]') || el.form?.querySelector('input[type=password]') ||
        /pass(word|code)?|secret|token|otp|one.time|credit|cc-|card|cvc|cvv|auth|login|email|user.?name/i.test(hints) ||
        /\bpin(?:code|number|\d*)\b/i.test(tokens)) return skip();
    const css = selector(el);
    if (css) window[binding](JSON.stringify({action, css, key}));
    else skip();
  }
  for (const event of extended ? ['click','input','change','keydown'] : ['click','change']) document.addEventListener(event,capture,{capture:true,signal:controller.signal});
}

export class Recorder {
  static async start(page,{extended=false}={}) {
    check(!page.recorder, 'Recording', 'This page already has a recorder');
    const origin = await page.origin();
    const url = new URL(await page.url());
    url.search = url.hash = '';
    const recorder = new Recorder(page, origin, url.href);
    if (extended) recorder.flow.version=2;
    recorder.tabNames=new Map([[page,'main']]);
    page.recorder = recorder;
    try {
      await page.send('Runtime.enable');
      await page.send('Runtime.addBinding', {name:recorder.binding,executionContextName:'AutoWeb'});
      await recorder.resume();
      return recorder;
    } catch (error) {
      await recorder.stop().catch(()=>{});
      throw error;
    }
  }

  constructor(page, origin, url) {
    this.page = page;
    this.origin = origin;
    this.binding = 'aw_' + randomUUID().replaceAll('-','');
    this.flow = {version:1,url,steps:[]};
    if (page.browser.policy.strict) this.flow.strict=true;
    this.paused = true;
  }

  receive({name,payload}) {
    if (name !== this.binding || this.paused) return;
    if (this.flow.steps.length >= 1000 || JSON.parse(payload).skipped) {
      this.flow.skipped = (this.flow.skipped ?? 0) + 1;
      return;
    }
    const {action,css,key} = JSON.parse(payload);
    const step = {action,css};
    if (action==='press') step.key=key;
    if (action==='download') step.file='download-'+(this.flow.steps.length+1)+'.bin';
    if (['fill','select'].includes(action)) step.variable = 'field_' + (this.flow.steps.length+1);
    this.append(step);
  }

  append(step) {
    if (this.flow.steps.length<1000) this.flow.steps.push(step);
    else this.flow.skipped=(this.flow.skipped ?? 0)+1;
  }

  navigation(href) {
    if (this.paused || this.flow.version!==2) return;
    const url=new URL(href);
    if (url.origin!==this.origin || url.username || url.password) {
      this.flow.skipped=(this.flow.skipped ?? 0)+1;
      return;
    }
    url.search=url.hash='';
    const prior=this.flow.steps.at(-1);
    const triggered=prior?.action==='click' || prior?.action==='press' && prior.key.endsWith('Enter');
    this.append(triggered ?
      {action:'assert',condition:{url:url.href,ready:true}} : {action:'navigate',url:url.href});
  }

  async switchTo(page) {
    check(this.flow.version===2 && page && page.browser===this.page.browser && !page.recorder &&
      await page.origin()===this.origin,'Recording','Select another same-origin tab in extended recording');
    const url=new URL(await page.url());
    check(url.origin===this.origin && !url.username && !url.password,'Origin','Tab changed origin');
    url.search=url.hash='';
    await this.stop();
    const existing=this.tabNames.get(page);
    const tab=existing ?? 'tab_'+(this.tabNames.size+1);
    this.page=page;
    this.tabNames.set(page,tab);
    page.recorder=this;
    try {
      await page.send('Runtime.enable');
      await page.send('Runtime.addBinding',{name:this.binding,executionContextName:'AutoWeb'});
      await this.resume();
      this.append(existing ? {action:'switch',tab} : {action:'tab',tab,url:url.href});
    } catch (e) { await this.stop().catch(()=>{}); throw e; }
  }

  async pause() {
    if (this.paused) return;
    await this.page.send('Page.removeScriptToEvaluateOnNewDocument',{identifier:this.script});
    await this.page.evaluate(()=>window.__awRecording?.());
    this.paused = true;
  }

  async resume() {
    check(this.page.recorder === this && await this.page.origin() === this.origin,'Recording','Resume on the original page');
    if (!this.paused) return;
    await this.page.activate();
    const args = [this.origin,this.binding,this.flow.version===2];
    const source = '(' + observe.toString() + ')(...' + JSON.stringify(args) + ')';
    const {identifier} = await this.page.send('Page.addScriptToEvaluateOnNewDocument',{source,worldName:'AutoWeb'});
    this.script = identifier;
    this.paused = false;
    await this.page.evaluate(observe,args);
  }

  async stop() {
    if (this.page.recorder === this) {
      try { await this.pause(); }
      finally {
        this.page.recorder = undefined;
        await this.page.send('Runtime.removeBinding',{name:this.binding}).catch(()=>{});
      }
    }
    return this.flow;
  }
}

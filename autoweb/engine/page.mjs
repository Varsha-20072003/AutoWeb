import { writeFile, copyFile, unlink, constants } from 'node:fs/promises';
import { guard, operation, pause, dispatched, cleanup, dispatchState } from './operation.mjs';
import { check, AutoWebError } from './transport.mjs';
import { waitUntil } from './waits.mjs';
import { inspect } from './dom.mjs';
import { Scope } from './locator.mjs';

export class Page extends Scope {
  #world;
  #trace;
  #stop = new AbortController();
  #waiters = new Set();
  #loaded = new Set();
  #requests = new Map();
  #activity = performance.now();
  #downloads = new Map();
  #downloading = false;
  #dialog = { accept: false };

  constructor(browser, info, sessionId) {
    super();
    this.page = this;
    this.browser = browser;
    this.id = info.targetId;
    this.initialUrl = info.url;
    this.sessionId = sessionId;
    this.signal = this.#stop.signal;
  }

  async init() {
    const setupTimeout = Math.max(this.browser.timeout, 15000);
    const [frame]=await Promise.all([
      this.frameInfo(setupTimeout),
      this.send('Page.enable', undefined, setupTimeout)
        .then(()=>this.send('Page.setLifecycleEventsEnabled',{enabled:true}, setupTimeout)),
      this.send('Network.enable', undefined, setupTimeout),
      this.browser.policy.origins && this.send('Fetch.enable',{patterns:[{resourceType:'Document',requestStage:'Request'}]}, setupTimeout)
    ]);
    this.frameId=frame.id;
  }

  dispose() {
    this.#stop.abort();
    for (const fn of this.#waiters) fn({ kind: 'closed' });
  }

  async close() {
    if (!this.signal.aborted) {
      this.dispose();
      await this.browser.closeTab(this.id);
    }
  }

  async send(method, args, timeout = this.browser.timeout) {
    guard();
    check(!this.signal.aborted, 'Cancelled', 'Page closed or cancelled');
    if (['Page.navigate','Page.navigateToHistoryEntry','Page.reload','DOM.setFileInputFiles','Input.insertText'].includes(method) ||
        args?.type === 'mousePressed' || args?.type === 'keyDown') dispatched();
    return this.browser.transport.send(method, args, this.sessionId, timeout);
  }

  async frameInfo(timeout = this.browser.timeout) {
    return (await this.send('Page.getFrameTree', undefined, timeout)).frameTree.frame;
  }
  async url() {
    const frame=await this.frameInfo();
    return frame.url+(frame.urlFragment ?? '');
  }
  async origin() { return this.browser.policy.verify(await this.url()); }
  async title() { await this.origin(); return this.evaluate(() => document.title); }
  activate() { return this.browser.withPointer(()=>this.send('Page.bringToFront')); }
  async waitUntil(rule, options) { return waitUntil(this,rule,options); }
  networkIdle(ms) { return !this.#requests.size && performance.now()-this.#activity>=ms; }
  waitFor(selector, options) { return this.locator(selector).wait(options); }

  async evaluate(fn, args = [], handle = false, timeout = this.browser.timeout) {
    // Cache only the isolated context and inspector code, never an element or match.
    const world = this.#world ??= this.send('Page.createIsolatedWorld', {
      frameId: this.frameId, worldName: 'AutoWeb'
    });
    let response;
    try {
      const context=await world;
      check(this.#world===world,'Protocol','Execution context changed during navigation');
      const source = fn!==inspect ? '('+fn.toString()+')' : context.installed ?
        'globalThis.__awInspect' : '(globalThis.__awInspect = '+inspect.toString()+')';
      response=await this.send('Runtime.evaluate', {
        expression: source+'(...'+JSON.stringify(args)+')',
        returnByValue: !handle, awaitPromise: true, contextId: context.executionContextId, timeout
      }, timeout + 500);
      if (fn===inspect && !response.exceptionDetails) context.installed=true;
    } catch (e) {
      if (this.#world===world) this.#world=undefined;
      throw e;
    }
    const {result,exceptionDetails}=response;
    check(!exceptionDetails, 'Page', 'Page operation failed. Check the selector and current document');
    return handle ? result : result.value;
  }

  async until(predicate, timeout = this.browser.timeout) {
    const end = Date.now() + timeout;
    do {
      if (await predicate()) return;
      await pause(40, this.signal);
    } while (Date.now() < end);
    throw new AutoWebError('Timeout', 'Page condition timed out');
  }

  async goto(url) {
    this.browser.policy.verify(url);
    const { errorText, loaderId, isDownload } = await this.send('Page.navigate', { url });
    check(!errorText && !isDownload, 'Navigation', errorText || 'Unexpected download');
    if (loaderId) await this.until(() => this.#loaded.has(loaderId));
    await this.origin();
  }

  async #history(offset) {
    const before = await this.frameInfo();
    if (offset) {
      const { entries, currentIndex } = await this.send('Page.getNavigationHistory');
      const entry = entries[currentIndex + offset];
      check(entry, 'Navigation', 'No history entry');
      this.browser.policy.verify(entry.url);
      await this.send('Page.navigateToHistoryEntry', { entryId: entry.id });
    } else {
      await this.origin();
      await this.send('Page.reload');
    }
    await this.until(async () => {
      const frame = await this.frameInfo();
      return frame.loaderId !== before.loaderId ? this.#loaded.has(frame.loaderId) :
        frame.url !== before.url || frame.urlFragment !== before.urlFragment;
    });
    await this.origin();
  }

  back() { return this.#history(-1); }
  forward() { return this.#history(1); }
  reload() { return this.#history(0); }
  async waitForUrl(part, options = {}) {
    await this.until(async () => (await this.url()).includes(part), options.timeout ?? this.browser.timeout);
    await this.origin();
  }

  async key(key) {
    const shortcut={'Control+a':['Control',2,17,'a'],'Control+Enter':['Control',2,17,'Enter'],'Shift+Tab':['Shift',8,16,'Tab']};
    if (Object.hasOwn(shortcut,key)) {
      const [modifier,modifiers,vk,main]=shortcut[key];
      const outer={key:modifier,windowsVirtualKeyCode:vk};
      const inner={key:main,windowsVirtualKeyCode:main==='Tab'?9:main==='Enter'?13:65,modifiers};
      await this.send('Input.dispatchKeyEvent',{type:'keyDown',...outer,modifiers});
      try {
        await this.send('Input.dispatchKeyEvent',{type:'keyDown',...inner});
        await cleanup(()=>this.send('Input.dispatchKeyEvent',{type:'keyUp',...inner}));
      } finally { await cleanup(()=>this.send('Input.dispatchKeyEvent',{type:'keyUp',...outer})); }
      return;
    }
    const keys = { Backspace: 8, Tab: 9, Enter: 13, Escape: 27, ' ': 32, ArrowLeft: 37,
      ArrowUp: 38, ArrowRight: 39, ArrowDown: 40, Delete: 46, Home: 36, End: 35 };
    check(Object.hasOwn(keys, key) || key.length === 1, 'Key', 'Unsupported key');
    const params = { key, windowsVirtualKeyCode: keys[key] ?? key.toUpperCase().charCodeAt(0) };
    const text = key === 'Enter' ? '\r' : key.length === 1 ? key : '';
    await this.send('Input.dispatchKeyEvent', { type: 'keyDown', ...params, text });
    await cleanup(()=>this.send('Input.dispatchKeyEvent', { type: 'keyUp', ...params }));
  }

  async dialog(accept = false, promptText = '', {approval}={}) {
    if (accept && this.browser.policy.strict) this.browser.policy.permit(await this.origin(),'dialog',approval);
    this.#dialog = { accept: accept && !this.browser.policy.dryRun, promptText };
  }

  inspectNetwork(limit=200) {
    check(Number.isInteger(limit) && limit>=0 && limit<=1000,'Options','Choose a network history limit of 0–1000');
    this.#trace=limit ? {limit,items:[],ids:new Map()} : undefined;
  }

  networkHistory() { return this.#trace?.items.slice() ?? []; }

  event(method, p) {
    if (method === 'Runtime.bindingCalled') this.recorder?.receive(p);
    const emit = data => { for (const fn of this.#waiters) fn(data,p.requestId); };
    if (method === 'Fetch.requestPaused') {
      const requestId = p.requestId;
      try {
        this.browser.policy.verify(p.request.url);
        this.send('Fetch.continueRequest', { requestId }).catch(() => {});
      } catch {
        this.send('Fetch.failRequest', { requestId, errorReason: 'BlockedByClient' }).catch(() => {});
      }
    }
    if (method === 'Inspector.targetCrashed') this.dispose();
    if (method === 'Page.frameNavigated' && !p.frame.parentId) {
      this.frameId = p.frame.id;
      this.#world = undefined;
      this.recorder?.navigation?.(p.frame.url);
    }
    if (method==='Runtime.executionContextsCleared') this.#world=undefined;
    if (method==='Page.navigatedWithinDocument' && p.frameId===this.frameId) this.recorder?.navigation?.(p.url);
    if (method === 'Page.lifecycleEvent' && p.name === 'load') {
      this.#loaded.add(p.loaderId);
      if (this.#loaded.size > 200) this.#loaded.delete(this.#loaded.values().next().value);
    }
    if (method === 'Page.javascriptDialogOpening') {
      let choice = this.#dialog;
      this.#dialog = { accept: false };
      try { this.browser.policy.verify(p.url); } catch { choice = { accept: false }; }
      this.send('Page.handleJavaScriptDialog', choice).catch(() => {});
    }
    if (['Network.requestWillBeSent','Network.loadingFinished','Network.loadingFailed'].includes(method))
      this.#activity=performance.now();
    if (method === 'Network.requestWillBeSent') {
      const request = { method: p.request.method, start: p.timestamp, url: p.request.url };
      this.#requests.set(p.requestId, request);
      emit({ kind: 'request', url: p.request.url, method: request.method });
    }
    if (method === 'Network.responseReceived' || method === 'Network.loadingFailed') {
      const req = this.#requests.get(p.requestId);
      if (req && this.#trace) {
        const {items,ids,limit}=this.#trace;
        let endpoint='external';
        try {
          const url=new URL(req.url);
          if (this.browser.policy.verify(url.href)) {
            const key=url.origin+url.pathname;
            if (!ids.has(key) && ids.size<limit) ids.set(key,'route-'+(ids.size+1));
            endpoint=ids.get(key) ?? 'other';
          }
        } catch {}
        const status=p.response?.status ?? 0;
        items.push({endpoint,method:/^(GET|HEAD|POST|PUT|PATCH|OPTIONS|DELETE)$/.test(req.method)?req.method:'OTHER',
          status,ms:Math.max(0,Math.round((p.timestamp-req.start)*1000)),failed:!status || status>=400});
        if (items.length>limit) items.shift();
      }
      if (req) emit({ kind: 'response', method: req.method, url: p.response?.url ?? req.url,
        status: p.response?.status ?? 0, ms: Math.round((p.timestamp - req.start) * 1000) });
    }
    // An open EventSource is a notification subscription, not pending page work.
    if (method==='Network.responseReceived' && p.type==='EventSource') {
      this.#requests.delete(p.requestId);
      this.#activity=performance.now();
    }
    if (['Network.loadingFinished', 'Network.loadingFailed'].includes(method)) this.#requests.delete(p.requestId);
    if (method === 'Browser.downloadWillBegin' && p.frameId === this.frameId) {
      this.#downloads.set(p.guid, { name: p.suggestedFilename, url: p.url });
      emit({kind:'downloadStart',guid:p.guid});
    }
    if (method === 'Browser.downloadProgress' && p.state !== 'inProgress' && this.#downloads.has(p.guid)) {
      emit({ kind: 'download', guid: p.guid, ...this.#downloads.get(p.guid), state: p.state });
      this.#downloads.delete(p.guid);
    }
  }

  #watch(kind, match, options, trigger) {
    check(!trigger || trigger.page === this,'Locator','Trigger must belong to the watched page');
    return operation({timeout:options.timeout ?? this.browser.timeout,signal:options.signal},async signal=>{
      const state=dispatchState();
      const early=new Set(kind==='download' ? this.#downloads.keys() : this.#requests.keys());
      let listener, abort;
      const wait = new Promise((resolve,reject)=>{
        listener = (event,id) => {
          if (trigger && !state.sent && (event.kind==='request' || event.kind==='downloadStart')) early.add(event.guid ?? id);
          if (trigger && event.kind!=='closed' && (!state.sent || early.has(event.guid ?? id))) return;
          if (event.kind === 'closed') reject(new AutoWebError('Cancelled','Page closed'));
          else if (event.kind === kind && match(event)) resolve(event);
        };
        abort = () => reject(signal.reason instanceof AutoWebError ? signal.reason :
          new AutoWebError('Cancelled','Watch cancelled'));
        this.#waiters.add(listener);
        signal.addEventListener('abort',abort,{once:true});
      });
      try {
        const [result] = await Promise.all([wait,trigger?.click({approval:options.approval})]);
        return result;
      } finally {
        this.#waiters.delete(listener);
        signal.removeEventListener('abort',abort);
      }
    });
  }

  async network(kind, part, options = {}) {
    const { method, status, trigger } = options;
    check(kind !== 'request' || status == null,'Options','Only responses have a status');
    if (trigger && this.browser.policy.dryRun) {
      await trigger.click({approval:options.approval});
      return { kind, dryRun: true };
    }
    const data = await this.#watch(kind, e => e.url.includes(part) && (!method || method === e.method) &&
      (status == null || status === e.status), options, trigger);
    const { url, ...safe } = data;
    this.browser.policy.log?.(safe);
    return safe;
  }
  waitForRequest(part, options) { return this.network('request', part, options); }
  waitForResponse(part, options) { return this.network('response', part, options); }

  async download(trigger, name, options = {}) {
    const policy = this.browser.policy;
    if (!policy.permit(await this.origin(), 'download', options.approval)) return;
    const dest=policy.downloadTarget(name);
    const key=process.platform==='win32' ? dest.toLowerCase() : dest;
    check(!this.#downloading && !policy.downloads.has(key),'Download','Download already in progress');
    this.#downloading=true;
    policy.downloads.add(key);
    try {
      const event = await this.#watch('download', e => options.expectedUrl == null || e.url === options.expectedUrl, options, trigger);
      check(event.state === 'completed', 'Download', 'Download cancelled');
      const src = policy.file('download', event.guid);
      guard();
      await copyFile(src, dest, constants.COPYFILE_EXCL);
      await unlink(src);
      return dest;
    } finally {
      policy.downloads.delete(key);
      this.#downloading=false;
    }
  }

  async capture(options) {
    check(!this.capturing,'Capture','Another snapshot is in progress');
    this.capturing=true;
    try {
      const origin=await this.origin();
      const safe = await this.evaluate(allowed=>{
        if (location.origin !== allowed) return false;
        const roots=[document], fields=[];
        for (const root of roots) {
          if (root.querySelector('input[type=password],[data-autoweb-private]')) return false;
          for (const el of root.querySelectorAll('*')) {
            if (el.shadowRoot) roots.push(el.shadowRoot);
            if (el.matches('input,textarea,select,[contenteditable],iframe')) fields.push(el);
          }
        }
        const previous = fields.map(el=>[el,el.style.getPropertyValue('visibility'),el.style.getPropertyPriority('visibility')]);
        globalThis.__awRestore = () => {
          for (const [el,value,priority] of previous) el.style.setProperty('visibility',value,priority);
          delete globalThis.__awRestore;
        };
        for (const el of fields) el.style.setProperty('visibility','hidden','important');
        return true;
      },[origin]);
      check(safe,'Capture','Snapshot skipped on a sensitive document');
      return await this.send('Page.captureScreenshot',options);
    } finally {
      try { await cleanup(()=>this.evaluate(()=>globalThis.__awRestore?.())); }
      finally { this.capturing=false; }
    }
  }

  async screenshot(name, {approval,rect}={}) {
    const policy = this.browser.policy;
    if (!policy.permit(await this.origin(), 'screenshot', approval)) return;
    const path = policy.file('artifact', name);
    const clip = rect && { x: rect.left, y: rect.top, width: rect.width, height: rect.height, scale: 1 };
    const { data } = await this.capture({ format: 'png', captureBeyondViewport: true, clip });
    guard();
    await writeFile(path, Buffer.from(data, 'base64'), { flag: 'wx', mode:0o600 });
    return path;
  }

  async scrollBy(pixels) {
    check(Number.isFinite(pixels), 'Options', 'Expected a finite scroll amount');
    if (this.browser.policy.permit(await this.origin(), 'scrollBy'))
      await this.evaluate(amount => window.scrollBy(0, amount), [pixels]);
  }

  suggest(text) { return this.find(text).read('suggest'); }

  async extract(fields, { root } = {}) {
    const { extract } = await import('../tools/extract.mjs');
    return extract(this, fields, root);
  }

  async harvest(options = {}) {
    const { harvest } = await import('../tools/extract.mjs');
    return harvest(this, options);
  }

  async record(options) {
    const { Recorder } = await import('../tools/recorder.mjs');
    return Recorder.start(this,options);
  }

  async pick(timeout = 60000) {
    await this.origin();
    const { pick } = await import('../tools/picker.mjs');
    return this.evaluate(pick, [timeout], false, timeout + 1000);
  }
}

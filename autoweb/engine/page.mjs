import { writeFile, copyFile, unlink, constants } from 'node:fs/promises';
import { setTimeout as delay } from 'node:timers/promises';
import { check, AutoWebError } from './transport.mjs';
import { Scope } from './locator.mjs';

export class Page extends Scope {
  #stop = new AbortController();
  #waiters = new Set();
  #loaded = new Set();
  #requests = new Map();
  #downloads = new Map();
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
    await this.send('Page.enable');
    await this.send('Page.setLifecycleEventsEnabled', { enabled: true });
    await this.send('Network.enable');
    if (this.browser.policy.origins) {
      await this.send('Fetch.enable', { patterns: [{ resourceType: 'Document', requestStage: 'Request' }] });
    }
    this.frameId = (await this.frameInfo()).id;
  }

  dispose() {
    this.#stop.abort();
    for (const fn of this.#waiters) fn({ kind: 'closed' });
  }

  async close() {
    if (!this.signal.aborted) {
      this.dispose();
      await this.browser.transport.send('Target.closeTarget', { targetId: this.id });
    }
  }

  async send(method, args, timeout = this.browser.timeout) {
    check(!this.signal.aborted, 'Cancelled', 'Page closed or cancelled');
    return this.browser.transport.send(method, args, this.sessionId, timeout);
  }

  async frameInfo() { return (await this.send('Page.getFrameTree')).frameTree.frame; }
  async url() { return (await this.frameInfo()).url; }
  async origin() { return this.browser.policy.verify(await this.url()); }
  async title() { await this.origin(); return this.evaluate(() => document.title); }
  activate() { return this.send('Page.bringToFront'); }
  waitFor(selector, options) { return this.locator(selector).wait(options); }

  async evaluate(fn, args = [], handle = false, timeout = this.browser.timeout) {
    const { executionContextId } = await this.send('Page.createIsolatedWorld', {
      frameId: this.frameId, worldName: 'AutoWeb'
    });
    const { result, exceptionDetails } = await this.send('Runtime.evaluate', {
      expression: '(' + fn.toString() + ')(...' + JSON.stringify(args) + ')',
      returnByValue: !handle, awaitPromise: true, contextId: executionContextId, timeout
    }, timeout + 500);
    check(!exceptionDetails, 'Page', 'Page operation failed. Check the selector and current document');
    return handle ? result : result.value;
  }

  async until(predicate, timeout = this.browser.timeout) {
    const end = Date.now() + timeout;
    do {
      if (await predicate()) return;
      await delay(40, null, { signal: this.signal });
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
      return frame.loaderId !== before.loaderId ? this.#loaded.has(frame.loaderId) : frame.url !== before.url;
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
    const keys = { Backspace: 8, Tab: 9, Enter: 13, Escape: 27, ' ': 32, ArrowLeft: 37,
      ArrowUp: 38, ArrowRight: 39, ArrowDown: 40, Delete: 46, Home: 36, End: 35 };
    check(Object.hasOwn(keys, key) || key.length === 1, 'Key', 'Unsupported key');
    const params = { key, windowsVirtualKeyCode: keys[key] ?? key.toUpperCase().charCodeAt(0) };
    const text = key === 'Enter' ? '\r' : key.length === 1 ? key : '';
    await this.send('Input.dispatchKeyEvent', { type: 'keyDown', ...params, text });
    await this.send('Input.dispatchKeyEvent', { type: 'keyUp', ...params });
  }

  dialog(accept = false, promptText = '') {
    this.#dialog = { accept: accept && !this.browser.policy.dryRun, promptText };
  }

  event(method, p) {
    const emit = data => { for (const fn of this.#waiters) fn(data); };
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
    if (method === 'Page.frameNavigated' && !p.frame.parentId) this.frameId = p.frame.id;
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
    if (method === 'Network.requestWillBeSent') {
      const request = { method: p.request.method, start: p.timestamp, url: p.request.url };
      this.#requests.set(p.requestId, request);
      emit({ kind: 'request', url: p.request.url, method: request.method });
    }
    if (method === 'Network.responseReceived' || method === 'Network.loadingFailed') {
      const req = this.#requests.get(p.requestId);
      if (req) emit({ kind: 'response', method: req.method, url: p.response?.url ?? req.url,
        status: p.response?.status ?? 0, ms: Math.round((p.timestamp - req.start) * 1000) });
    }
    if (['Network.loadingFinished', 'Network.loadingFailed'].includes(method)) this.#requests.delete(p.requestId);
    if (method === 'Browser.downloadWillBegin' && p.frameId === this.frameId)
      this.#downloads.set(p.guid, p.suggestedFilename);
    if (method === 'Browser.downloadProgress' && p.state !== 'inProgress' && this.#downloads.has(p.guid)) {
      emit({ kind: 'download', guid: p.guid, name: this.#downloads.get(p.guid), state: p.state });
      this.#downloads.delete(p.guid);
    }
  }

  #watch(kind, match, timeout, trigger) {
    let listener, timer;
    const wait = new Promise((resolve, reject) => {
      listener = event => {
        if (event.kind === 'closed') reject(new AutoWebError('Cancelled', 'Page closed'));
        else if (event.kind === kind && match(event)) resolve(event);
      };
      this.#waiters.add(listener);
      timer = setTimeout(() => reject(new AutoWebError('Timeout', kind + ' timed out')), timeout ?? this.browser.timeout);
    });
    return Promise.all([wait, Promise.resolve().then(() => trigger?.click())])
      .then(([result]) => result)
      .finally(() => { clearTimeout(timer); this.#waiters.delete(listener); });
  }

  async network(kind, part, { method, status, timeout, trigger } = {}) {
    if (trigger && this.browser.policy.dryRun) {
      await trigger.click();
      return { kind, dryRun: true };
    }
    const data = await this.#watch(kind, e => e.url.includes(part) && (!method || method === e.method) &&
      (status == null || status === e.status), timeout, trigger);
    const { url, ...safe } = data;
    this.browser.policy.log?.(safe);
    return safe;
  }
  waitForRequest(part, options) { return this.network('request', part, options); }
  waitForResponse(part, options) { return this.network('response', part, options); }

  async download(trigger, name, options = {}) {
    const policy = this.browser.policy;
    const dest = policy.file('download', name);
    if (!policy.permit(await this.origin(), 'download', options.approval)) return;
    const event = await this.#watch('download', () => true, options.timeout, trigger);
    check(event.state === 'completed', 'Download', 'Download cancelled');
    const src = policy.file('download', event.guid);
    await copyFile(src, dest, constants.COPYFILE_EXCL);
    await unlink(src);
    return dest;
  }

  async screenshot(name, rect) {
    const policy = this.browser.policy;
    if (!policy.permit(await this.origin(), 'screenshot')) return;
    const path = policy.file('artifact', name);
    const clip = rect && { x: rect.left, y: rect.top, width: rect.width, height: rect.height, scale: 1 };
    const { data } = await this.send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true, clip });
    await writeFile(path, Buffer.from(data, 'base64'), { flag: 'wx' });
    return path;
  }

  async scrollBy(pixels) {
    check(Number.isFinite(pixels), 'Options', 'Expected a finite scroll amount');
    if (this.browser.policy.permit(await this.origin(), 'scrollBy'))
      await this.evaluate(amount => window.scrollBy(0, amount), [pixels]);
  }

  async suggest(text) {
    await this.origin();
    return this.evaluate(query => {
      const words = query.toLowerCase().split(/\s+/).filter(Boolean);
      const nodes = document.querySelectorAll('button,input,textarea,select,a,[role],[data-testid]');
      const matches = [];
      for (const el of nodes) {
        const attrs = ['aria-label', 'data-testid', 'placeholder', 'name', 'id'];
        const label = [el.innerText, el.labels?.[0]?.innerText, ...attrs.map(a => el.getAttribute(a))].join(' ').toLowerCase();
        const score = words.filter(word => label.includes(word)).length;
        if (!score) continue;
        for (const attr of attrs) {
          const value = el.getAttribute(attr);
          if (!value) continue;
          const css = el.localName + '[' + attr + '=' + CSS.escape(value) + ']';
          if (document.querySelectorAll(css).length === 1) {
            matches.push({ css, score });
            break;
          }
        }
      }
      return matches.sort((a,b) => b.score - a.score).slice(0, 5);
    }, [text]);
  }

  async pick(timeout = 60000) {
    await this.origin();
    const { pick } = await import('../tools/picker.mjs');
    return this.evaluate(pick, [timeout], false, timeout + 1000);
  }
}

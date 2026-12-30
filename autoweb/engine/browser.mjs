import { spawn } from 'node:child_process';
import { rm } from 'node:fs/promises';
import { existsSync, mkdirSync, mkdtempSync, rmSync, realpathSync, writeFileSync, readFileSync } from 'node:fs';
import { homedir, tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';
import { AutoWebError, Transport, check } from './transport.mjs';
import { Policy } from '../safety/permissions.mjs';
import { Page } from './page.mjs';
import { guard, pause } from './operation.mjs';
import { runJobs } from './tasks.mjs';

const win = process.platform === 'win32';
const locked = error => error.code === 'EBUSY' || error.code === 'EPERM';

// Wait out short file locks without accepting stale DevTools endpoints.
async function removeMarker(path, name, deadline) {
  for (let attempt=0; ; attempt++) {
    try { return rmSync(path, {force:true}); }
    catch (error) {
      if (!locked(error)) throw error;
      const delay = 50 * (attempt + 1);
      check(attempt < 8 && Date.now() + delay < deadline, 'Launch',
        name + ' is locked. Close the previous AutoWeb session and retry.');
      await sleep(delay);
    }
  }
}

export function detect() {
  const dirs = ['ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA']
    .map(key => process.env[key]).filter(Boolean);
  const first = paths => paths.find(path => existsSync(path));
  return {
    chrome: first(win ? dirs.map(d => join(d, 'Google/Chrome/Application/chrome.exe')) :
      ['/usr/bin/google-chrome', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome']),
    edge: first(win ? dirs.map(d => join(d, 'Microsoft/Edge/Application/msedge.exe')) :
      ['/usr/bin/microsoft-edge', '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge']),
    chromium: first(['/usr/bin/chromium', '/usr/bin/chromium-browser'])
  };
}

function profilePath(name, profile) {
  if (profile === null) return realpathSync(mkdtempSync(join(tmpdir(), 'autoweb-')));
  check(typeof profile === 'string' && /^[a-zA-Z0-9_-]{1,64}$/.test(profile),
    'Profile', 'Use a short profile name, or null for a temporary session');
  const dir = join(win && process.env.LOCALAPPDATA || homedir(), '.autoweb', 'profiles', name + '-' + profile);
  mkdirSync(dir, { recursive: true, mode: 0o700 });
  return realpathSync(dir);
}

export class Browser {
  #stop = new AbortController();
  #pointerBusy = false;
  #pages = new Map();
  #sessions = new Map();
  #closing = new Set();
  #attaching = new Map();

  static async launch(options = {}) {
    const browser = new Browser(options);
    try {
      await browser.#start();
      return browser;
    } catch (error) {
      try { await browser.close(); }
      catch (cleanupError) { error.message += ' Cleanup also failed. ' + cleanupError.message; }
      throw error;
    }
  }

  constructor(options) {
    this.options = options;
    this.policy = new Policy(options);
    this.timeout = options.timeout ?? 10000;
    this.signal = this.#stop.signal;
    check(Number.isInteger(this.timeout) && this.timeout > 0 && this.timeout <= 3600000,
      'Options', 'Timeout must be 1–3600000 ms');
  }

  get preview() { return this.policy.preview; }

  async #start() {
    check(typeof WebSocket === 'function', 'Runtime', 'Use Node.js 22.4+ with built-in WebSocket support');
    const { browser = win ? 'edge' : 'chrome', executable, profile = 'default', headless = false,
      launchTimeout = 30000 } = this.options;
    check(Number.isInteger(launchTimeout) && launchTimeout > 0 && launchTimeout <= 3600000,
      'Options', 'Launch timeout must be 1–3600000 ms');
    const installed = detect();
    check(Object.hasOwn(installed, browser), 'Browser', 'Choose edge, chrome or chromium');
    const path = executable ? resolve(executable) : installed[browser];
    check(path && existsSync(path), 'Browser', 'Browser not installed. Run doctor or supply executable');
    const dir = profilePath(browser, profile);
    const lock = join(dir, '.autoweb.lock');
    try {
      writeFileSync(lock, String(process.pid), { flag: 'wx' });
    } catch {
      throw new AutoWebError('Profile', 'Profile busy or unavailable. Close its other session first');
    }
    const portFile = join(dir, 'DevToolsActivePort');
    const cleanup = async () => {
      if (this.detached) return;
      if (profile === null) await rm(dir, { force: true, recursive: true, maxRetries: 10, retryDelay: 100 });
      else await removeMarker(lock, 'Profile lock', Date.now()+2000);
    };
    this.unlock = () => rmSync(lock, { force: true });
    const until = Date.now() + launchTimeout;
    let exitCode, exitSignal, spawnError;
    try {
      await removeMarker(portFile, 'DevToolsActivePort', until);
      const args = [
        '--user-data-dir=' + dir, '--remote-debugging-address=127.0.0.1', '--remote-debugging-port=0',
        '--no-first-run', '--no-default-browser-check',
        ...(headless ? ['--headless'] : []), 'about:blank'
      ];
      this.child = spawn(path, args, { stdio: 'ignore', windowsHide: headless });
    } catch (error) {
      await cleanup();
      throw error;
    }
    this.exited = new Promise(resolveExit => {
      this.child.once('error', error => { spawnError = error.code || 'unknown'; });
      this.child.once('close', async (code, signal) => {
        exitCode = code;
        exitSignal = signal;
        this.ended = true;
        this.cancel();
        this.transport?.shutdown();
        try { await cleanup(); } catch { this.cleanupFailed = true; }
        resolveExit();
      });
    });
    let connectionFailed = false;
    while (Date.now() < until && !this.ended && !spawnError) {
      let data;
      try { data = readFileSync(portFile, 'utf8'); } catch (error) {
        if (error.code !== 'ENOENT' && !locked(error)) throw error;
      }
      const match = /^(\d+)\r?\n(\/devtools\/browser\/[a-z0-9-]+)$/i.exec(data?.trim());
      const remaining = until - Date.now();
      if (match && remaining > 0) {
        try {
          this.transport = await Transport.connect('ws://127.0.0.1:' + match[1] + match[2],
            Math.min(remaining, Math.max(this.timeout, 15000)), this.signal);
          break;
        } catch (error) {
          if (error.code !== 'Connection') throw error;
          connectionFailed = true;
        }
      }
      if (!this.ended) await sleep(Math.min(connectionFailed ? 250 : 60, Math.max(0,until-Date.now())));
    }
    const launchReason = spawnError ? 'could not spawn browser (' + spawnError + ')' :
      this.ended ? 'browser exited early (code ' + (exitCode ?? exitSignal ?? 'unknown') + ')' :
      connectionFailed ? 'DevTools port appeared but the connection failed' :
      'timed out waiting for DevToolsActivePort';
    check(this.transport, 'Launch',
      `Browser failed to start local DevTools (${launchReason}). Check executable, profile, display and managed policy`);
    this.transport.on('disconnect', () => this.cancel());
    this.transport.on('event', (session, method, data) => {
      if (method === 'Target.detachedFromTarget') this.#sessions.get(data.sessionId)?.dispose();
      if (method.startsWith('Browser.download')) {
        for (const page of this.#pages.values()) page.event(method, data);
      } else {
        this.#sessions.get(session)?.event(method, data);
      }
    });
    const initialize = (method, params) => {
      const remaining = until - Date.now();
      check(remaining > 0, 'Launch', 'DevTools connected but browser setup exceeded the launch timeout');
      // A native first-run dialog can block browser setup until the user responds.
      return this.transport.send(method, params, undefined, remaining);
    };
    await initialize('Browser.getVersion');
    const downloadPath = this.policy.downloadDir;
    await initialize('Browser.setDownloadBehavior', downloadPath && !this.policy.dryRun ?
      { behavior: 'allowAndName', downloadPath, eventsEnabled: true } : { behavior: 'deny' });
  }

  check() {
    check(!this.signal.aborted, 'Cancelled', 'Browser stopped or disconnected');
  }

  async closeTab(id) {
    this.#closing.add(id);
    if (this.#closing.size>128) this.#closing.delete(this.#closing.values().next().value);
    try { await this.transport.send('Target.closeTarget',{targetId:id}); }
    catch (error) { this.#closing.delete(id); throw error; }
  }

  async #attach(info) {
    const id=info.targetId;
    if (this.#attaching.has(id)) return this.#attaching.get(id);
    if (this.#pages.has(id)) return this.#pages.get(id);
    const pending=this.#connectTab(info);
    this.#attaching.set(id,pending);
    try {return await pending;}
    finally {this.#attaching.delete(id);}
  }

  async #connectTab(info) {
    if (this.#pages.has(info.targetId)) return this.#pages.get(info.targetId);
    const { sessionId } = await this.transport.send('Target.attachToTarget', { targetId: info.targetId, flatten: true });
    this.check();
    const page = new Page(this, info, sessionId);
    this.#pages.set(info.targetId, page);
    this.#sessions.set(sessionId, page);
    page.signal.addEventListener('abort', () => {
      this.#sessions.delete(sessionId);
      this.#pages.delete(info.targetId);
    }, { once: true });
    try {
      await page.init();
      check(!page.signal.aborted, 'Protocol', 'Target closed during initialization');
    } catch (error) {
      page.dispose();
      await this.transport.send('Target.detachFromTarget', {sessionId}, undefined, 1500).catch(()=>{});
      throw error;
    }
    return page;
  }

  async pages({urlFilter}={}) {
    // Enumerate only on request. Managed startup tabs can still be changing their URL.
    this.check();
    check(urlFilter===undefined || typeof urlFilter==='function','Options','Expected a URL filter function');
    const { targetInfos } = await this.transport.send('Target.getTargets');
    const targets=targetInfos.filter(t=>{
      if (t.type!=='page' || this.#closing.has(t.targetId)) return false;
      if (t.url!=='about:blank') {
        if (!/^https?:\/\//i.test(t.url)) return false;
        try { this.policy.verify(t.url); }
        catch { return false; }
      }
      return !urlFilter || urlFilter(t.url)===true;
    });
    const pages=await Promise.all(targets.map(async t=>{
      try {return await this.#attach(t);}
      catch (e) {
        // A user may close a tab between the list and attach commands.
        if (e.code==='Protocol' && /No target with given id|No session with given id|Target closed/i.test(e.message)) return;
        throw e;
      }
    }));
    return pages.filter(p=>p && !p.signal.aborted && !this.#closing.has(p.id));
  }

  // Chromium may suspend pointer delivery to a background tab. Keep focus
  // stable from the first movement through release, leaving reads concurrent.
  async withPointer(action) {
    const waited=this.#pointerBusy;
    while (this.#pointerBusy) await pause(8,this.signal);
    guard();
    this.check();
    this.#pointerBusy=true;
    try { return await action(waited); }
    finally { this.#pointerBusy=false; }
  }

  async newPage({ newWindow = false } = {}) {
    this.check();
    const { targetId } = await this.withPointer(()=>
      this.transport.send('Target.createTarget', { url: 'about:blank', newWindow }));
    try {
      return await this.#attach({ targetId, url: 'about:blank' });
    } catch (error) {
      // Only newPage owns this target. Leave pre-existing tabs open.
      await this.closeTab(targetId).catch(()=>{});
      throw error;
    }
  }

  async runWorkflow(flow,options) {
    const {runWorkflow}=await import('./workflow.mjs');
    return runWorkflow(this,flow,options);
  }

  async batch(items, task, options) {
    const { batch } = await import('../tools/checkpoint.mjs');
    return batch(this, items, task, options);
  }

  async record(page,options) {
    if (!page) {
      const pages = await this.pages();
      check(pages.length === 1, 'Recording', 'Specify which page to record');
      page = pages[0];
    }
    check(page.browser === this, 'Recording', 'Choose a page in this browser');
    return page.record(options);
  }

  run(items, task, options) { return runJobs(this, items, task, options); }

  cancel() {
    this.#stop.abort();
    for (const page of this.#pages.values()) page.dispose();
  }

  async restart() {
    await this.close();
    return Browser.launch(this.options);
  }

  disconnect() {
    check(this.options.profile !== null && !this.options.headless, 'Profile', 'Detach requires a visible persistent profile');
    this.unlock();
    this.detached = true;
    this.cancel();
    this.transport.shutdown();
    this.child.unref();
  }

  async close() {
    if (this.detached || !this.child) return;
    this.cancel();
    if (this.transport && !this.transport.closed) {
      await this.transport.send('Browser.close', {}, undefined, 2000).catch(() => {});
      this.transport.shutdown();
      if (!this.ended) await Promise.race([this.exited, sleep(3000, null, { ref: false })]);
    }
    if (!this.ended) this.child.kill();
    if (!this.ended) await Promise.race([this.exited, sleep(3000, null, { ref: false })]);
    if (!this.ended) this.child.kill('SIGKILL');
    await this.exited;
    check(!this.cleanupFailed, 'Cleanup', 'Could not clean up profile files');
  }
}

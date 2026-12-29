import { operation, pause, dispatched, guard, cleanup } from './operation.mjs';
import { validateCondition } from './waits.mjs';
import { inspect } from './dom.mjs';
import { check, AutoWebError } from './transport.mjs';

function controlValue(value) {
  check(['string','number','boolean'].includes(typeof value),'Data','A form value must be text, a number or a boolean');
  if (typeof value==='number') check(Number.isFinite(value) && Math.abs(value)<=Number.MAX_SAFE_INTEGER,
    'Precision','Supply exact numbers and long identifiers as strings');
  return String(value);
}

export class Scope {
  constructor(page, scopes = []) { this.page = page; this.scopes = scopes; }
  frame(selector) { return new Scope(this.page, [...this.scopes, { kind: 'frame', selector }]); }
  shadow(selector) { return new Scope(this.page, [...this.scopes, { kind: 'shadow', selector }]); }
  find(kind, value, extra) {
    if (arguments.length === 1) return this.find('smart', kind);
    return new Locator(this.page, { scopes: this.scopes, kind, value, extra });
  }
  locator(css) { return this.find('css', css); }
  xpath(path) { return this.find('xpath', path); }
  text(value) { return this.find('text', value); }
  role(role, { name } = {}) { return this.find('role', role, name); }
  label(value) { return this.find('label', value); }
  placeholder(value) { return this.find('placeholder', value); }
  testId(value) { return this.find('testId', value); }
  attr(name, value) { return this.find('attr', name, value); }
  table(css) { return this.locator(css); }
}

export class Locator {
  constructor(page, spec) { this.page = page; this.spec = spec; }

  async read(op, arg, options = {}) {
    const end = Date.now() + (options.timeout ?? this.page.browser.timeout);
    let reason, last;
    do {
      const origin = await this.page.origin();
      let result;
      try {
        result = await this.page.evaluate(inspect, [this.spec, op, arg, origin]);
      } catch (error) {
        if (error.code !== 'Protocol' || !/context|navigat|frame/i.test(error.message)) throw error;
        result = { wait: 'navigating' };
      }
      check(!result.error, 'Locator', result.error);
      if (!result.wait) {
        if (op !== 'point' || JSON.stringify(last) === JSON.stringify(result.value)) return result.value;
        last = result.value;
        reason = 'moving';
      } else {
        last = null;
        reason = result.wait;
      }
      await pause(last ? 24 : 50, this.page.signal);
    } while (Date.now() < end);
    throw new AutoWebError('Timeout', this.spec.kind + ' locator timed out: ' + reason);
  }

  count() { return this.read('count'); }
  async wait(options) { await this.read('visible', null, options); }
  text() { return this.read('text'); }
  html() { return this.read('html'); }
  value() { return this.read('value'); }
  attribute(name) { return this.read('attribute', name); }
  checked() { return this.read('checked'); }
  rows() { return this.read('rows'); }
  async screenshot(name, options) { return this.page.screenshot(name, {...options,rect:await this.read('visible')}); }

  async action(type, arg, options = {}) {
    if (options.expect != null) validateCondition(options.expect);
    return operation({timeout:options.timeout ?? this.page.browser.timeout,signal:options.signal},async()=>{
      if (['fill','type','select'].includes(type)) arg=controlValue(arg);
      await this.perform(type,arg,options);
      if (options.expect && !this.page.browser.policy.dryRun)
        await this.page.waitUntil(typeof options.expect === 'string' ? {text:options.expect} : options.expect, options);
    });
  }

  async perform(type, arg, options) {
    const page = this.page;
    const origin = await page.origin();
    const policy = page.browser.policy;
    if (!policy.permit(origin, type, type === 'upload' ? options.approval ?? 'upload' : options.approval)) return;
    const invoke = async (op, value) => {
      if (op === 'select') dispatched();
      const result = await page.evaluate(inspect, [this.spec, op, value, origin]);
      check(!result.wait && !result.error, 'Locator', result.error ?? result.wait);
      return result.value;
    };
    if (type === 'scroll') return invoke('scroll');
    if (type === 'upload') {
      const file = policy.file('upload', arg);
      const { objectId, subtype } = await page.evaluate(inspect, [this.spec, 'file', null, origin], true);
      check(objectId && subtype === 'node', 'Locator', 'Expected a unique file input');
      try { await page.send('DOM.setFileInputFiles', { files: [file], objectId }); }
      finally { await cleanup(()=>page.send('Runtime.releaseObject', { objectId })).catch(() => {}); }
      return;
    }
    const point = await this.read('point', null, options);
    check(await page.origin() === origin, 'Origin', 'Page changed before action');
    const verify = async (op, expected) => {
      if (options.verify === false) return;
      await pause(35,page.signal);
      const actual = await invoke(op);
      check(actual === expected, 'Verification', 'Control rejected or changed the requested value');
    };
    if (type === 'select') {
      await invoke('select', arg);
      return verify('value',arg);
    }
    if (['type', 'fill', 'press'].includes(type)) {
      await invoke('focus', type === 'fill' ? 'replace' : type === 'type');
      if (type === 'press') return page.key(arg);
      if (type === 'fill' && arg === '') await page.key('Backspace');
      else {
        const chunks = type === 'type' ? Array.from(arg) : [arg];
        for (const text of chunks) {
          check(await invoke('focused'), 'Locator','Field lost focus before text insertion');
          await page.send('Input.insertText', { text });
        }
      }
      if (type === 'fill') await verify('value',arg);
      return;
    }
    const changed=await page.browser.withPointer(async waited=>{
      if (type==='check' && await invoke('toggle')===arg) return false;
      if (waited || await page.evaluate(()=>document.hidden)) {
        await page.send('Page.bringToFront');
        const current=await invoke('confirm');
        check(current.node===point.node && current.x===point.x && current.y===point.y,
          'Locator','Target changed while activating the tab');
      }
      await this.#mouse(type,arg,options,point,invoke);
      return true;
    });
    if (changed && type==='check') await verify('toggle',arg);
  }

  async #mouse(type,arg,options,point,invoke) {
    const page=this.page;
    const mouse = (type, { x, y }, params = {}) => page.send('Input.dispatchMouseEvent', { type, x, y, ...params });
    await mouse('mouseMoved', point);
    if (type === 'hover') return;
    const button = type === 'rightClick' ? 'right' : 'left';
    for (let count = 1; count <= (type === 'doubleClick' ? 2 : 1); count++) {
      const params = { button, clickCount: count };
      let end = point;
      if (type === 'dragTo') {
        check(arg.page === page, 'Locator', 'Drag target must be on the same page');
        end = await arg.read('point', null, options);
      }
      if (count===1 && type==='click' && typeof options.expect==='string') {
        const alreadyShown=await page.evaluate(text=>document.body?.innerText.includes(text),[options.expect]);
        check(!alreadyShown,'Verification','Confirmation was already visible before the click');
      }
      const current = await invoke('confirm');
      check(current.node === point.node && current.x === point.x && current.y === point.y,
        'Locator','Target changed before dispatch');
      guard();
      await mouse('mousePressed', point, params);
      try {
        if (end !== point) {
          for (let n = 1; n <= 10; n++) {
            await mouse('mouseMoved', { x: point.x + (end.x - point.x) * n / 10,
              y: point.y + (end.y - point.y) * n / 10 }, { buttons: 1, button });
          }
        }
      } finally {
        try { guard(); }
        catch (error) {
          await cleanup(()=>mouse('mouseReleased',{x:-1,y:-1},params)).catch(()=>{});
          throw error;
        }
        await mouse('mouseReleased', end, params);
      }
    }
  }

  click(options) { return this.action('click', null, options); }
  doubleClick(options) { return this.action('doubleClick', null, options); }
  rightClick(options) { return this.action('rightClick', null, options); }
  hover(options) { return this.action('hover', null, options); }
  scroll(options) { return this.action('scroll', null, options); }
  fill(text, options) { return this.action('fill', text, options); }
  clear(options) { return this.fill('', options); }
  type(text, options) { return this.action('type', text, options); }
  press(key, options) { return this.action('press', key, options); }
  select(value, options) { return this.action('select', value, options); }
  check(options) { return this.action('check', true, options); }
  uncheck(options) { return this.action('check', false, options); }
  dragTo(target, options) { return this.action('dragTo', target, options); }
  upload(file, options) { return this.action('upload', file, options); }
}

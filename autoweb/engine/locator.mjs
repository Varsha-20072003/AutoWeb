import { setTimeout as delay } from 'node:timers/promises';
import { inspect } from './dom.mjs';
import { check, AutoWebError } from './transport.mjs';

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
      await delay(50, undefined, { signal: this.page.signal });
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
  async screenshot(name) { return this.page.screenshot(name, await this.read('visible')); }

  async action(type, arg, options = {}) {
    const page = this.page;
    const origin = await page.origin();
    const policy = page.browser.policy;
    if (!policy.permit(origin, type, type === 'upload' ? options.approval ?? 'upload' : options.approval)) return;
    const invoke = async (op, value) => {
      const result = await page.evaluate(inspect, [this.spec, op, value, origin]);
      check(!result.wait && !result.error, 'Locator', result.error ?? result.wait);
    };
    if (type === 'scroll') return invoke('scroll');
    if (type === 'upload') {
      const file = policy.file('upload', arg);
      const { objectId, subtype } = await page.evaluate(inspect, [this.spec, 'file', null, origin], true);
      check(objectId && subtype === 'node', 'Locator', 'Expected a unique file input');
      try { await page.send('DOM.setFileInputFiles', { files: [file], objectId }); }
      finally { await page.send('Runtime.releaseObject', { objectId }).catch(() => {}); }
      return;
    }
    const point = await this.read('point', null, options);
    check(await page.origin() === origin, 'Origin', 'Page changed before action');
    if (type === 'select') return invoke('select', arg);
    if (['type', 'fill', 'press'].includes(type)) {
      await invoke('focus', type === 'fill' ? 'replace' : type === 'type');
      if (type === 'press') return page.key(arg);
      if (type === 'fill' && arg === '') return page.key('Backspace');
      const chunks = type === 'type' ? Array.from(String(arg)) : [String(arg)];
      for (const text of chunks) await page.send('Input.insertText', { text });
      return;
    }
    if (type === 'check' && await this.checked() === arg) return;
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
      await mouse('mousePressed', point, params);
      try {
        if (end !== point) {
          for (let n = 1; n <= 10; n++) {
            await mouse('mouseMoved', { x: point.x + (end.x - point.x) * n / 10,
              y: point.y + (end.y - point.y) * n / 10 }, { buttons: 1, button });
          }
        }
      } finally { await mouse('mouseReleased', end, params); }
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

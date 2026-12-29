import { validate } from '../tools/workflow.mjs';
import { check } from '../engine/transport.mjs';
import { originOf } from '../safety/permissions.mjs';

export class Session {
  constructor(browser, flow, {screenshots=false} = {}) {
    this.browser = browser;
    const {url, steps} = validate(flow);
    this.origin = originOf(url);
    this.url = url;
    this.steps = [{action:'goto',css:new URL(url).pathname}, ...steps.map(({action,css,variable})=>({action,css,variable}))];
    this.inputs = new Map();
    this.breakpoints = new Set();
    this.events = [];
    this.images = new Map();
    this.capture = screenshots;
    this.index = 0;
    this.status = 'ready';
    this.revision = 0;
    this.log('Workflow loaded');
  }

  log(message) {
    this.events.push({time:Date.now(), message});
    if (this.events.length>100) this.events.shift();
    this.revision++;
  }

  state() {
    return {
      origin:this.origin, browser:this.browser.options.browser, steps:this.steps, status:this.status,
      events:this.events, index:this.index, breaks:[...this.breakpoints], revision:this.revision,
      variables:[...new Set(this.steps.map(s=>s.variable).filter(Boolean))].map(name=>({name, ready:this.inputs.has(name)})),
      locator:this.locator, canRetry:this.canRetry, images:[...this.images.keys()]
    };
  }

  async command({command, index, name, value}) {
    if (command === 'break') {
      check(this.steps[index] && Number.isInteger(index), 'Step','Invalid step');
      if (this.breakpoints.has(index)) this.breakpoints.delete(index);
      else this.breakpoints.add(index);
      this.revision++;
      return;
    }
    if (command === 'stop') {
      this.status = 'stopped';
      this.inputs.clear();
      this.log('Stopped. Close Studio to end this session.');
      await this.page?.close().catch(()=>{});
      return;
    }
    if (command === 'pause' && this.status === 'running') {
      this.mode = 'step';
      this.log('Pausing after the current step');
      return;
    }
    check(['ready','paused','error'].includes(this.status) && !this.busy,'State','Control unavailable');
    if (command === 'set') {
      check(typeof value === 'string' && this.steps.some(s=>s.variable === name),'Variable','Unknown variable');
      this.inputs.set(name,value);
      this.revision++;
      return;
    }
    if (command === 'pick' && this.page) {
      this.busy = true;
      this.log('Select an element in the target window');
      try {
        await this.page.activate();
        const list = await this.page.pick(30000);
        if (this.status !== 'stopped') {
          this.locator = list?.[0]?.css;
          this.log(this.locator ? 'Locator selected' : 'Picker dismissed');
        }
      } finally { this.busy = false; }
      return;
    }
    check(['run','step','retry'].includes(command),'Command','Unknown Studio command');
    if (this.status === 'error') check(command === 'retry' && this.canRetry,'Retry','Review the last action manually');
    else check(command !== 'retry','Retry','No failed step');
    this.busy = true;
    this.mode = command === 'run' ? 'run' : 'step';
    this.status = 'running';
    this.log(this.mode === 'run' ? 'Run started' : 'Single step');
    this.task = this.execute().finally(()=>{ this.busy = false; });
  }

  async execute() {
    try {
      while (this.status === 'running') {
        const step = this.steps[this.index];
        this.canRetry = false;
        if (step.variable && !this.inputs.has(step.variable)) {
          this.status = 'paused';
          this.log('Set ' + step.variable + ' to continue');
          return;
        }
        const started = Date.now();
        if (step.action === 'goto') {
          this.page = await this.browser.newPage();
          if (this.status === 'stopped') return this.page.close();
          await this.page.goto(this.url);
        } else {
          check(await this.page.origin() === this.origin,'Origin','Target origin changed');
          const locator = this.page.locator(step.css);
          const arg = step.variable ? this.inputs.get(step.variable) : undefined;
          const result = await locator[step.action](arg);
          if (step.action === 'text') step.length = result.length;
        }
        if (this.status === 'stopped') return;
        step.ms = Date.now()-started;
        if (this.capture) {
          try {
            if (await this.page.origin() === this.origin) {
              await this.page.activate();
              const {data} = await this.page.send('Page.captureScreenshot',{format:'jpeg',quality:55});
              if (this.images.size === 5) this.images.delete(this.images.keys().next().value);
              this.images.set(this.index, data);
            }
          } catch { this.log('Snapshot unavailable'); }
        }
        if (this.status === 'stopped') return;
        this.log('Step ' + (++this.index) + ' · ' + step.action + ' · ' + step.ms + ' ms');
        if (this.index === this.steps.length) {
          this.status = 'complete';
          this.inputs.clear();
          this.log('Workflow complete');
        } else if (this.mode === 'step' || this.breakpoints.has(this.index)) {
          this.status = 'paused';
          this.log('Paused before step ' + (this.index+1));
        }
      }
    } catch (error) {
      if (this.status === 'stopped') return;
      this.status = 'error';
      this.canRetry = ['text','wait'].includes(this.steps[this.index].action);
      this.log((error.code || 'Error') + ' at step ' + (this.index+1) +
        (this.canRetry ? '. Check the locator and retry.' : '. Check the page before running again.'));
    }
  }
}

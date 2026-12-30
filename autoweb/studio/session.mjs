import {check} from '../engine/transport.mjs';
import {Machine} from '../engine/workflow.mjs';
import {reads,targets} from '../tools/plan.mjs';
import {recovery} from '../tools/checkpoint.mjs';

export class Session extends Machine {
  constructor(browser,flow,options={}) {
    super(browser,flow,{...options,network:true});
    this.checkpoint=options.checkpoint;
    this.repairs=[];
    this.breakpoints = new Set();
    this.events = [];
    this.images = new Map();
    this.capture = !!options.screenshots;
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
      variables:this.variables.map(name=>({name, ready:this.inputs.has(name)})),
      preview:!!this.browser.policy?.dryRun,review:this.review, recovery:!!this.checkpoint, strict:this.strict, records:this.rows.length,
      stats:this.stats(), skipped:this.skipped,repairs:this.repairs,locator:this.locator, canRetry:this.canRetry, images:[...this.images.keys()]
    };
  }

  async command({command, index, name, value, revision}) {
    check(this.status!=='stopped' || command==='stop','State','Session has stopped');
    if (command==='edit') {
      check(revision===undefined || revision===this.revision,'StaleEdit','The session changed during editing');
      check(this.status==='ready' && !this.busy && Array.isArray(value),'State','Edit before starting');
      this.configure({version:2,steps:value,url:this.url,skipped:this.skipped});
      this.breakpoints.clear();
      for (const k of this.inputs.keys()) if (!this.variables.includes(k)) this.inputs.delete(k);
      this.log('Updated workflow · '+value.length+' actions');
      return;
    }
    if (command==='recovery') {
      check(this.checkpoint && !this.busy,'State','Open Studio with a closed checkpoint');
      const report=recovery(this.checkpoint,value);
      this.review={counts:report.counts,records:report.records.filter(r=>r.status==='review' || value?.id!=null).slice(0,100)};
      this.log('Checked batch status');
      return;
    }
    if (command === 'break') {
      check(this.steps[index] && Number.isInteger(index), 'Step','Invalid step');
      if (this.breakpoints.has(index)) this.breakpoints.delete(index);
      else this.breakpoints.add(index);
      this.revision++;
      return;
    }
    if (command === 'stop') {
      this.status = 'stopped';
      this.images.clear();
      this.repairs=[];
      this.locator=null;
      this.inputs.clear();
      this.log('Session stopped. You can close this tab.');
      this.output=[];
      this.review=null;
      await this.close();
      return;
    }
    if (command === 'pause' && this.status === 'running') {
      this.mode = 'step';
      this.log('Pausing after the current step');
      return;
    }
    check(['ready','paused','error'].includes(this.status) && !this.busy,'State','Control unavailable');
    if (command==='review') {
      this.skipped=0;
      this.log('Omissions reviewed');
      return;
    }
    if (command==='suggest' || command==='repair') {
      check(this.page && targets.includes(this.steps[this.index]?.action) && this.index>0 && index===this.index &&
        (this.status==='paused' || this.canRetry),'State','Pause before repairing a step');
      this.busy=true;
      try {
        if (command==='suggest') {
          check(typeof value==='string' && value.trim(),'Locator','Enter a control name');
          this.repairs=await this.page.suggest(value);
          this.log('Found '+this.repairs.length+' possible replacements');
        } else {
          check(value && (this.repairs.some(s=>s.css===value) || this.locator===value),
            'Locator','Choose a reviewed selector');
          check(await this.page.locator(value).count()===1,'Locator','Replacement is no longer unique');
          this.steps[index].css=value;
          delete this.steps[index].fallbacks;
          this.repairs=[];
          this.locator=null;
          this.log('Updated selector for step '+(index+1));
        }
      } finally { this.busy=false; }
      return;
    }
    if (command === 'set') {
      check(typeof value === 'string' && this.variables.includes(name),'Variable','Unknown variable');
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
    check(!this.skipped,'Review','Review omitted interactions before replay');
    this.busy = true;
    this.repairs=[];
    this.locator=null;
    this.mode = command === 'run' ? 'run' : 'step';
    this.status = 'running';
    this.log(this.mode === 'run' ? 'Run started' : 'Single step');
    this.task = this.execute().finally(()=>{ this.busy = false; });
  }

  async execute() {
    try {
      while (this.status === 'running') {
        const i=this.index, step=this.steps[i];
        this.canRetry = false;
        const missing=this.variables.find(v=>!this.inputs.has(v));
        if (missing) {
          this.status='paused';
          this.log('Set '+missing+' to continue');
          return;
        }
        await this.advance();
        if (this.status==='stopped') return;
        if (this.total%50===0) await new Promise(resolve=>setImmediate(resolve));
        if (this.capture) {
          try {
            if (await this.page.origin() === this.origin) {
              await this.page.activate();
              const {data} = await this.page.capture({format:'jpeg',quality:55});
              if (this.status==='stopped') return;
              if (this.images.size === 5) this.images.delete(this.images.keys().next().value);
              this.images.set(i, data);
            }
          } catch { this.log('Snapshot unavailable'); }
        }
        if (this.status === 'stopped') return;
        this.log('Step ' + (i+1) + ' · ' + step.action + ' · ' + step.ms + ' ms');
        if (this.index === this.steps.length) {
          this.status = 'complete';
          this.inputs.clear();
          this.values.clear();
          this.log('Workflow complete');
        } else if (this.mode === 'step' || this.breakpoints.has(this.index)) {
          this.status = 'paused';
          this.log('Paused before step ' + (this.index+1));
        }
      }
    } catch (error) {
      if (this.status === 'stopped') return;
      this.status = 'error';
      this.inputs.clear();
      this.canRetry = reads.has(this.steps[this.index]?.action) || error.code==='Review' && error.outcome==='prevented';
      if (error.code==='Review') this.repairs=(this.steps[this.index]?.fallbacks ?? []).map(css=>({css,score:'Fallback'}));
      this.log((error.code || 'Error') + ' at step ' + (this.index+1) +
        (this.canRetry ? '. Check the locator and retry.' : '. Check the page before running again.'));
    }
  }
}

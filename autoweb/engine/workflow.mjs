import {check,AutoWebError} from './transport.mjs';
import {operation,guard} from './operation.mjs';
import {originOf} from '../safety/permissions.mjs';
import {compile,reads,targets,writes} from '../tools/plan.mjs';
import {validate} from '../tools/workflow.mjs';

function limit(value,max) {
  check(Number.isInteger(value) && value>0 && value<=max,'Options','Invalid workflow limit');
  return value;
}

export class Machine {
  constructor(browser,flow,{rows=[],inputs={},maxSteps=10000,maxTabs=5,network=false,signal}={}) {
    validate(flow);
    this.browser=browser;
    this.strict=!!(flow.strict || browser.policy?.strict);
    check(!flow.strict || browser.policy?.strict,'Approval','This workflow requires strict mode');
    this.url=flow.url;
    this.origin=originOf(flow.url);
    this.rows=rows;
    check(Array.isArray(rows) && rows.length<=100000,'Data','Supply at most 100000 records');
    this.maxSteps=limit(maxSteps,1000000);
    this.maxTabs=limit(maxTabs,20);
    this.signal=signal;
    this.network=network;
    this.tabs=new Map();
    this.inputs=new Map(Object.entries(inputs));
    this.values=new Map();
    this.loops=new Map();
    this.handlers=[];
    this.output=[];
    this.timeline=[];
    this.total=0;
    this.duration=0;
    this.failed=0;
    this.repairs=[];
    this.configure(flow);
  }

  configure(flow) {
    const plan=compile({...flow,version:2});
    this.version=flow.version;
    this.skipped=flow.skipped ?? 0;
    this.steps=[{action:'goto',css:new URL(this.url).pathname},...plan.steps];
    this.jumps=plan.jumps;
    this.variables=plan.inputs;
    this.index=0;
  }

  exportFlow() {
    const steps=this.steps.slice(1).map(({ms,length,...s})=>{
      if (this.version===1) delete s.id;
      return s;
    });
    return {version:this.version,url:this.url,strict:this.strict,skipped:this.skipped,steps};
  }

  value(key) {
    if (key.startsWith('row.')) {
      const field=key.slice(4);
      check(this.row && Object.hasOwn(this.row,field),'Data','Missing row field');
      return this.row[field];
    }
    if (this.values.has(key)) return this.values.get(key);
    check(this.inputs.has(key) && this.inputs.get(key)!=null,'Variable','Missing workflow input');
    return this.inputs.get(key);
  }

  async open(tab,url) {
    check(!this.tabs.has(tab) && this.tabs.size<this.maxTabs,'Limit','Duplicate tab name or tab limit reached');
    const page=this.firstPage ?? await this.browser.newPage();
    this.firstPage=undefined;
    if (this.closed) { await page.close(); throw new AutoWebError('Cancelled','Workflow closed'); }
    this.tabs.set(tab,page);
    this.page=page;
    if (this.network) page.inspectNetwork?.();
    guard();
    // Start the navigation clock after the browser finishes creating the tab.
    await operation({timeout:this.browser.timeout},()=>page.goto(url));
  }

  async target(step) {
    const primary=this.page.locator(step.css);
    if (!step.fallbacks?.length) return primary;
    // Recheck the primary and alternatives together on lazy-loaded documents.
    let chosen;
    await this.page.until(async()=>{
      if (await primary.count()) {chosen=primary; return true;}
      let alternate;
      for (const css of step.fallbacks) {
        const candidate=this.page.locator(css);
        const n=await candidate.count();
        check(n<=1,'Locator','Ambiguous alternative selector');
        if (n===1) {
          check(!writes.has(step.action),'Review','Review the fallback before performing a write');
          check(!alternate,'Locator','Multiple alternative selectors matched. Review the field.');
          alternate={candidate,css};
        }
      }
      if (alternate) {
        chosen=alternate.candidate;
        this.repairs.push({step:this.index+1,alternative:step.fallbacks.indexOf(alternate.css)+1});
        return true;
      }
      return false;
    },step.timeout);
    return chosen;
  }

  async perform(step,i) {
    const {action,variable,as,approval,expect,timeout}=step;
    const jump=this.jumps.get(i);
    const options={approval,expect,timeout};
    if (action==='goto') await this.open('main',this.url);
    else if (action==='set') this.values.set(as,variable ? this.value(variable) : step.value);
    else if (action==='emit') {
      this.output.push(Object.fromEntries(Object.entries(step.fields).map(([k,v])=>[k,this.value(v)])));
    } else if (action==='if' && variable) {
      if (this.value(variable)!==step.equals) return (jump.mid ?? jump.end)+1;
    } else if (action==='else') return jump.end+1;
    else if (action==='try') this.handlers.push(jump);
    else if (action==='catch') {this.handlers.pop();return jump.end+1;}
    else if (action==='each') {
      if (!this.rows.length) return jump.end+1;
      this.loops.set(i,{index:0,previous:this.row,outer:this.values});
      this.values=new Map(this.values);
      this.row=this.rows[0];
    } else if (action==='end') {
      if (jump.loop) {
        const loop=this.loops.get(jump.start);
        if (++loop.index<this.rows.length) {
          this.values=new Map(loop.outer);
          this.row=this.rows[loop.index];
          return jump.start+1;
        }
        this.values=loop.outer;
        this.row=loop.previous;
        this.loops.delete(jump.start);
      }
    } else if (action==='switch') {
      const page=this.tabs.get(step.tab);
      check(page && await page.origin()===this.origin,'Origin','Unknown tab or changed origin');
      this.page=page;
      await page.activate();
    } else {
      check(await this.page.origin()===this.origin,'Origin','Workflow target origin changed');
      if (action==='if') {
        if (!await this.page.locator(step.css).count()) return (jump.mid ?? jump.end)+1;
      } else if (action==='tab') await this.open(step.tab,step.url);
      else if (action==='navigate') await this.page.goto(step.url);
      else if (action==='assert') await this.page.waitUntil(step.condition,options);
      else {
        check(targets.includes(action),'Workflow','Unknown action');
        const locator=await this.target(step);
        if (action==='text') {
          const result=await locator.text();
          step.length=result.length;
          if (as) this.values.set(as,result);
        } else if (action==='download') await this.page.download(locator,step.file,options);
        else if (action==='press') await locator.press(step.key,options);
        else if (variable) await locator[action](this.value(variable),options);
        else await locator[action](options);
      }
    }
    return i+1;
  }

  async advance() {
    check(!this.skipped,'Review','Review omitted interactions before replay');
    check(!this.closed,'Cancelled','Workflow closed');
    if (!this.index && !this.browser.policy?.dryRun) {
      const names=this.browser.policy?.approvals?.[this.origin] ?? [];
      for (const step of this.steps) {
        if (writes.has(step.action) && (this.strict || step.approval!=null))
          check(step.approval && Array.isArray(names) && names.includes(step.approval),'Approval','Missing workflow approval');
        if (step.action==='download') this.browser.policy.downloadTarget(step.file);
      }
    }
    check(this.total++<this.maxSteps,'Limit','Step budget exhausted');
    const i=this.index,step=this.steps[i];
    const start=performance.now();
    const entry={step:i+1,action:step.action,status:'ok'};
    try {
      // Explicit step limits and the enclosing workflow deadline still include setup.
      const opensTab=step.action==='goto' || step.action==='tab';
      const timeout=step.timeout ?? (opensTab ? undefined : this.browser.timeout);
      this.index=await operation({signal:this.signal,timeout,independent:true},
        ()=>this.perform(step,i));
    } catch (error) {
      entry.status='failed';
      this.failed++;
      if (!this.handlers.length || !reads.has(step.action) || !['Timeout','Locator'].includes(error.code)) throw error;
      // A handler may recover from an absent element, never from a possible write.
      const handler=this.handlers.pop();
      for (const start of [...this.loops.keys()].reverse()) {
        if (start>handler.index) {
          this.values=this.loops.get(start).outer;
          this.row=this.loops.get(start).previous;
          this.loops.delete(start);
        }
      }
      this.index=handler.mid+1;
      entry.status='caught';
    } finally {
      step.ms=entry.ms=Math.round(performance.now()-start);
      this.duration+=step.ms;
      if (this.timeline.length>=500) this.timeline.shift();
      this.timeline.push(entry);
    }
  }

  stats() {
    return {repairs:this.repairs.slice(),total:this.total,failed:this.failed,ms:this.duration,timeline:this.timeline.slice(),
      network:[...this.tabs.values()].flatMap(p=>p.networkHistory?.() ?? []).slice(-200)};
  }

  async close() {
    this.closed=true;
    this.inputs.clear();
    this.values.clear();
    this.loops.clear();
    await Promise.allSettled([...this.tabs.values()].map(p=>p.close()));
    this.tabs.clear();
  }
}

export async function runWorkflow(browser,flow,options={},firstPage) {
  const machine=new Machine(browser,flow,options);
  machine.firstPage=firstPage;
  for (const key of machine.variables) machine.value(key);
  try {
    await operation({timeout:options.timeout ?? 300000,signal:options.signal},async()=>{
      while (machine.index<machine.steps.length) {
        if (machine.total && machine.total%100===0) await new Promise(resolve=>setImmediate(resolve));
        await machine.advance();
      }
    });
    return {rows:machine.output,...machine.stats()};
  } catch (error) {
    error.stats=machine.stats();
    throw error;
  } finally {await machine.close();}
}

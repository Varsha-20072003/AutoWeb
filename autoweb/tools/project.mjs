import {mkdir,readFile,writeFile,readdir,realpath,lstat,unlink} from 'node:fs/promises';
import {join,resolve} from 'node:path';
import {randomUUID,createHash} from 'node:crypto';
import {Browser} from '../engine/browser.mjs';
import {check} from '../engine/transport.mjs';
import {runWorkflow} from '../engine/workflow.mjs';
import {originOf} from '../safety/permissions.mjs';
import {validate} from './workflow.mjs';
import {compile,migrate,writes} from './plan.mjs';
import {readData,writeData} from './data.mjs';
import {prepareRows} from './records.mjs';
import {report} from './report.mjs';
import {secret,taskXml} from './windows.mjs';

const save=(file,text)=>writeFile(file,text,{flag:'wx',mode:0o600});
const filename=name=>check(typeof name==='string' && /^[\w-][\w.-]*\.(csv|jsonl?|xlsx|sqlite3?)$/i.test(name),
  'File','Use a simple data filename');
const historyPattern=/^run-\d{13}-[a-f0-9-]{36}\.(json|html)$/;

async function safePath(root,name,directory=false) {
  const path=join(root,name);
  const info=await lstat(path);
  check(!info.isSymbolicLink() && (directory?info.isDirectory():info.isFile()) && await realpath(path)===path,
    'File','Expected a regular project path');
  return path;
}

export async function initProject(path,url) {
  originOf(url);
  const root=resolve(path);
  await mkdir(root,{mode:0o700});
  for (const name of ['data','runs','checkpoints','downloads']) await mkdir(join(root,name),{mode:0o700});
  await writeData(join(root,'project.json'),{browser:process.platform==='win32'?'edge':'chromium',headless:false,
    origin:originOf(url),keepRuns:20,workflow:'workflow.json',maxSteps:10000,maxTabs:5,timeout:300000});
  await writeData(join(root,'workflow.json'),{version:2,url,strict:true,steps:[{action:'wait',css:'body'}]});
  await save(join(root,'.gitignore'),'runs/\ndata/\ncheckpoints/\ndownloads/\n*.xml\n');
  return root;
}

export async function loadProject(path) {
  const root=await realpath(path);
  const config=await readData(await safePath(root,'project.json'));
  check(['edge','chrome','chromium'].includes(config.browser) && /^[\w-]+\.json$/.test(config.workflow) &&
    Number.isInteger(config.keepRuns) && config.keepRuns>=1 && config.keepRuns<=500,'Project','Invalid project settings');
  const flow=validate(await readData(await safePath(root,config.workflow)));
  check(config.origin===originOf(flow.url),'Origin','Project origin differs from the workflow');
  const data=await safePath(root,'data',true);
  const runs=await safePath(root,'runs',true);
  const dataset=async source=>{
    filename(source.file);
    return readData(await safePath(data,source.file),{sheet:source.sheet});
  };
  const options={...config.prepare};
  if (options.join) options.join={...options.join,rows:await dataset(options.join)};
  const rows=prepareRows(config.source ? await dataset(config.source) : [],options);
  if (config.output) filename(config.output);
  const plan=compile({...flow,version:2});
  let checkpoint;
  if (config.batch) {
    check(typeof config.batch.key==='string' && config.batch.key && rows.length && config.batch.revision &&
      typeof config.batch.revision==='string','Project','Supply batch rows, a key and a revision');
    prepareRows(rows,{key:config.batch.key});
    checkpoint=await safePath(root,'checkpoints',true);
  }
  const downloadDir=config.downloads===true ? await safePath(root,'downloads',true) : undefined;
  return {root,runs,flow,config,plan,rows,checkpoint,downloadDir};
}

export async function history(root,keep) {
  const runs=await safePath(await realpath(root),'runs',true);
  const files=(await readdir(runs)).filter(name=>historyPattern.test(name)).sort().reverse();
  const ids=[...new Set(files.map(name=>name.split('.')[0]))];
  if (keep) {
    const expired=new Set(ids.slice(keep));
    for (const name of files) if (expired.has(name.split('.')[0])) await unlink(await safePath(runs,name));
  }
  return ids.slice(0,keep);
}

async function executeProject(project,flags) {
  const {root,runs,flow,config,plan,rows,checkpoint}=project;
  const approvals=(process.env.AW_APPROVALS ?? '').split(',').filter(Boolean);
  const strict=flags.includes('--scheduled') || flow.strict===true;
  check(!flow.skipped,'Review','Review omitted interactions before running');
  if (strict) for (const step of plan.steps) if (writes.has(step.action))
    check(step.approval && approvals.includes(step.approval),'Approval','Missing approved action in project');
  const inputs=Object.fromEntries(plan.inputs.map(name=>[name,process.env['AW_'+name]]));
  for (const flag of flags) {
    if (flag==='--scheduled') continue;
    const match=/^--secret=(\w+):([\w-]+)$/.exec(flag);
    check(match && plan.inputs.includes(match[1]),'Options','Use --secret=variable:name for a declared input');
    check(plan.steps.every(step=>step.variable!==match[1] || step.action==='fill') &&
      !plan.steps.some(step=>Object.values(step.fields ?? {}).includes(match[1])),'Secret','Protected inputs may only fill controls');
    inputs[match[1]]=secret('read',match[2]);
  }
  check(plan.inputs.every(k=>inputs[k]!=null),'Variable','Missing AW_ input');
  const id='run-'+Date.now()+'-'+randomUUID();
  const opts={rows,inputs,maxSteps:config.maxSteps,maxTabs:config.maxTabs,timeout:config.timeout,network:true};
  let browser,stats={total:0,ms:0,failed:0},output=[];
  try {
    browser=await Browser.launch({browser:config.browser,origins:[config.origin],strict,approvals:{[config.origin]:approvals},
      profile:config.profile ?? null,headless:config.headless===true,
      downloadDir:project.downloadDir});
    if (checkpoint) {
      const revision=createHash('sha256').update(JSON.stringify([flow,config.batch.revision])).digest('hex');
      const results=await browser.batch(rows,async(page,row,index,signal)=>{
        const result=await runWorkflow(browser,flow,{...opts,rows:[row],signal},page);
        stats.total+=result.total;
        stats.ms+=result.ms;
        stats.timeline=[...(stats.timeline ?? []),...result.timeline].slice(-500);
        stats.network=[...(stats.network ?? []),...result.network].slice(-200);
        return result.rows;
      },{key:config.batch.key,revision,checkpoint,workers:config.batch.workers ?? 1,timeout:config.timeout ?? 300000});
      stats.failed=results.filter(r=>!r.ok).length;
      check(!stats.failed,'Review','Review the batch before resuming');
      if (config.output) check(results.every(r=>Array.isArray(r.value)),'Incomplete','An output row needs reconciliation');
      output=results.flatMap(r=>r.value ?? []);
    } else {
      const {rows:emitted,...metrics}=await browser.runWorkflow(flow,opts);
      stats=metrics;
      output=emitted;
    }
    if (config.output) {
      check(output.length && (config.expectedOutput==null || config.expectedOutput===output.length),
        'Incomplete','Empty or incomplete output');
      await writeData(join(runs,id+'-'+config.output),output,{safeCsv:true});
    }
    stats.status='complete';
  } catch (e) {
    stats=e.stats ?? stats;
    stats.failed ||= 1;
    stats.status='failed';
    throw e;
  } finally {
    await browser?.close();
    await save(join(runs,id+'.json'),JSON.stringify(stats));
    await save(join(runs,id+'.html'),report(stats));
    await history(root,config.keepRuns);
    console.log(id,stats.status,stats.total,'steps',stats.ms,'ms');
  }
}

export async function projectCommand([action,path,...args]) {
  check(path,'Options','Supply a project directory');
  if (action==='init') return console.log('Created',await initProject(path,args[0]));
  if (action==='history') return console.log((await history(path)).join('\n'));
  if (action==='migrate') {
    check(args[0],'Options','Supply a new destination file');
    const flow=validate(JSON.parse(await readFile(path,'utf8')));
    return save(args[0],JSON.stringify(migrate(flow),null,2));
  }
  const project=await loadProject(path);
  const {root,rows,plan,config}=project;
  if (action==='check') return console.log(config.origin,plan.steps.length,'steps',rows.length,'rows',plan.inputs.length,'inputs');
  if (action==='schedule') {
    check(process.platform==='win32','Platform','Export the task on the Windows computer that will run it');
    return save(join(root,'daily.xml'),taskXml(root,args[0]));
  }
  check(action==='run','Options','Choose init, check, run, migrate, schedule or history');
  await executeProject(project,args);
}

export * from './core.mjs';
export { readData, writeData, readRows, writeRows, writeWorkbook, collect } from './tools/data.mjs';
export { windowControl } from './tools/window.mjs';
export { generate } from './tools/workflow.mjs';
export { recovery } from './tools/checkpoint.mjs';
export { migrate } from './tools/plan.mjs';
export { prepareRows } from './tools/records.mjs';
export async function renderReport(stats) { return (await import('./tools/report.mjs')).report(stats); }

/** Queue a registered local task. The coordinator applies its existing approval policy. */
export const queueJob = id => jobCommand('run',id);
export const testJob = id => jobCommand('test',id);
export const activateJob = id => jobCommand('enable',id);
export const missedJobs = () => jobCommand('missed','all');

async function jobCommand(action,id) {
  if (typeof id!=='string' || !/^[a-z0-9][a-z0-9_-]{0,63}$/.test(id)) throw Error('Choose a job ID');
  const {execFile}=await import('node:child_process');
  const {promisify}=await import('node:util');
  const {stdout}=await promisify(execFile)(process.env.AUTOWEB_PYTHON || (process.platform==='win32'?'python':'python3'),
    ['-m','autoweb','jobs',action,id],{cwd:new URL('../',import.meta.url),windowsHide:true});
  return JSON.parse(stdout);
}

/** Expand a local recipe for review. No registration, browser or worker is started. */
export async function compileJob(job, values = {}) {
  const {execFile}=await import('node:child_process');
  const payload=JSON.stringify({job,values});
  if (Buffer.byteLength(payload)>1024**2) throw Error('Choose a recipe up to 1 MiB.');
  return new Promise((resolve,reject)=>{
    const child=execFile(process.env.AUTOWEB_PYTHON || (process.platform==='win32'?'python':'python3'),
      ['-m','autoweb','jobs','compile'],{cwd:new URL('../',import.meta.url),windowsHide:true,maxBuffer:4*1024**2},
      (error,stdout,stderr)=>{
        if(error) return reject(Error(stderr.trim() || 'Could not compile the job.'));
        try { resolve(JSON.parse(stdout)); } catch (e) { reject(e); }
      });
    child.stdin.on('error',reject);
    child.stdin.end(payload);
  });
}

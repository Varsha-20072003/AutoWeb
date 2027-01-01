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

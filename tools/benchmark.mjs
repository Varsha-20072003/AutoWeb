// Run once per revision with the same local browser, runtime and machine.
import {existsSync} from 'node:fs';
import {spawnSync} from 'node:child_process';
import {fixture} from '../tests/server.mjs';
import {Browser} from '../autoweb/index.mjs';

const median=a=>Number(a.sort((x,y)=>x-y)[Math.floor(a.length/2)].toFixed(2));
const startup=[], core=[], reads=[], workflow=[], launch=[];
for (let i=0;i<15;i++) {
  const start=performance.now();
  const probe=spawnSync(process.execPath,['--input-type=module','-e',"await import('./autoweb/index.mjs')"]);
  if (probe.status) throw Error(String(probe.stderr));
  startup.push(performance.now()-start);
  if (existsSync('autoweb/core.mjs')) {
    const coreStart=performance.now();
    const fast=spawnSync(process.execPath,['--input-type=module','-e',"await import('./autoweb/core.mjs')"]);
    if (fast.status) throw Error(String(fast.stderr));
    core.push(performance.now()-coreStart);
  }
}
const {server,url}=await fixture();
try {
  for (let i=0;i<3;i++) {
    const start=performance.now();
    const b=await Browser.launch({browser:process.env.AUTOWEB_BROWSER ?? (process.platform==='win32'?'edge':'chromium'),
      profile:null,headless:true,origins:[url]});
    launch.push(performance.now()-start);
    try {
      const page=await b.newPage();
      await page.goto(url);
      for (let j=0;j<7;j++) {
        const before=performance.now();
        for (let k=0;k<50;k++) await page.locator('#go').text();
        reads.push(performance.now()-before);
        const job=performance.now();
        await page.label('Name').fill('sample'+j);
        await page.locator('#box').check();
        await page.locator('#box').uncheck();
        await page.harvest();
        workflow.push(performance.now()-job);
      }
    } finally {await b.close();}
  }
} finally {server.close();}
console.log({node:process.version,coldImportMs:median(startup),coreImportMs:core.length ? median(core) : null,launchMs:median(launch),
  fiftyReadsMs:median(reads),formAndTableMs:median(workflow)});

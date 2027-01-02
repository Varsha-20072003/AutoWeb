import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {compileJob} from '../autoweb/index.mjs';

const recipe=JSON.parse(readFileSync(new URL('../examples/regional.recipe.json',import.meta.url)));

test('recipe expansion uses the shared contract and preserves literal names',async()=>{
  const job=await compileJob(recipe,{filename:'test.xlsx',minimum:2});
  assert.equal(job.version,2);
  assert.equal(job.steps[1].minimum,2);
  assert.equal(job.steps[3].name,'test.xlsx');
  assert.equal(job.steps[3].outputKey,'regional');
  assert.equal(job.enabled,undefined);
  assert.equal(recipe.version,3);
});

test('job recipe errors cannot become an activation',async()=>{
  await assert.rejects(compileJob(recipe,{filename:'../../other.xlsx'}),/file name/);
  await assert.rejects(compileJob({...recipe,enabled:true}),/runtime state/);
});

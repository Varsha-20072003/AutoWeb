import {Browser} from '../autoweb/core.mjs';

const [url,browser]=process.argv.slice(2);
const parsed=new URL(url);
if (parsed.protocol!=='http:' || parsed.hostname!=='127.0.0.1' || parsed.username || parsed.password)
  throw Error('Pass the loopback URL printed by node tests/server.mjs');
const {origin}=parsed;
const flow={version:2,url,strict:true,steps:[
  {action:'fill',css:'#name',variable:'person',approval:'edit'},
  {action:'click',css:'#go',approval:'save',expect:'Saved'},
  {action:'text',css:'#result',as:'status'},
  {action:'emit',fields:{Status:'status'}}
]};
const session=await Browser.launch({browser,profile:null,headless:true,origins:[origin],strict:true,
  approvals:{[origin]:['edit','save']}});
try {
  const result=await session.runWorkflow(flow,{inputs:{person:'Example'}});
  console.log(result.rows);
} finally {await session.close();}

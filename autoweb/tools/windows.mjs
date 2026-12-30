import {execFileSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {check} from '../engine/transport.mjs';

export function secret(action,name) {
  check(['set','read','delete'].includes(action) && typeof name==='string' &&
    /^[a-zA-Z][a-zA-Z0-9_-]{0,47}$/.test(name),'Options','Choose a simple AutoWeb secret name');
  check(process.platform==='win32','Platform','Protected storage requires Windows');
  const script=fileURLToPath(new URL('../jobs/desktop.py',import.meta.url));
  try {
    const result=execFileSync(process.env.AUTOWEB_PYTHON || 'python',['-I',script,action,name],{
      stdio:action==='read'?['ignore','pipe','ignore']:'inherit',encoding:'utf8',maxBuffer:16384});
    if (action==='read') return result;
  } catch { check(false,'Secret','Protected input unavailable. Check Windows policy and the current account'); }
}

const xml=s=>s.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
export function taskXml(directory,time,node=process.execPath,cli=fileURLToPath(new URL('../cli.mjs',import.meta.url))) {
  check(typeof time==='string' && /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(time),'Options','Use a daily time in HH:MM');
  for (const path of [directory,node,cli]) check(path && !/["%\r\n]/.test(path),'Options','Use literal file paths');
  const date=new Date();
  const today=[date.getFullYear(),String(date.getMonth()+1).padStart(2,'0'),String(date.getDate()).padStart(2,'0')].join('-');
  return '<?xml version="1.0" encoding="UTF-8"?>\n'+
    '<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">'+
    '<RegistrationInfo><Description>AutoWeb project · reviewed daily run</Description></RegistrationInfo>'+
    '<Triggers><CalendarTrigger><StartBoundary>'+today+'T'+time+':00</StartBoundary>'+
    '<ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay></CalendarTrigger></Triggers>'+
    '<Principals><Principal id="Author"><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>'+
    '<Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy><ExecutionTimeLimit>PT1H</ExecutionTimeLimit></Settings>'+
    '<Actions Context="Author"><Exec><Command>'+xml(node)+'</Command><Arguments>&quot;'+xml(cli)+
    '&quot; project run &quot;'+xml(directory)+'&quot; --scheduled</Arguments><WorkingDirectory>'+xml(directory)+
    '</WorkingDirectory></Exec></Actions></Task>\n';
}

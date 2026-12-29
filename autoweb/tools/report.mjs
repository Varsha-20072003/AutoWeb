// Only display allowlisted metrics. Never interpolate input values or exception messages.
export function report(stats) {
  const number=n=>Number.isSafeInteger(n) && n>=0 ? n : 0;
  const label=s=>typeof s==='string' && /^[a-zA-Z0-9-]{1,32}$/.test(s) ? s : 'unknown';
  const rows=(stats.timeline ?? []).slice(-500);
  const events=(stats.network ?? []).slice(-200);
  const table=(headers,lines)=>'<table><thead><tr>'+headers.map(h=>'<th>'+h+'</th>').join('')+
    '</tr></thead><tbody>'+lines.map(line=>'<tr>'+line.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
  return '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'+
    '<meta http-equiv="Content-Security-Policy" content="default-src \'none\';style-src \'unsafe-inline\'">'+
    '<title>AutoWeb · Run report</title><style>body{margin:4vw auto;padding:0 5vw;max-width:900px;font:16px system-ui;color:#163533}'+
    'header{background:#152d36;color:white;padding:24px;border-radius:14px}small{color:#baf877;font-weight:bold;letter-spacing:2px}'+
    'table{width:100%;border-collapse:collapse}th,td{padding:10px;text-align:left;border-bottom:1px solid #dce6e5}th{color:#157251}</style>'+
    '<header><small>AUTOWEB / LOCAL REPORT</small><h1>'+label(stats.status ?? 'complete')+'</h1>'+
    number(stats.total)+' steps · '+number(stats.ms)+' ms active · '+number(stats.failed)+' failures</header>'+
    '<h2>Recent steps</h2>'+table(['Step','Action','Outcome','Time (ms)'],rows.map(r=>[number(r.step),label(r.action),label(r.status),number(r.ms)]))+
    '<h2>Recent requests</h2>'+table(['Route','Method','Status','Time (ms)'],events.map(r=>[label(r.endpoint),label(r.method),number(r.status),number(r.ms)]))+'</html>';
}

import http from 'node:http';
import { readFileSync } from 'node:fs';
import { once } from 'node:events';
import { pathToFileURL } from 'node:url';

export async function fixture() {
  const server = http.createServer((req,res) => {
    const path = req.url.split('?')[0];
    if (path === '/redirect') {
      res.writeHead(302, {Location:'http://localhost:' + server.address().port + '/'});
      return res.end();
    }
    if (path === '/events') {
      res.writeHead(200,{'Content-Type':'text/event-stream','Cache-Control':'no-store'});
      res.write('data: ready\n\n');
      return;
    }
    if (path === '/delayed') return setTimeout(()=>res.end('done'),260);
    if (path === '/filtered') {
      res.setHeader('Content-Type','text/html');
      return res.end('<section id="grid" aria-busy="true"><table><tr><th>ID</th></tr>' +
        '<tr hidden><td>Archive</td></tr><tr><td id="record">Loading</td></tr></table></section>' +
        '<button id="more" hidden>Next</button><script>setTimeout(()=>{' +
        'record.textContent="0001";grid.removeAttribute("aria-busy")},300)</script>');
    }
    if (path === '/api') return res.end('ok');
    if (path === '/file') {
      res.setHeader('Content-Disposition', 'attachment; filename="file.txt"');
      return res.end('report');
    }
    if (!['/','/demo.html','/autoweb.js','/cancel.html'].includes(path)) { res.writeHead(404); return res.end(); }
    res.setHeader('content-type', path.endsWith('.js') ? 'text/javascript' : 'text/html');
    res.end(readFileSync(new URL('./site' + (path === '/' ? '/index.html' : path), import.meta.url)));
  });
  server.listen(0,'127.0.0.1');
  await once(server, 'listening');
  return { url:'http://127.0.0.1:' + server.address().port, server };
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  console.log((await fixture()).url);
}

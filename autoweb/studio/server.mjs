import http from 'node:http';
import { once } from 'node:events';
import { randomBytes } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { Session } from './session.mjs';

const assets = new Map([['/builder.js',['builder.js','text/javascript']],['/',['index.html','text/html']],['/studio.css',['studio.css','text/css']],
  ['/studio.js',['studio.js','text/javascript']]]);

async function listen(handler) {
  const server = http.createServer(handler);
  server.listen(0,'127.0.0.1');
  await once(server,'listening');
  const origin = 'http://127.0.0.1:' + server.address().port;
  return { server,origin };
}

export async function demo() {
  const {server, origin} = await listen((req,res) => {
    res.setHeader('Content-Type','text/html; charset=utf-8');
    res.end(`<!doctype html><title>Local inventory</title>
      <style>body{font:18px system-ui;background:#f8f9f5;color:#192930;margin:10vh auto;max-width:620px}
      input,button{font:inherit;padding:.6em;border:1px solid #ccc;border-radius:6px}button{background:#203831;color:white}
      article{padding:20px 0;border-bottom:1px solid #ccc}small{color:#356}</style>
      <small>AutoWeb · sample inventory</small><h1>Inventory search</h1>
      <input placeholder="Item name" id="item"><button id="search">Search</button>
      <section hidden><article>Desk lamp · 18 available</article><button id="detail">Show details</button></section>
      <p hidden>Warehouse 2 · Shelf A</p>
      <script>
      search.onclick=()=>setTimeout(()=>document.querySelector('section').hidden=false,250);
      detail.onclick=()=>document.querySelector('p').hidden=false;
      </script>`);
  });
  return {server, flow:{version:1,url:origin,steps:[
    {action:'fill',css:'#item',variable:'product'}, {action:'click',css:'#search'},
    {action:'wait',css:'article'}, {action:'text',css:'article'},
    {action:'click',css:'#detail'}, {action:'text',css:'p'}
  ]}};
}

export async function studio(browser, flow, options) {
  const session = new Session(browser, flow, options);
  const idle = options?.idleTimeout ?? 60*60*1000;
  let lastCommand=Date.now();
  let token = randomBytes(24).toString('hex');
  const {server,origin} = await listen(async (req,res) => {
    res.setHeader('Content-Security-Policy',"default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'");
    res.setHeader('Cache-Control','no-store');
    res.setHeader('Referrer-Policy','no-referrer');
    res.setHeader('X-Content-Type-Options','nosniff');
    const end = (status,obj) => {
      res.writeHead(status,{'Content-Type':'application/json'});
      res.end(JSON.stringify(obj));
    };
    try {
      if ('http://' + req.headers.host !== origin || req.headers.origin && req.headers.origin !== origin)
        return end(403,{});
      if (req.method === 'GET' && assets.has(req.url)) {
        const [file,type] = assets.get(req.url);
        res.setHeader('Content-Type',type+'; charset=utf-8');
        return res.end(await readFile(new URL(file,import.meta.url)));
      }
      if (!token || req.headers.authorization !== 'Bearer '+token) return end(403,{});
      if (req.method==='POST' && req.url==='/ping') {
        lastCommand=Date.now();
        return end(200,{ok:true});
      }
      if (req.method==='GET' && req.url==='/report') {
        lastCommand=Date.now();
        const {report}=await import('../tools/report.mjs');
        return end(200,{html:report({...session.stats(),status:session.status})});
      }
      if (req.method==='GET' && req.url === '/workflow') {
        lastCommand=Date.now();
        return end(200,session.exportFlow());
      }
      if (req.method==='GET' && req.url === '/state') {
        if (req.headers['x-autoweb-revision']===String(session.revision)) return end(200,{revision:session.revision});
        return end(200,session.state());
      }
      if (req.method==='GET' && req.url.startsWith('/image/')) {
        lastCommand=Date.now();
        return end(200,{data:session.images.get(Number(req.url.slice(7)))});
      }
      if (req.method !== 'POST' || req.url !== '/command' || req.headers['content-type'] !== 'application/json') return end(404,{});
      req.setEncoding('utf8');
      let body = '';
      for await (const part of req) {
        body += part;
        if (body.length > 512*1024) return end(413,{});
      }
      lastCommand=Date.now();
      if (!token) return end(403,{});
      const action=JSON.parse(body);
      await session.command(action);
      if (action.command==='stop') token=null;
      end(200,session.state());
      if (action.command==='stop' && options?.closeOnStop) server.close();
    } catch (e) { end(400,{error:e.code || 'Invalid request'}); }
  });
  const expiry=setInterval(()=>{
    if (session.status==='running') lastCommand=Date.now();
    if (Date.now()-lastCommand>=idle) {
      token=null;
      server.close();
    }
  }, Math.min(idle,30000));
  expiry.unref();
  server.once('close',()=>{
    clearInterval(expiry);
    token=null;
    if (session.status!=='stopped') session.command({command:'stop'}).catch(()=>{});
  });
  return {server,session,url:origin+'/#'+token};
}

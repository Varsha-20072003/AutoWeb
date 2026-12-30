"""Loopback Studio. The URL fragment is exchanged for a tab-local bearer token."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import threading

from ..sync_api import Browser
from . import desktop
from .model import ROOT, describe, encode, plan, require, web_url
from .store import regular
from .templates import templates


class Studio:
    def __init__(self, runner):
        self.runner = runner
        self.store = runner.store
        self.browser = self.page = None
        self.lock = threading.Lock()

    def dispatch(self, action, data):
        r, store = self.runner,self.store
        ident = data.get("id")
        if action=="init":
            return dict(**describe(),templates=templates(),capabilities=r.info)
        if action=="state":
            return dict(**store.state(),alert=r.alert,hotkey=r.hotkey,interactive=r.interactive,
                        tray=r.has_tray,recording=bool(r.recording),captures=len(r.captures))
        if action=="plan":
            return plan(data["job"])
        if action=="save":
            job = data["job"]
            require(not {"enabled","error"} & set(job),"Remove runtime fields.")
            with store.db() as db:
                prior = db.execute("SELECT spec FROM jobs WHERE id=?", (job["id"],)).fetchone()
                require(not prior or data.get("replace")==job["id"],"This ID exists. Choose a different ID.")
            return store.save(job,enabled=data.get("enabled") is True)
        if action=="versions":
            with store.db() as db:
                return [dict(saved=row["saved"],job=json.loads(row["spec"])) for row in db.execute(
                    "SELECT * FROM versions WHERE job=? ORDER BY saved DESC LIMIT 20",(ident,))]
        if action=="queue":
            rid = store.queue(ident)
            r.wake.set()
            return store.get(rid)["status"] if rid else "duplicate"
        if action=="enable":
            with store.db() as db:
                db.execute("UPDATE jobs SET enabled=? WHERE id=?",(data["enabled"] is True,ident))
            return True
        if action=="revoke":
            with store.db() as db:
                db.execute("DELETE FROM grants WHERE job=?",(ident,))
                db.execute("UPDATE runs SET status='review' WHERE job=? AND status='queued'",(ident,))
            return True
        if action=="prune":
            return store.prune(data["days"])
        if action=="retry":
            require(store.retry(ident), "A new attempt already exists.")
            r.wake.set()
            return True
        if action=="inspect":
            run = store.get(ident)
            job = json.loads(run["spec"])
            review = ""
            if run["status"]=="review" and run["source"] and any(s["op"] in ("sql","python") for s in job["steps"]):
                source = regular(run["source"])
                require(source.stat().st_size<=512*1024, "Choose a script under 512 KiB for Studio review.")
                import hashlib
                content = source.read_bytes()
                require(hashlib.sha256(content).hexdigest()==run["sha"], "File changed. Cancel and queue it again.")
                review = content.decode("utf-8-sig")
            with store.db() as db:
                timeline = [dict(r) for r in db.execute("SELECT * FROM timeline WHERE run=? ORDER BY step",(ident,))]
            return dict(run=run,job=job,review=review,timeline=timeline)
        if action=="cancel":
            run=store.get(ident)
            store.review(ident,"cancel",run["approval"])
            return True
        if action=="review":
            store.review(ident,data["decision"],data["token"])
            r.wake.set()
            return True
        if action in ("stop","exit","pause","resume","run"):
            r.command(action)
            if action=="stop" and self.browser:
                self.dispatch("record-cancel",{})
            return True
        if action=="startup":
            from .tray import startup
            return startup(data["enabled"] is True)
        if action=="folder":
            path = Path(store.get(ident)["output"]) if ident else store.root/"Inbox"
            require(os.name=="nt" and path.resolve().is_relative_to(store.root.resolve()), "Choose a local output folder.")
            os.startfile(path if path.is_dir() else path.parent)
            return True
        if action=="choose":
            require(os.name=="nt","Native pickers require Windows.")
            from .desktop import choose
            return choose(data["kind"])
        if action=="windows":
            return desktop.windows()
        if action=="arm":
            require(r.capture_key,"Ctrl+Alt+F8 is unavailable.")
            selected = next(w for w in desktop.windows() if w["hwnd"]==data["hwnd"])
            with r.lock:
                require(not r.worker,"Finish or stop the current run first.")
                r.captures = []
                r.recording = (selected,data["named"] is True)
                r.alert = "Capture active. Hover over a control and press Ctrl+Alt+F8."
            return True
        if action=="disarm":
            r.recording = None
            r.alert = ""
            if not r.captures:
                return []
            first = r.captures[0]
            return [dict(op="desktop",action="focus",app=first["app"],title=first["title"]),*r.captures]
        if action.startswith("record-"):
            with self.lock:
                if action=="record-open":
                    require(not self.browser and data["browser"] in ("edge","chrome","chromium"),"Choose a browser or close the active recorder.")
                    origin = web_url(data["url"])
                    browser = Browser(data["browser"],profile="jobs",origins=[origin]).start()
                    try:
                        self.page = browser.new_page()
                        self.page.goto(data["url"])
                        self.browser = browser
                    except Exception:
                        browser.close()
                        raise
                    return True
                require(self.browser,"Open a browser first.")
                if action=="record-start":
                    self.page.record(extended=True)
                    return True
                if action in ("record-cancel","record-stop"):
                    try:
                        return self.page.stop() if action=="record-stop" else None
                    finally:
                        browser,self.browser = self.browser,None
                        browser.close()
        raise ValueError("Unknown action.")


def studio(runner,token):
    app = Studio(runner)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*_):
            pass

        def setup(self):
            super().setup()
            self.connection.settimeout(10)

        def send(self,code,content,kind="application/json"):
            self.send_response(code)
            self.send_header("Content-Type",kind+"; charset=utf-8")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Security-Policy","default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'none'")
            self.send_header("Referrer-Policy","no-referrer")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Length",str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def do_GET(self):
            assets = {"/":("index.html","text/html"),"/app.js":("app.js","text/javascript"),"/app.css":("app.css","text/css")}
            if self.headers.get("Host")!=address or self.path not in assets:
                return self.send(404,b"{}")
            name,kind = assets[self.path]
            self.send(200,(ROOT/"autoweb"/"dashboard"/name).read_bytes(),kind)

        def do_POST(self):
            if (self.headers.get("Host")!=address or self.headers.get("Origin")!="http://"+address
                or self.headers.get("Content-Type")!="application/json" or self.path!="/api"
                or not secrets.compare_digest(self.headers.get("Authorization","").encode(),("Bearer "+token).encode())):
                return self.send(403,b'{"error":"Reopen Studio from the runner."}')
            try:
                size = int(self.headers.get("Content-Length","0"))
                require(0<size<=1024**2,"Job too large.")
                request = json.loads(self.rfile.read(size))
                response = encode(dict(data=app.dispatch(request["action"],request))).encode()
            except ValueError as exc:
                return self.send(400,encode(dict(error=str(exc)[:250])).encode())
            except Exception:
                return self.send(400,b'{"error":"Check the configuration, browser, file paths and permissions."}')
            self.send(200,response)

    server = ThreadingHTTPServer(("127.0.0.1",0),Handler)
    address = "127.0.0.1:"+str(server.server_port)
    server.app = app
    return server

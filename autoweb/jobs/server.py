"""Loopback Studio. The URL fragment is exchanged for a tab-local bearer token."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import threading

from ..sync_api import Browser
from . import desktop, console
from .model import ROOT, describe, encode, plan, require, web_url
from .store import regular
from .templates import templates
from .library import Library, guidance


class Studio:
    def __init__(self, runner):
        self.runner = runner
        self.store = runner.store
        self.library = Library(self.store)
        self.browser = self.page = None
        self.browser_name = None
        self.started = False
        self.lock = threading.Lock()
        runner.cancel_recorder = self.cancel_recorder
        from .copilot import Assistant
        if not runner.copilot:
            runner.copilot = Assistant(runner)

    def cancel_recorder(self):
        with self.lock:
            self.close_recorder()

    def dispatch(self, action, data):
        r, store = self.runner,self.store
        ident = data.get("id")
        if action=="readiness":
            from .health import checks, probe
            return probe(r,data["browser"],data["mode"]) if "browser" in data else checks(r)
        if action=="compile":
            from .recipe import materialize
            return materialize(data["job"],data.get("values"))
        if action=="console":
            return console.dispatch(self,data)
        if action=="library":
            return self.library.dispatch(data)
        if action=="copilot":
            return r.copilot.dispatch(data)
        if action=="cancelRun":
            r.cancel(ident)
            return True
        if action=="capacity":
            from .capacity import capacity
            with r.lock:
                r.limits = store.setting("capacity",capacity(data["limits"]))
                r.wake.set()
                return r.limits
        if action=="init":
            return dict(**describe(),templates=templates(),capabilities=r.info)
        if action=="state":
            with store.poll_connection():
                return dict(**store.state(),**console.status(r),library=self.library.state(),capacity=r.limits,copilot=r.copilot.status(),alert=r.alert,hotkey=r.hotkey,interactive=r.interactive,
                        tray=r.has_tray,recording=bool(r.recording),captures=len(r.captures),
                        recorderBrowser=self.browser_name,recorderStarted=self.started)
        if action=="plan":
            return plan(data["job"])
        if action=="save":
            job = data["job"]
            require(not {"enabled","error"} & set(job),"Remove runtime fields.")
            replace = data.get("replace")==job["id"]
            revision = data.get("revision") if replace else None
            require(not replace or revision, "Reopen the task before saving your edits.")
            return store.save(job,enabled=data.get("enabled") is True,create_only=not replace,revision=revision)
        if action=="versions":
            with store.db() as db:
                return [dict(saved=row["saved"],job=json.loads(row["spec"])) for row in db.execute(
                    "SELECT * FROM versions WHERE job=? ORDER BY saved DESC LIMIT 20",(ident,))]
        if action=="queue":
            rid = store.queue(ident)
            r.wake.set()
            return store.get(rid)["status"] if rid else "duplicate"
        if action=="enable":
            store.enable(ident, data["enabled"] is True)
            return True
        if action=="revoke":
            with store.db() as db:
                db.execute("DELETE FROM grants WHERE job=?",(ident,))
                db.execute("DELETE FROM step_grants WHERE job=?",(ident,))
                db.execute("DELETE FROM routes WHERE job=?",(ident,))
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
            if any(s["op"]=="sql" for s in job["steps"]):
                run["sqlDate"] = store.sql_date(run).isoformat()
            if run["status"]=="review" and run["source"] and any(s["op"] in ("sql","python") for s in job["steps"]):
                source = regular(run["source"])
                require(source.stat().st_size<=512*1024, "Choose a script under 512 KiB for Studio review.")
                import hashlib
                content = source.read_bytes()
                require(hashlib.sha256(content).hexdigest()==run["sha"], "File changed. Cancel and queue it again.")
                review = content.decode("utf-8-sig")
            with store.db() as db:
                run["files"]=[dict(x) for x in db.execute("SELECT name,path FROM named_files WHERE run=?",(ident,))]
                totals = db.execute("SELECT counts FROM totals WHERE run=?",(ident,)).fetchone()
                run["counts"] = json.loads(totals[0]) if totals else {}
                run["checkpoints"]=[dict(step=item["step"],**json.loads(item["data"])) for item in db.execute("SELECT * FROM checkpoints WHERE run=?",(ident,))]
                timeline = [dict(r) for r in db.execute("SELECT * FROM timeline WHERE run=? ORDER BY step",(ident,))]
            run["guidance"] = guidance(run,job)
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
            handles=data.get("windows",[data.get("hwnd")])
            require(isinstance(handles,list) and 1<=len(handles)<=8 and all(type(x) is int for x in handles)
                    and len(set(handles))==len(handles),"Choose one to eight distinct windows.")
            available=desktop.windows()
            selected=[w for w in available if w["hwnd"] in handles]
            require(len(selected)==len(handles) and all(len(desktop.match(available,w))==1 for w in selected),
                    "Each window needs a unique title in its app. Refresh and choose again.")
            with r.lock:
                require(not r.worker and not r.recording and not r.browser_recording and not r.copilot.live,
                        "Finish the current run, recording or live chat session first.")
                r.captures = []
                r.recording = (selected,data["named"] is True)
                r.alert = "Capture active. Hover over a control and press Ctrl+Alt+F8."
            return True
        if action=="disarm":
            with r.lock:
                require(r.recording, "Choose a window and start capture first.")
                require(not r.capturing.locked(), "Finishing the last capture. Try again in a moment.")
                captures = r.captures
                r.recording, r.captures, r.alert = None, [], ""
            if not captures:
                return []
            return desktop.sequence(captures)
        if action.startswith("record-"):
            with self.lock:
                if action=="record-open":
                    require(data["browser"] in ("edge","chrome","chromium"), "Choose a browser.")
                    origin = web_url(data["url"])
                    with r.lock:
                        require(not r.worker and not r.recording and not r.browser_recording and not r.copilot.live,
                                "Finish the current run, recording or live chat session first.")
                        r.browser_recording = True
                    try:
                        self.browser = Browser(data["browser"],profile="jobs",origins=[origin]).start()
                        self.page = self.browser.new_page()
                        self.page.goto(data["url"])
                        self.browser_name = data["browser"]
                    except Exception:
                        self.close_recorder()
                        raise
                    return True
                require(self.browser,"Open a browser first.")
                if action=="record-start":
                    require(not self.started, "Recording is already active.")
                    self.page.record(extended=True)
                    self.started = True
                    return True
                if action=="record-stop":
                    require(self.started, "Start recording before finishing.")
                    try:
                        return self.page.stop()
                    finally:
                        self.close_recorder()
                if action=="record-cancel":
                    self.close_recorder()
                    return True
        raise ValueError("Unknown action.")

    def close_recorder(self):
        try:
            if self.browser:
                self.browser.close()
        finally:
            self.browser = self.page = self.browser_name = None
            self.started = False
            with self.runner.lock:
                self.runner.browser_recording = False
                self.runner.wake.set()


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
            assets = {"/assistant.js":("assistant.js","text/javascript"),"/everyday.js":("everyday.js","text/javascript"),"/":("index.html","text/html"),"/app.js":("app.js","text/javascript"),"/app.css":("app.css","text/css")}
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
            except FileNotFoundError:
                return self.send(400,b'{"error":"File or folder missing. Check the saved path and local workspace."}')
            except PermissionError:
                return self.send(400,b'{"error":"Access denied. Check file permissions and close other programs using the file."}')
            except ValueError as exc:
                return self.send(400,encode(dict(error=str(exc)[:250])).encode())
            except Exception:
                return self.send(400,b'{"error":"Check the configuration, browser, file paths and permissions."}')
            self.send(200,response)

    server = ThreadingHTTPServer(("127.0.0.1",0),Handler)
    address = "127.0.0.1:"+str(server.server_port)
    server.app = app
    return server

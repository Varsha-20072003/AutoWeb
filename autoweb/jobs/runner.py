"""One coordinator and bounded disposable workers per workspace."""
import argparse
from contextlib import contextmanager
import json
import os
import secrets
import shutil
import signal
from pathlib import Path
import subprocess
import sys
import threading
import time
import webbrowser

from .model import ROOT, describe, plan, require
from .store import Store
from .capacity import capacity, resources
from . import desktop, laptop


def capabilities():
    try:
        from .tray import startup
        login = startup()
    except OSError:
        login = None
    node = shutil.which("node")
    browsers = {}
    try:
        result = subprocess.run([node,"--input-type=module","-e",
            "import {detect} from './autoweb/engine/detect.mjs';"
            "console.log(JSON.stringify({version:process.versions.node,browsers:Object.entries(detect()).filter(([,v])=>v).map(([k])=>k)}))"],
            cwd=ROOT,timeout=10,capture_output=True,text=True,check=True,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0) if node else None
        probe = json.loads(result.stdout) if result else {}
        browsers = probe.get("browsers",[])
        version = probe.get("version","")
    except (OSError,subprocess.SubprocessError,ValueError):
        version = ""
    return dict(python=sys.version.split()[0],node=version,browsers=list(browsers),windows=os.name=="nt",startup=login)


@contextmanager
def instance(root):
    with (root/"runner.lock").open("a+b") as file:
        file.seek(0)
        try:
            if os.name=="nt":
                import msvcrt
                msvcrt.locking(file.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(file,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:
            yield False
        else:
            yield True


class Worker:
    def __init__(self,store,rid):
        self.rid = rid
        self.deadline = time.monotonic()+json.loads(store.get(rid)["spec"]).get("timeout",3600)
        self.group = None
        self.keep_apps = any(s.get("action")=="launch" for s in json.loads(store.get(rid)["spec"])["steps"])
        self.proc = subprocess.Popen([sys.executable,"-m","autoweb.jobs.actions",rid],cwd=ROOT,
            env={**os.environ,"AUTOWEB_HOME":str(store.root)},stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=os.name!="nt",
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0)
        try:
            if os.name=="nt":
                # Keep all worker children in a kill-on-close Windows job. The child
                # waits for GO before it can launch any script or browser.
                import ctypes as c
                kernel = desktop.kernel
                kernel.CreateJobObjectW.restype = c.c_void_p
                self.group = c.c_void_p(kernel.CreateJobObjectW(None,None))
                limits = c.create_string_buffer(144 if c.sizeof(c.c_void_p)==8 else 112)
                c.c_uint32.from_buffer(limits,16).value = 0x2000
                require(self.group and kernel.SetInformationJobObject(self.group,9,limits,c.sizeof(limits))
                        and kernel.AssignProcessToJobObject(self.group,c.c_void_p(int(self.proc._handle))),
                        "Windows could not supervise this worker. Check policy.")
            self.proc.stdin.write(b"GO\n")
            self.proc.stdin.close()
        except BaseException:
            self.close()
            raise

    def close(self, success=False):
        if self.group:
            if success and self.keep_apps:
                import ctypes as c
                limits = c.create_string_buffer(144 if c.sizeof(c.c_void_p)==8 else 112)
                desktop.kernel.SetInformationJobObject(self.group,9,limits,c.sizeof(limits))
            desktop.kernel.CloseHandle(self.group)
            self.group = None
        if os.name!="nt":
            try:
                os.killpg(self.proc.pid,signal.SIGKILL)
            except ProcessLookupError:
                pass
        if self.proc.poll() is None:
            self.proc.kill()
        self.proc.wait(timeout=5)


class Runner:
    def __init__(self,store):
        self.store = store
        self.closing = threading.Event()
        self.wake = threading.Event()
        self.lock = threading.RLock()
        self.workers = {}
        self.copilot = None
        self.limits = capacity(store.setting("capacity"))
        self.browser_recording = False
        self.cancel_recorder = None
        self.hotkey = self.capture_key = self.has_tray = False
        self.url = ""
        self.info = capabilities()
        self.tray_ready = threading.Event()
        self.recording = None
        self.captures = []
        self.capturing = threading.Lock()
        self.alert = ""
        self.interactive = True
        self.budget = laptop.Budget()
        self.next_backup=0

    def command(self,cmd):
        if cmd=="open":
            threading.Thread(target=webbrowser.open,args=(self.url,),daemon=True).start()
            return
        if cmd=="capture":
            # UI Automation can block on an unresponsive app. Keep the tray
            # message loop available for emergency stop. Never queue stale points.
            target = self.recording
            if target and self.capturing.acquire(blocking=False):
                def capture():
                    try:
                        step = desktop.capture(*target)
                        with self.lock:
                            if target is self.recording:
                                require(len(self.captures)<66,"Capture limit reached.")
                                self.captures.append(step)
                                self.alert = f"Recorded {len(self.captures)} desktop actions."
                    except Exception:
                        with self.lock:
                            if target is self.recording:
                                self.alert = "Nothing recorded. Check focus or choose a unique, clickable control."
                    finally:
                        self.capturing.release()
                threading.Thread(target=capture,daemon=True).start()
            return
        with self.lock:
            if cmd in ("pause","stop"):
                self.store.setting("paused",True)
            if cmd=="resume":
                self.store.setting("paused",False)
            if cmd in ("stop","exit"):
                self.recording, self.captures, self.alert = None, [], ""
                if self.copilot:
                    self.copilot.stop()
                for rid in list(self.workers):
                    self.end_worker(rid, "Stopped. Check effects before resolving.")
            if cmd=="exit":
                self.closing.set()
            self.wake.set()
        if cmd=="stop" and self.browser_recording and self.cancel_recorder:
            self.cancel_recorder()

    @property
    def worker(self):
        return next(iter(self.workers.values()), None)

    def end_worker(self, rid, error=""):
        worker = self.workers.pop(rid)
        worker.close(success=not error and self.store.get(rid)["status"]=="done")
        self.store.finish(rid,"uncertain",error or "The worker exited unexpectedly. Check effects.")

    def cancel(self, rid):
        with self.lock:
            if rid in self.workers:
                self.end_worker(rid, "Stopped. Check effects before resolving.")
            else:
                with self.store.db() as db:
                    db.execute("""UPDATE runs SET status='cancelled',finished=?
                                  WHERE id=? AND status IN ('queued','review')""", (time.time(),rid))
            self.wake.set()

    def step(self):
        with self.lock:
            self.interactive = os.name!="nt" or desktop.unlocked()
            for rid, worker in list(self.workers.items()):
                if worker.proc.poll() is not None:
                    self.end_worker(rid)
                elif time.monotonic()>=worker.deadline:
                    self.end_worker(rid, "Timed out. Check the application before repeating.")
                elif not self.interactive and worker.ui_task:
                    self.end_worker(rid, "Desktop locked. Check effects before repeating.")
            if self.closing.is_set() or self.store.setting("paused") or self.recording or self.browser_recording:
                return
            cap=self.budget.sample(self.store,self.limits["workers"])
            if not self.budget.space:
                return
            while len(self.workers) < cap:
                rid = self.store.claim(interactive=self.interactive, limits=self.limits,
                                       desktop_available=not (self.copilot and self.copilot.live))
                if not rid:
                    break
                job = json.loads(self.store.get(rid)["spec"])
                keys = resources(job)
                if os.name=="nt" and not self.hotkey and "desktop" in keys:
                    self.store.finish(rid,"failed","Emergency hotkey unavailable. Close conflicting apps and restart.")
                    continue
                try:
                    worker = Worker(self.store,rid)
                    worker.desktop = "desktop" in keys
                    worker.ui_task = bool(keys & {"desktop", "sql", "websites"}) and (not laptop.silent_locked(job) or (self.store.get(rid)["event"] or "").startswith("trial/"))
                    self.workers[rid] = worker
                except Exception:
                    self.store.finish(rid,"uncertain","Worker unavailable. Check permissions and run history.")

    def loop(self, *, recover=True):
        if recover:
            self.store.recover()
        # One coordinator thread, one SQLite schema cache. Each database call
        # still commits separately. Scanners and workers own separate connections.
        with self.store.poll_connection():
            self._coordinate()

    def _coordinate(self):
        scanner = readiness = None
        tick = 0
        def check_sites():
            with self.store.poll_connection():
                check_ready()

        def check_ready():
            try:
                if not self.store.setting("paused"):
                    laptop.scan(self.store,closing=self.closing)
                    if self.copilot and not self.closing.is_set():
                        from .feedback import poll
                        poll(self.copilot)
            except Exception:
                self.alert = "Could not check site or chat readiness. Review Activity and Connections."

        def scan():
            try:
                self.store.tick()
                if time.monotonic()>=self.next_backup:
                    self.next_backup=time.monotonic()+3600
                    if laptop.preferences(self.store)["backup"]:
                        from .vault import save
                        save(self.store,automatic=True)
            except Exception:
                self.alert = "Could not scan all jobs. Check the inbox and workspace permissions."
        try:
            while not self.closing.is_set():
                try:
                    refresh = self.wake.is_set()
                    self.wake.clear()
                    if time.monotonic()>=tick or refresh:
                        # A slow VPN or private chat must not block local schedules.
                        if not scanner or not scanner.is_alive():
                            scanner = threading.Thread(target=scan,daemon=True)
                            scanner.start()
                        if not readiness or not readiness.is_alive():
                            readiness=threading.Thread(target=check_sites,daemon=True)
                            readiness.start()
                        tick = time.monotonic()+4
                    self.step()
                except Exception as error:
                    self.alert = f"{type(error).__name__} while checking jobs. Inspect permissions and storage."
                self.wake.wait(.25 if self.worker else 1)
        finally:
            self.command("exit")
            if scanner:
                scanner.join(5)
            if readiness:
                readiness.join(5)


def start(store, background=False):
    from .server import studio
    marker = store.root/"session.json"
    with instance(store.root) as active:
        if not active:
            for _ in range(50):
                try:
                    session = json.loads(marker.read_text())
                    port,token = session["port"],session["token"]
                    require(type(port) is int and token.isalnum(),"Invalid local session.")
                    if not background:
                        webbrowser.open(f"http://127.0.0.1:{port}/#{token}")
                    return
                except (OSError,ValueError):
                    time.sleep(.1)
            raise RuntimeError("AutoWeb is already running. Open Studio from the tray.")
        marker.unlink(missing_ok=True)
        store.recover()
        runner = Runner(store)
        token = secrets.token_hex(24)
        server = studio(runner,token)
        port = server.server_address[1]
        runner.url = f"http://127.0.0.1:{port}/#{token}"
        with os.fdopen(os.open(marker,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"w") as stream:
            json.dump(dict(port=port,token=token),stream)
        thread = threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        if os.name=="nt":
            from .tray import tray
            def session_tray():
                try:
                    tray(runner)
                except Exception:
                    runner.alert = "System tray unavailable. Use Studio to manage the queue and exit."
                finally:
                    runner.tray_ready.set()
            threading.Thread(target=session_tray,daemon=True).start()
            runner.tray_ready.wait(2)
        try:
            if not background:
                print("AutoWeb Studio (private link)",runner.url,flush=True)
                runner.command("open")
            runner.loop(recover=False)
        finally:
            runner.command("exit")
            marker.unlink(missing_ok=True)
            server.shutdown()
            server.server_close()
            server.app.cancel_recorder()


def main(args):
    if args[0]=="describe":
        print(json.dumps(describe(),indent=2))
        return
    if args[0]=="doctor":
        print(json.dumps(capabilities(),indent=2))
        return
    if args[:2]==["jobs","compile"]:
        from .recipe import materialize
        payload=sys.stdin.buffer.read(1024**2+1)
        require(len(payload)<=1024**2,"Choose a recipe up to 1 MiB.")
        request=json.loads(payload)
        print(json.dumps(materialize(request["job"],request.get("values"))))
        return
    store = Store()
    if args[0]=="start":
        if os.name=="nt" and "--tray" in args:
            # Keep the same Python interpreter and environment when detaching the BAT.
            child = subprocess.Popen([sys.executable,"-m","autoweb",*(v for v in args if v!="--tray")],
                cwd=ROOT,creationflags=subprocess.CREATE_NO_WINDOW,stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                require(child.wait(1)==0,"Cannot start the runner. Use python -m autoweb start for diagnostics.")
            except subprocess.TimeoutExpired:
                pass
            return
        return start(store,"--background" in args)
    cli = argparse.ArgumentParser(prog="autoweb jobs")
    cli.add_argument("action",choices=["list","history","run","test","missed","check","import","export","enable","disable","template"])
    cli.add_argument("item",nargs="?")
    cli.add_argument("--json",action="store_true")
    ns = cli.parse_args(args[1:])
    item = ns.item
    if ns.action in ("list","history"):
        data = store.state()["jobs" if ns.action=="list" else "runs"]
        if ns.action=="list":
            data = [dict(id=j["id"],name=j["name"],enabled=j["enabled"],trigger=j["trigger"]["kind"]) for j in data]
    elif ns.action=="missed":
        data=store.state()["occurrences"]
    elif not item:
        cli.error("Choose a job ID or definition file.")
    elif ns.action=="template":
        from .templates import templates
        data = next((j for j in templates() if j["id"]==item),None)
        require(data,"Choose a template from Studio.")
    elif ns.action=="import":
        data = store.save(json.loads(Path(item).read_text(encoding="utf-8-sig")),enabled=False,create_only=True)
    elif ns.action=="check":
        data = plan(json.loads(Path(item).read_text(encoding="utf-8-sig")) if item.endswith(".json") else store.job(item))
    elif ns.action=="export":
        data = store.job(item)
    elif ns.action in ("enable","disable"):
        data = store.enable(item, ns.action=="enable")
    else:
        rid = store.queue(item,trial=ns.action=="test")
        require(rid,"This input or run has already been queued. Check Activity.")
        data = dict(id=rid,status=store.get(rid)["status"],next="Start AutoWeb to process the queue.")
    print(json.dumps(data,indent=2))

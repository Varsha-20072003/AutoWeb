"""Session-bound requests for local tasks. Text is data, never executable code."""
import argparse
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import threading
import time

from . import chat, desktop, returns, designer
from .model import VERSION, encode, fingerprint, home, integer, require
from .store import Store, digest, regular

PROTOCOL = "autoweb/1"
DOC = "AutoWeb-Copilot-Instructions.md"
ALIAS = r"[a-z][a-z0-9_-]{0,47}"
# Exclude indirect inputs, uploads, scripting, desktop writes and arbitrary recorded actions.
LOCAL = {"sample","read","stream","validate","clean","filter","sort","map","calculate","group",
         "export","split","if_rows","otherwise","end_if","guard","handoff","lookup","sql","delay","copy"}
ACTIVE = {"waiting","queued","review","running","sending","connecting"}
LANGUAGE = "Use one exact JSON object, with no extra fields, prose, code blocks or attachments."


def unique(pairs):
    obj = dict(pairs)
    require(len(obj)==len(pairs), "Duplicate JSON field.")
    return obj


def decode(raw):
    require(isinstance(raw,str) and 0<len(raw)<=16384,LANGUAGE)
    try:
        value = json.loads(raw,object_pairs_hook=unique,parse_constant=lambda _:None)
        require(isinstance(value,dict),LANGUAGE)
        return value
    except (ValueError,RecursionError):
        raise ValueError(LANGUAGE) from None


def workflow(alias, source="", column="", name=""):
    if column:
        return [dict(operation="read_file",source=source),
                dict(operation="validate",required=[column]),
                dict(operation="run_sql",template=alias),
                dict(operation="reconcile"), dict(operation="export_excel",name=name)]
    return [dict(operation="run_job",job=alias)]


def envelope(request, number, steps=None):
    return dict(protocol=PROTOCOL,request=request,round=number,action="execute" if steps else "finish",
                steps=steps or [])


def instruction(state):
    text = (Path(__file__).resolve().parents[2]/"docs"/DOC).read_text(encoding="utf-8")
    examples = [encode(envelope(state["request"],1,steps)) for steps in state["tasks"].values()]
    return (text + "\n## This request\n\n" + state["request"] + "\n\nMaximum rounds  " +
            str(state["maximum"]) + "\n\nChoose one of these exact workflows per response. "
            "Change only the round number after a receipt.\n\n" + "\n\n".join(examples) +
            "\n\nFinish example\n\n" + encode(envelope(state["request"],1)) + "\n")


def register(store, alias, ident, source="", columns=None, maximum=100):
    require(isinstance(alias,str) and re.fullmatch(ALIAS,alias),"Choose a short public task alias.")
    job = store.job(ident)
    require(job["trigger"]["kind"]=="manual" and all(s["op"] in LOCAL for s in job["steps"]),
            "Choose a manual, local report or reviewed SELECT. Other actions require a separate local review.")
    sha = digest(job["source"]) if job.get("source") else ""
    for step in job["steps"]:
        if step["op"]=="sql":
            from tools.sql_script import parse_script
            path = regular(job["source"])
            require(not step.get("create") and path.stat().st_size<=524288
                    and all(s["kind"]=="select" for s in parse_script(path.read_text(encoding="utf-8-sig")))
                    and digest(path)==sha, "Only reviewed SELECT scripts can be registered.")
    step = job["steps"][0]
    if step["op"]=="lookup":
        require(isinstance(source,str) and re.fullmatch(ALIAS+r"/[a-zA-Z0-9_-]{1,64}\.csv",source),
                "Assign a public input alias such as reports/x.csv.")
        steps = workflow(alias,source,step.get("key","account_number"),step["name"])
        if step.get("parallel",1)>1:
            steps[2]["parallel"] = step["parallel"]
    else:
        require(not source, "Input aliases apply only to a lookup.")
        steps = workflow(alias)
    return dict(id=ident, revision=fingerprint(job), sha=sha, version=VERSION, steps=steps,
                sharing=returns.permission(job,columns,maximum))


def catalog(store):
    return store.setting("copilotCatalog") or {}


def checked(store, entry):
    job = store.job(entry["id"])
    require(entry["version"]==VERSION and entry["revision"]==fingerprint(job),
            "The registered task or release changed. Review and register it again.")
    return job


class Assistant:
    """All local state transitions run under Runner.lock. Never hold it during UI Automation."""
    def __init__(self,runner):
        self.r = runner
        self.store = runner.store
        self.state = dict(phase="idle")
        self.bindings = {}
        self.cancelled = threading.Event()
        self.thread = None
        self.inflight = False
        self.relay=False
        with self.store.db() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS conversations(
                       request TEXT PRIMARY KEY, updated REAL, state TEXT)""")
            for row in db.execute("SELECT request,state FROM conversations ORDER BY updated DESC LIMIT 1"):
                old = json.loads(row["state"])
                if old["phase"] in ACTIVE:
                    old["phase"] = "uncertain" if old["phase"]=="sending" else "interrupted"
                    old["message"] = "Check run history and chat before starting again. Nothing was replayed."
                    db.execute("UPDATE conversations SET state=? WHERE request=?", (encode(old),row["request"]))
            last = db.execute("SELECT state FROM conversations ORDER BY updated DESC LIMIT 1").fetchone()
            if last:
                self.state = json.loads(last[0])

    def save(self, **changes):
        self.state.update(changes)
        with self.store.db() as db:
            db.execute("INSERT OR REPLACE INTO conversations VALUES (?,?,?)",
                       (self.state["request"],time.time(),encode(self.state)))
        return self.state

    @property
    def live(self):
        return self.relay or self.state["phase"] in ACTIVE and self.state["connector"]!="manual"

    def status(self):
        with self.r.lock:
            if self.state["phase"] in ("queued","review","running"):
                self.progress()
            entries = catalog(self.store)
            configs = [self.store.setting("chat-"+k) for k in ("teams","web")]
            return dict(self.state, catalog={k:v["id"] for k,v in entries.items()},
                        sharing={k:v["sharing"] for k,v in entries.items() if v.get("sharing")},
                        tested=[c["connector"] for c in configs if c and verified(self.store,c)],
                        fileTested=bool(configs[1] and verified(self.store,configs[1],file=True)),
                        configured=[k for k in ("teams","web") if self.store.setting("chat-"+k)],
                        proposals=designer.pending(self.store),
                        instructions=designer.guide(self.store,self.state["request"]) if self.state.get("design")
                        else instruction(self.state) if self.state.get("tasks") else "")

    def stop(self):
        with self.r.lock:
            self.cancelled.set()
            if self.state["phase"] in ACTIVE:
                if self.state.get("rid"):
                    self.r.cancel(self.state["rid"])
                uncertain = self.state["phase"]=="sending"
                self.save(phase="uncertain" if uncertain else "stopped",
                          message="Check the chat receipt and run history before another request.")

    def start(self, options):
        with self.r.lock:
            require(not self.relay and self.state["phase"] not in ACTIVE and not (self.thread and self.thread.is_alive()),
                    "Stop the current session and wait for its connector to close.")
            require(not self.store.setting("paused") and not self.r.recording and not self.r.browser_recording,
                    "Resume the runner and finish recording first.")
            connector = options.get("connector","manual")
            maximum = options.get("maximum",5)
            workspace = options.get("workspace","default")
            require(connector in ("teams","web","manual") and integer(maximum,1,5)
                    and re.fullmatch(ALIAS,workspace), "Choose a workspace, a connector and 1–5 rounds.")
            if options.get("op")=="design":
                require(connector in ("teams","manual"),"Choose Teams or manual import for drafts.")
                config=self.store.setting("chat-teams")
                if connector=="teams":
                    require(config and verified(self.store,config) and not any(w.desktop for w in self.r.workers.values()),
                            "Verify the selected private Teams chat and finish desktop jobs first.")
                request=designer.begin(self.store,options.get("aliases",[]),options.get("repair"),
                                       options.get("terms",""),options.get("remember",False))
                self.cancelled=threading.Event()
                self.state=dict(request=request,design=True,workspace=workspace,connector=connector,maximum=1,
                    round=1,tasks={},files=[],used=[],receipts=[],summary=False,packet="",rid="",
                    phase="connecting" if connector=="teams" else "waiting",message="Waiting for a proposal. No execution.")
                self.save()
                if connector=="teams":
                    self.thread=threading.Thread(target=self.listen,args=(config,self.cancelled),daemon=True)
                    self.thread.start()
                return self.status()
            aliases = options.get("tasks")
            entries = catalog(self.store)
            require(isinstance(aliases,list) and 1<=len(aliases)<=20 and len(set(aliases))==len(aliases)
                    and all(k in entries for k in aliases), "Select the tasks allowed for this request.")
            require(len({entries[k]["id"] for k in aliases})==len(aliases),
                    "Choose a task only once, even if it has several aliases.")
            self.bindings = {k:entries[k] for k in aliases}
            files = options.get("files") or []
            require(isinstance(files,list) and all(k in aliases and entries[k].get("sharing") for k in files),
                    "Register each file return and its permitted columns locally first.")
            summary = options.get("summary") is True
            tasks = {}
            for alias, entry in self.bindings.items():
                checked(self.store,entry)
                tasks[alias] = entry["steps"]+[dict(operation="return_result",
                                                format="approved_csv" if alias in files else "approved_summary" if summary else "local_only")]
            auto = connector!="manual"
            config = self.store.setting("chat-"+connector) if auto else None
            require(not auto or not any(w.desktop for w in self.r.workers.values()),
                    "Wait for desktop automation to finish.")
            require(not auto or (config and summary),
                    "Configure a private connector and allow summary return, or choose manual handoff.")
            require(not files or (connector=="web" and verified(self.store,config,file=True)),
                    "File return requires a verified web attachment pilot.")
            require(not auto or verified(self.store,config),
                    "Verify a synthetic return using copilot check --verify-return before enabling this conversation.")
            self.cancelled = threading.Event()
            request = secrets.token_hex(10)
            self.state = dict(request=request,workspace=workspace,connector=connector,maximum=maximum,
                              round=1, tasks=tasks,files=files,used=[],receipts=[],summary=summary,packet="",rid="",
                              phase="connecting" if auto else "waiting",
                              message="Verifying synthetic messages." if auto else "Waiting for a complete response.")
            self.save()
            if auto:
                self.thread = threading.Thread(target=self.listen,args=(config,self.cancelled),daemon=True)
                self.thread.start()
            return self.status()

    def accept(self,raw, *, automatic=False):
        obj = decode(raw)
        with self.r.lock:
            s = self.state
            require(s["phase"]=="waiting" and not self.cancelled.is_set() and not self.store.setting("paused")
                    and (s["connector"]!="manual")==automatic,
                    "This session is not waiting for input from this connector.")
            if s.get("design"):
                designer.receive(self.store,s["request"],obj)
                self.save(phase="finished",message="Proposal received. Review the draft before testing.")
                return
            if obj==envelope(s["request"],s["round"]) and type(obj["round"]) is int:
                self.save(phase="finished",message="Copilot finished this request.")
                return
            aliases = [k for k,v in s["tasks"].items()
                       if encode(obj)==encode(envelope(s["request"],s["round"],v))]
            require(len(aliases)==1,"Check the request, round, task and exact permitted steps. Nothing queued.")
            alias = aliases[0]
            require(alias not in s["used"],"Task already requested. Review the previous result locally.")
            binding = self.bindings[alias]
            require(catalog(self.store).get(alias)==binding,"Task permission changed.")
            job = checked(self.store,binding)
            require(not self.inflight, "A response is already being validated.")
            self.inflight = True
        # Hash large inputs outside the emergency stop lock. Store.queue checks the
        # digest again at claim time through the worker's staged copy.
        try:
            sha = digest(job["source"]) if job.get("source") else ""
        finally:
            with self.r.lock:
                self.inflight = False
        with self.r.lock:
            require(s is self.state and s["phase"]=="waiting" and not self.cancelled.is_set()
                    and not self.store.setting("paused") and s["round"]==obj["round"],
                    "The session changed during review.")
            require(sha==binding["sha"], "The registered input changed. Review it locally.")
            event = "copilot/"+s["request"]+"/"+str(s["round"])
            rid = self.store.queue(job["id"],event=event,expected=job,expected_sha=binding["sha"],prechecked=sha)
            require(rid,"This task has outstanding work. Check the queue and approvals.")
            self.save(rid=rid, phase=self.store.get(rid)["status"],used=s["used"]+[alias],packet="",
                      message="Follow this task in History. Check Approvals if required.")
            self.r.wake.set()

    def progress(self):
        s = self.state
        run = self.store.get(s["rid"])
        phase = run["status"]
        if phase in ("queued","running","review"):
            if s["phase"]!=phase:
                self.save(phase=phase)
            return
        if phase!="done":
            self.save(phase="held",message="Check the local run. No automatic retry or return.")
            return
        last = s["round"]>=s["maximum"] or len(s["used"])>=len(s["tasks"])
        result = dict(protocol=PROTOCOL,request=s["request"],round=s["round"],status="done",
                      task=s["used"][-1],next=None if last else s["round"]+1)
        if result["task"] in s.get("files",[]):
            result["attachment"] = "approved_csv"
        if s["summary"]:
            with self.store.db() as db:
                row = db.execute("SELECT counts FROM totals WHERE run=?", (s["rid"],)).fetchone()
                if row:
                    counts = json.loads(row[0])
                    result["counts"] = {k:counts[k] for k in ("rows","unique","matched","missing","duplicates")
                                        if type(counts.get(k)) is int and counts[k]>=0}
        packet = encode(result) if s["summary"] else ""
        if s["connector"]!="manual":
            self.save(phase="sending",packet=packet,message="Waiting for a verified return receipt.")
        else:
            self.ack(packet,last)

    def ack(self,packet,last):
        s = self.state
        receipts = s["receipts"] + [dict(round=s["round"],rid=s["rid"],task=s["used"][-1],
                                         returned=s["connector"]!="manual")]
        self.save(phase="finished" if last else "waiting",packet=packet,receipts=receipts,
                  round=s["round"] if last else s["round"]+1,
                  message="Complete. Review the local report." if last else "Ready for the next round.")

    def check_connection(self,config):
        sending = self.state["phase"]=="sending"
        alias = self.state["used"][-1] if sending else None
        needs_file = sending and alias in self.state["files"]
        require(self.store.setting("chat-"+config["connector"])==config and
                verified(self.store,config,file=needs_file), "Conversation controls changed.")
        if sending:
            entry = self.bindings[alias]
            checked(self.store,entry)
            with self.store.db() as db:
                enabled = db.execute("SELECT enabled FROM jobs WHERE id=?",(entry["id"],)).fetchone()
            require(enabled and enabled[0],"Task disabled before return.")

    def listen(self,config,stop):
        channel = None
        def current():
            self.check_connection(config)
            return (not stop.is_set() and not self.r.closing.is_set() and
                    not self.store.setting("paused") and (os.name!="nt" or desktop.unlocked())
                    and not self.r.recording and not self.r.browser_recording
                    and not any(getattr(worker,"desktop",False) for worker in list(self.r.workers.values())))
        try:
            channel = chat.open_chat(config)
            channel.probe()
            with self.r.lock:
                if stop.is_set():
                    return
                self.save(phase="waiting",message="Verified. Share the instructions and send your request.")
            expected_user = None
            baseline = chat.ANSWER
            wait_until = time.monotonic()+1800
            pending = None
            snapshot = None
            while not stop.wait(.6):
                if not current():
                    continue
                with self.r.lock:
                    phase = self.status()["phase"]
                if phase not in ACTIVE:
                    return
                if phase=="waiting":
                    require(time.monotonic()<wait_until,"Start a new request.")
                    reading = channel.read()
                    if reading["assistant"]==baseline or not reading["complete"] or reading["draft"]:
                        pending = None
                        continue
                    if expected_user is None:
                        require(reading["human"].startswith("AutoWeb "+self.state["request"]+" "),
                                "No matching human request.")
                    else:
                        require(reading["human"]==expected_user,chat.BLOCKED)
                    if pending!=reading:
                        pending = reading
                        continue
                    if not current():
                        continue
                    snapshot = reading
                    self.accept(reading["assistant"],automatic=True)
                    pending = None
                elif phase=="sending":
                    packet = self.state["packet"]
                    alias = self.state["used"][-1]
                    sent_file = None
                    if alias in self.state["files"]:
                        require(verified(self.store,config,file=True),chat.BLOCKED)
                        sent_file = returns.send_file(channel,packet,snapshot,current,store=self.store,
                                                      rid=self.state["rid"],policy=self.bindings[alias]["sharing"])
                    else:
                        channel.send(packet,snapshot,current)
                    for _ in range(20):
                        if stop.wait(.5):
                            return
                        require(current(),chat.BLOCKED)
                        reading = channel.read()
                        if reading["human"]==packet and not reading["draft"] and (not sent_file or channel.file_receipt(sent_file)):
                            break
                    else:
                        raise ValueError("Unconfirmed send.")
                    with self.r.lock:
                        if stop.is_set():
                            return
                        self.ack(packet,json.loads(packet)["next"] is None)
                        wait_until = time.monotonic()+1800
                        expected_user = packet
                        baseline = snapshot["assistant"]
        except Exception:
            with self.r.lock:
                if not stop.is_set():
                    uncertain = self.state["phase"]=="sending"
                    if self.state["phase"] in ("queued","review","running"):
                        self.r.cancel(self.state["rid"])
                    self.save(phase="uncertain" if uncertain else "held",
                              message=("Check the conversation before repeating. Return was not confirmed."
                                       if uncertain else "Check the synthetic messages, pinned chat, controls and reply format. Use manual handoff if unavailable."))
        finally:
            if channel:
                channel.close()

    def dispatch(self,data):
        op = data.get("op","status")
        if op in ("configure","disconnect"):
            with self.r.lock:
                require(self.state["phase"] not in ACTIVE,"Stop the session before changing connections.")
                kind = data.get("connector")
                require(kind in ("teams","web"),"Choose Teams or Edge.")
                config = data["config"] if op=="configure" else {}
                if op=="configure":
                    chat.validate_map(config)
                    require(config["connector"]==kind,"Choose the correct connector.")
                if kind=="teams":
                    with self.store.db() as db:
                        db.execute("DELETE FROM routes")
                self.store.setting("chatReceipt-"+kind,{})
                self.store.setting("chat-"+kind,config)
                return self.status()
        if op=="check":
            require(not self.live,"Finish the current live session before running another check.")
            return check(self.store,data.get("connector","teams"))
        if op in ("start","design"):
            return self.start(data)
        if op in ("adopt","discard","preview"):
            return designer.dispatch(self.store,data)
        if op=="stop":
            self.stop()
        elif op=="submit":
            self.accept(data["response"])
        elif op in ("register","forget"):
            with self.r.lock:
                require(self.state["phase"] not in ACTIVE,"Stop the session before changing permissions.")
                alias = data["alias"]
                previous = catalog(self.store).get(alias)
            if op=="register":
                # Large file hashing must not block emergency stop or worker supervision.
                entry = register(self.store,alias,data["id"],data.get("source",""),
                                 data.get("columns"),data.get("maxRows",100))
            with self.r.lock:
                require(self.state["phase"] not in ACTIVE,"Stop the session before changing permissions.")
                entries = catalog(self.store)
                require(entries.get(alias)==previous,"Task permissions changed. Refresh and try again.")
                if op=="forget":
                    entries.pop(alias,None)
                else:
                    require(fingerprint(self.store.job(entry["id"]))==entry["revision"],
                            "Task changed during registration. Review it again.")
                    entries[alias] = entry
                self.store.setting("copilotCatalog",entries)
        else:
            require(op=="status","Unknown Copilot operation.")
        return self.status()


def verified(store,config,file=False):
    receipt = store.setting("chatReceipt-"+config["connector"])
    return (receipt and (not file or receipt.get("file") is True) and receipt.get("pin")==fingerprint([VERSION,config]) and
            0<=time.time()-receipt["at"]<7*86400)


def check(store,kind,verify_return=False,verify_file=False):
    require(kind in ("manual","teams","web"),"Unknown connector.")
    if kind=="manual":
        return dict(ready=True,automatic=False)
    config = store.setting("chat-"+kind)
    if not config:
        return chat.discover() if kind=="teams" else dict(ready=False,configured=False)
    if verify_file:
        require(kind=="web" and "file" in config["controls"] and os.name=="nt" and desktop.unlocked(),
                "Use a calibrated web map on an unlocked Windows pilot for attachment verification.")
        verify_return = True
    channel = None
    try:
        channel = chat.open_chat(config)
        result = channel.probe()
        result["receipt"] = bool(verified(store,config))
        if verify_return:
            key = "chatReceipt-"+kind
            store.setting(key,dict(pending=True))
            probe = "AutoWeb synthetic receipt "+secrets.token_hex(8)
            before = dict(human=chat.SAMPLE,assistant=chat.ANSWER,complete=True,draft="")
            def ready():
                return (os.name!="nt" or desktop.unlocked()) and store.setting("chat-"+kind)==config
            sent_file = None
            if verify_file:
                sent_file = returns.send_file(channel,probe,before,ready)
            else:
                channel.send(probe,before,ready)
            for _ in range(20):
                time.sleep(.5)
                reading = channel.read()
                if reading["human"]==probe and not reading["draft"] and (not sent_file or channel.file_receipt(sent_file)):
                    store.setting(key,dict(pin=fingerprint([VERSION,config]),at=time.time(),file=verify_file))
                    result["receipt"] = True
                    result["attachmentsAllowed"] = verify_file
                    return result
            raise ValueError("Check the synthetic receipt.")
        return result
    except Exception:
        return dict(ready=False,configured=True,reason=("Review the draft and chat before another check."
                                                       if verify_return else chat.BLOCKED))
    finally:
        if channel:
            channel.close()


def api(op, **options):
    marker = home()/"session.json"
    require(marker.is_file(),"Start AutoWeb Studio first with python -m autoweb start.")
    session = json.loads(regular(marker).read_text())
    port = session["port"]
    require(integer(port,1,65535) and re.fullmatch("[0-9a-f]{48}",session["token"]),"Check the local runner.")
    conn = http.client.HTTPConnection("127.0.0.1",port,timeout=30)
    try:
        conn.request("POST","/api",encode(dict(action="copilot",op=op,**options)).encode(),
                     {"Origin":"http://127.0.0.1:"+str(port),"Content-Type":"application/json",
                      "Authorization":"Bearer "+session["token"]})
        reply = json.load(conn.getresponse())
        require("data" in reply,reply.get("error","Local runner unavailable."))
        return reply["data"]
    finally:
        conn.close()


class CopilotSession:
    def __init__(self, connector="teams", workspace="default", max_rounds=5, *, tasks=None, summary=False, files=None):
        self.options = dict(connector=connector,workspace=workspace,maximum=max_rounds,tasks=tasks,summary=summary,files=files)

    def design(self,aliases=(),*,terms=""):
        return api("design",connector=self.options["connector"],aliases=list(aliases),terms=terms)

    def connect(self):
        status = api("status")
        require(self.options["connector"]=="manual" or self.options["connector"] in status["configured"],
                "Calibrate the private connector or choose manual handoff.")
        return status

    def start(self, tasks=None):
        return api("start",**{**self.options,"tasks":self.options["tasks"] if tasks is None else tasks})

    def status(self):
        return api("status")

    def submit(self,response):
        return api("submit",response=response if isinstance(response,str) else encode(response))

    def stop(self):
        return api("stop")


def main(argv):
    parser = argparse.ArgumentParser(prog="python -m autoweb copilot",description="Private, locally approved Copilot workflows")
    sub = parser.add_subparsers(dest="op",required=True)
    design=sub.add_parser("design")
    design.add_argument("--connector",choices=("manual","teams"),default="manual")
    design.add_argument("--aliases",nargs="*",default=[])
    sub.add_parser("status")
    sub.add_parser("stop")
    setup = sub.add_parser("setup")
    setup.add_argument("--config",type=Path)
    for cmd in ("start","check"):
        p = sub.add_parser(cmd)
        p.add_argument("--connector",choices=["manual","teams","web"],default="teams")
        if cmd=="check":
            p.add_argument("--verify-file",action="store_true",help="Send one synthetic CSV in the calibrated web chat on Windows")
            p.add_argument("--verify-return",action="store_true",help="Send one synthetic nonce in the calibrated private chat")
        if cmd=="start":
            p.add_argument("--files",nargs="+",help="Explicitly return permitted columns for these registered tasks")
            p.add_argument("--tasks",nargs="+",required=True)
            p.add_argument("--summary",action="store_true")
            p.add_argument("--maximum",type=int,default=5)
            p.add_argument("--workspace",default="default")
    p = sub.add_parser("register")
    p.add_argument("alias")
    p.add_argument("id")
    p.add_argument("--source",default="")
    p.add_argument("--columns")
    p.add_argument("--max-rows",dest="maxRows",type=int,default=100)
    sub.add_parser("forget").add_argument("alias")
    sub.add_parser("submit").add_argument("file",type=Path)
    args = vars(parser.parse_args(argv))
    op = args.pop("op")
    if op=="setup":
        store = Store()
        config = args["config"]
        if config:
            settings = decode(regular(config).read_text(encoding="utf-8-sig"))
            chat.validate_map(settings)
            store.setting("chatReceipt-"+settings["connector"],{})
            store.setting("chat-"+settings["connector"],settings)
        print("In a private test conversation, send this synthetic message and leave the completed reply visible.")
        print(chat.SAMPLE)
        print("Next run python -m autoweb copilot check")
        print("Manual mode works without any chat permissions. See docs/copilot.md.")
        return
    if op=="check":
        if args["verify_return"] or args["verify_file"]:
            require(args["connector"]!="manual" and Store().setting("chat-"+args["connector"]),
                    "Configure a private Teams or Edge connector first.")
        if args["verify_return"] and args["connector"]=="teams":
            print("Keep the approved Teams pop-out in the foreground. Sending one synthetic receipt in 5 seconds.",flush=True)
            time.sleep(5)
        result = check(Store(),args["connector"],args["verify_return"],args["verify_file"])
    else:
        if op=="submit":
            path = regular(args.pop("file"))
            require(path.suffix.lower()==".json" and path.stat().st_size<=16384,"Choose a response JSON file up to 16 KiB.")
            args["response"] = path.read_text(encoding="utf-8-sig")
        result = api(op,**args)
        if op in ("start","design"):
            path = home()/("request-"+result["request"])
            path.mkdir(mode=0o700)
            (path/DOC).write_text(result["instructions"],encoding="utf-8")
            print("Share only this request document",path/DOC)
        result.pop("instructions",None)
    print(json.dumps(result,indent=2))

"""Durable per-user queue. Only the instance holding runner.lock may claim work."""
from contextlib import contextmanager
from datetime import datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import stat
import time
import threading
import uuid

from . import inputs, everyday, feedback, reports
from .schedules import check_graph, due_time, next_time
from .capacity import available, capacity, resources
from .model import RISK, VERSION, encode, fingerprint, home, require, validate


def regular(path):
    path = Path(path).absolute()
    for item in (path, *path.parents):
        require(not item.is_symlink() and not getattr(item.lstat(), "st_file_attributes", 0) & 1024,
                "Use a local path without symbolic links or junctions.")
    require(stat.S_ISREG(path.stat().st_mode), "Choose a regular local file.")
    return path


def digest(path, destination=None):
    path = regular(path)
    h = hashlib.sha256()
    with path.open("rb") as stream:
        before = os.fstat(stream.fileno())
        require(before.st_size <= 1024**3, "File exceeds the 1 GiB inbox limit.")
        while block := stream.read(1024 * 1024):
            h.update(block)
            if destination:
                destination.write(block)
        after = path.stat()
        require(os.path.samestat(before, after) and before.st_size == after.st_size
                and before.st_mtime_ns == after.st_mtime_ns, "Input changed while reading. Wait for the download.")
    return h.hexdigest()


def grant(job, sha, manifest=None):
    return fingerprint([VERSION, job, sha, sys.executable, sys.version, manifest or {}])


def auxiliary(db, rid):
    row = db.execute("SELECT manifest FROM secondary WHERE run=?",(rid,)).fetchone()
    return json.loads(row[0]) if row else {}


def in_window(window, now):
    if not window:
        return True
    start, end = window.split("-")
    local = datetime.fromtimestamp(now).strftime("%H:%M")
    return start <= local <= end if start <= end else local >= start or local <= end


class Store:
    def __init__(self, root=None):
        self.root = Path(root or home()).absolute()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        for folder in ("Inbox", "Archive", "Output", "Processing", "Jobs"):
            (self.root / folder).mkdir(exist_ok=True, mode=0o700)
        self.connections=threading.local()
        self.seen = {}
        self.session = uuid.uuid4().hex
        with self.db() as db:
            db.executescript(everyday.SCHEMA+feedback.SCHEMA+reports.SCHEMA+"""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS jobs(
              id TEXT PRIMARY KEY, spec TEXT, enabled INTEGER, anchor REAL, last REAL, error TEXT DEFAULT '');
            CREATE TABLE IF NOT EXISTS versions(
              job TEXT, saved REAL, spec TEXT, PRIMARY KEY(job,saved));
            CREATE TABLE IF NOT EXISTS runs(
              id TEXT PRIMARY KEY, job TEXT, spec TEXT, event TEXT, status TEXT, priority INTEGER,
              created REAL, started REAL, finished REAL, source TEXT, sha TEXT, approval TEXT,
              step INTEGER DEFAULT 0, message TEXT DEFAULT '', output TEXT DEFAULT '', UNIQUE(job,event));
            CREATE INDEX IF NOT EXISTS queue ON runs(status,priority DESC,created);
            CREATE INDEX IF NOT EXISTS job_status ON runs(job,status,finished);
            CREATE INDEX IF NOT EXISTS run_finish ON runs(status,finished);
            CREATE INDEX IF NOT EXISTS recent_runs ON runs(created DESC);
            CREATE TABLE IF NOT EXISTS grants(approval TEXT PRIMARY KEY, job TEXT);
            CREATE TABLE IF NOT EXISTS secondary(run TEXT PRIMARY KEY, manifest TEXT);
            CREATE TABLE IF NOT EXISTS artifacts(run TEXT PRIMARY KEY, sha TEXT);
            CREATE TABLE IF NOT EXISTS totals(run TEXT PRIMARY KEY, counts TEXT);
            CREATE TABLE IF NOT EXISTS timeline(
              run TEXT, step INTEGER, action TEXT, start REAL, end REAL, PRIMARY KEY(run,step));
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
            CREATE TABLE IF NOT EXISTS links(parent TEXT,child TEXT,PRIMARY KEY(parent,child));
            """)

    @contextmanager
    def poll_connection(self):
        """Reuse the SQLite schema cache within one owning thread, without an open transaction."""
        with self.db() as db:
            self.connections.poll=db
            try:
                yield
            finally:
                del self.connections.poll

    @contextmanager
    def db(self):
        poll=getattr(self.connections,"poll",None)
        if poll is not None and not poll.in_transaction:
            with poll:
                yield poll
            return
        db = sqlite3.connect(self.root / "runner.sqlite", timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def setting(self, key, value=None):
        with self.db() as db:
            if value is not None:
                db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (key, encode(value)))
            row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
            return json.loads(row[0]) if row else None

    def prepare(self, job):
        from .recipe import materialize
        job = json.loads(encode(materialize(job)))
        for obj, key in ((job,"source"),(job["trigger"],"folder")):
            if obj.get(key):
                path = Path(obj[key])
                obj[key] = str(path.absolute() if path.is_absolute() else self.root / path)
        for step in job["steps"]:
            for key in ("file","folder"):
                if step.get(key) and not Path(step[key]).is_absolute():
                    step[key] = str(self.root / step[key])
            if step["op"]=="sql" and not step.get("url"):
                from tools.sql_script import CONFIG
                require(CONFIG.is_file(), "Enter the approved SQL Lab URL.")
                step["url"] = json.loads(CONFIG.read_text(encoding="utf-8"))["url"]
        return validate(job)

    def save(self, job, enabled=True, *, create_only=False, revision=None):
        job = self.prepare(job)
        ident, spec, now = job["id"], encode(job), time.time()
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            known = {r["id"]:json.loads(r["spec"]) for r in db.execute("SELECT * FROM jobs")}
            require(not create_only or ident not in known, "This ID exists. Choose a different ID.")
            if revision is not None:
                require(fingerprint(known.get(ident)) == revision,
                        "Another tab changed this task. Reopen the latest version before saving.")
            check_graph(job,known)
            require(not db.execute("SELECT 1 FROM runs WHERE status='running' AND job=?", (ident,)).fetchone(),
                    "Wait until this job finishes before changing it.")
            if job["version"]==2:
                enabled=False
            if known.get(ident) == job:
                if job["version"]==2:
                    return ident
                db.execute("UPDATE jobs SET enabled=? WHERE id=?", (enabled, ident))
                return ident
            # Pending events may be picked up under a revised definition.
            # Leave completed inbox hashes reserved across edits and cleanup.
            # Preserve request identity and retry ancestry even if a later edit restores this version.
            db.execute("""UPDATE runs SET status='cancelled',finished=?,
                          event=CASE WHEN event LIKE 'copilot/%' OR event LIKE 'retry/%' OR event LIKE 'trial/%' THEN event END
                          WHERE job=? AND status IN ('queued','review')""", (now, ident))
            db.execute("DELETE FROM row_sets WHERE run IN (SELECT id FROM runs WHERE job=?)",(ident,))
            db.execute("DELETE FROM grants WHERE job=?", (ident,))
            db.execute("DELETE FROM routes WHERE job=?",(ident,))
            db.execute("DELETE FROM step_grants WHERE job=?",(ident,))
            db.execute("DELETE FROM trial_inputs WHERE run IN (SELECT run FROM trials WHERE job=?)",(ident,))
            db.execute("DELETE FROM trials WHERE job=?",(ident,))
            db.execute("INSERT OR REPLACE INTO jobs(id,spec,enabled,anchor,last) VALUES(?,?,?,?,?)",
                       (ident, spec, enabled, now, now))
            db.execute("INSERT INTO versions VALUES(?,?,?)", (ident, now, spec))
        return ident

    def enable(self, ident, enabled):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT spec FROM jobs WHERE id=?",(ident,)).fetchone()
            require(row,"Unknown job.")
            job=json.loads(row[0])
            if enabled and job["version"]==2:
                require(everyday.passed(db,job),"Run a successful supervised test of this revision first.")
                # A second rehearsal must not hide the calendar for an existing task.
                activated=db.execute("SELECT 1 FROM trials WHERE job=? AND activated=1 LIMIT 1",(ident,)).fetchone()
                changed=db.execute("UPDATE trials SET activated=1 WHERE job=? AND pin=? AND completed IS NOT NULL AND activated=0",
                                   (ident,everyday.trial_pin(job)))
                if changed.rowcount and not activated:
                    now=time.time()
                    db.execute("UPDATE jobs SET anchor=?,last=? WHERE id=?",(now,now,ident))
            updated = db.execute("UPDATE jobs SET enabled=? WHERE id=?", (bool(enabled), ident))
            require(updated.rowcount, "Unknown job.")
        return ident

    def job(self, ident):
        with self.db() as db:
            row = db.execute("SELECT spec FROM jobs WHERE id=?", (ident,)).fetchone()
            require(row, "Unknown job.")
            return json.loads(row[0])

    def get(self, ident):
        with self.db() as db:
            row = db.execute("SELECT * FROM runs WHERE id=?", (ident,)).fetchone()
            require(row, "Unknown run.")
            blocked=row["status"]=="cancelled" and (
                (row["event"] or "").startswith("replaced/") or
                db.execute("SELECT 1 FROM artifacts WHERE run=?",(ident,)).fetchone() is not None)
            return dict(row,inputs=auxiliary(db,ident),retryBlocked=blocked)

    def queue(self, ident, source=None, event=None, *, expected=None, now=None, expected_sha=None, prechecked=None, expected_inputs=None, dependencies=(), trial=False):
        job = self.job(ident)
        if expected:
            require(job == expected, "Job changed during scheduling.")
        now = time.time() if now is None else now
        collect = job["steps"][0]["op"]=="collect"
        report_day=None
        collected=None
        if event and event.startswith("retry/"):
            report_day=self.sql_date(self.get(event[6:])).isoformat()
        if event and event.startswith("after/") and job["trigger"]["kind"]=="after":
            parent=self.get(event[6:])
            require(parent["job"]==job["trigger"]["job"] and parent["status"]=="done"
                    and not (parent["event"] or "").startswith(("trial/","copilot/")),
                    "The prerequisite is no longer available.")
            report_day=self.sql_date(parent).isoformat()
            if source:
                with self.db() as db:
                    receipt=db.execute("SELECT sha FROM artifacts WHERE run=?",(parent["id"],)).fetchone()
                if receipt:
                    expected_sha=receipt[0]
        if trial:
            require(job["version"]==2 and event is None,"Choose a version 2 task for supervised testing.")
            event="trial/"+uuid.uuid4().hex
            if job["trigger"]["kind"]=="after" and not source and not job.get("source"):
                with self.db() as db:
                    parent=db.execute("""SELECT output FROM runs WHERE job=? AND status='done'
                       AND coalesce(event,'') NOT LIKE 'copilot/%' ORDER BY finished DESC LIMIT 1""",
                       (job["trigger"]["job"],)).fetchone()
                if parent and parent["output"] and Path(parent["output"]).is_file():
                    source=parent["output"]
                elif any(s["op"] in {"read","match","lookup","stream","archive","copy","sql","python"}
                         for s in job["steps"]):
                    raise ValueError("Test the prerequisite first and check its output file.")
            if job["trigger"]["kind"]=="watch":
                source=source or (inputs.files(job["steps"][0])[0] if job.get("policy",{}).get("inputs")=="combine"
                                  else everyday.newest(job["trigger"]))
        if event:
            with self.db() as db:
                if db.execute("SELECT 1 FROM runs WHERE job=? AND event=?", (ident,event)).fetchone():
                    return
        if not trial and job["trigger"]["kind"]=="after_all":
            require(len(dependencies)==len(job["trigger"]["jobs"]) and event=="after/"+fingerprint(dependencies),
                    "This task starts automatically after all prerequisites succeed.")
        if job["trigger"]["kind"]=="after_all" and (collect or not trial and job["trigger"].get("pairBy")=="date"):
            with self.db() as db:
                anchor=db.execute("SELECT anchor FROM jobs WHERE id=?",(ident,)).fetchone()[0]
                group,day,_=reports.batch(db,job,anchor,trial)
            require(group and (trial or list(dependencies)==[row["id"] for row in group]),
                    "Wait for a matching, successful set of prerequisite reports.")
            report_day=day or None
            if collect:
                collected=reports.collect_inputs(self,group)
        if job["trigger"]["kind"] == "after" and not event:
            raise ValueError("Run the prerequisite first. This job starts on its success.")
        source = source or job.get("source")
        if job["trigger"]["kind"] == "watch" and not source:
            raise ValueError("Add a matching file to this job's inbox.")
        ops = {s["op"] for s in job["steps"]}
        if "lookup" in ops:
            require(source and Path(source).suffix.lower()==".csv", "A lookup requires a CSV file.")
        if "python" in ops:
            require(source and Path(source).suffix.lower() == ".py", "Python requires a .py source.")
        if "sql" in ops:
            require(source and Path(source).suffix.lower() == ".sql", "SQL Lab requires a .sql source.")
        if not source and (ops & {"stream", "match", "copy", "archive"} or job["steps"][0]["op"]=="read"):
            raise ValueError("The prerequisite produced no available input file.")
        if source and ops & {"python", "sql"}:
            require(regular(source).stat().st_size <= 512 * 1024, "Choose a script under 512 KiB for review.")
        if source:
            everyday.check_source(job,source)
        if prechecked is not None:
            require(event and event.startswith("copilot/") and prechecked==expected_sha,
                    "Only use prechecked bytes for an exact registered request.")
            sha = prechecked
        else:
            sha = digest(source) if source else ""
        if source and job["trigger"]["kind"] == "watch" and event is None:
            event = "inbox/" + sha
        require(expected_sha is None or sha == expected_sha, "The registered input changed. Review it locally.")
        manifest = {**(collected or {}),**inputs.snapshot(job)}
        inbox="inbox/"+(fingerprint(manifest) if job.get("policy",{}).get("inputs")=="combine" else sha)
        if event and event.startswith("inbox/"):
            event=inbox
        require(expected_inputs is None or manifest==expected_inputs,"Secondary inputs changed. Submit a fresh run.")
        token = grant(job,sha,manifest)
        rid = uuid.uuid4().hex
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT * FROM jobs WHERE id=?", (ident,)).fetchone()
            require((trial or current["enabled"]) and current["spec"] == encode(job), "Job disabled or changed.")
            if job["version"]==2 and not event and not (ops & (RISK|{"monitor"})):
                duplicate=db.execute("""SELECT id FROM runs WHERE job=? AND approval=? AND event IS NULL
                                      AND status IN ('review','queued') LIMIT 1""",(ident,token)).fetchone()
                if duplicate:
                    return duplicate[0]
            for parent,task in zip(dependencies,[] if trial else job["trigger"].get("jobs",[]),strict=True):
                ready = db.execute("""SELECT 1 FROM runs WHERE id=? AND job=? AND status='done'
                            AND finished>=? AND coalesce(event,'') NOT LIKE 'copilot/%' AND coalesce(event,'') NOT LIKE 'trial/%'
                            AND NOT EXISTS(SELECT 1 FROM links WHERE parent=? AND child=?)""",
                            (parent,task,current["anchor"],parent,ident)).fetchone()
                if not ready:
                    return
            approved = db.execute("SELECT 1 FROM grants WHERE approval=?", (token,)).fetchone()
            status = "review" if ops & RISK and not approved else "queued"
            if job["version"]==2:
                required=list(everyday.keys(job,sha,manifest))
                require(not any(c=="disabled" for _,c,_ in required),"A step is disabled. Edit the task before running.")
                require(trial or not event or all(c!="manual" for _,c,_ in required),"A step needs manual execution.")
                if not trial:
                    require(everyday.passed(db,job,sha),"Run a supervised test of this task and script first.")
                    if event==inbox and db.execute("""SELECT 1 FROM trials JOIN trial_inputs USING(run)
                            WHERE job=? AND pin=? AND inbox=? AND completed IS NOT NULL""",
                            (ident,everyday.trial_pin(job),inbox)).fetchone():
                        return
                status="review" if any(trial or c not in ("repeat","inputs") or not db.execute(
                    "SELECT 1 FROM step_grants WHERE pin=?",(pin,)).fetchone() for _,c,pin in required) else "queued"
                if trial and ops & everyday.BROWSER:
                    status="review"
                if job.get("policy",{}).get("inputs")=="ask":
                    status="review"
            if event and not event.startswith(("inbox/", "after/", "retry/")) and db.execute(
                "SELECT 1 FROM runs WHERE job=? AND status IN ('queued','running','review','uncertain')", (ident,)).fetchone():
                return
            db.execute("""INSERT OR IGNORE INTO runs
                (id,job,spec,event,status,priority,created,source,sha,approval) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (rid,ident,encode(job),event,status,job.get("priority",5),now,str(source or ""),sha,token))
            if db.execute("SELECT changes()").fetchone()[0]:
                if report_day:
                    db.execute("INSERT INTO report_days VALUES(?,?)",(rid,report_day))
                if trial:
                    db.execute("INSERT INTO trial_inputs VALUES(?,?,?)",(rid,sha,inbox))
                    db.execute("INSERT INTO trials(run,job,pin) VALUES(?,?,?)",(rid,ident,everyday.trial_pin(job)))
                if job["version"]==2:
                    from .laptop import initial_wait
                    initial_wait(db,rid,job,now)
                if event and event.startswith("time/"):
                    db.execute("UPDATE occurrences SET run=?,state=CASE WHEN state='recover' THEN 'manual' ELSE 'queued' END WHERE job=? AND anchor=? AND due=?",
                               (rid,ident,current["anchor"],float(event[5:])))
                for parent in dependencies:
                    db.execute("INSERT INTO links VALUES(?,?)",(parent,ident))
                if manifest:
                    db.execute("INSERT INTO secondary VALUES(?,?)",(rid,encode(manifest)))
                return rid

    def review(self, ident, decision, token):
        row = self.get(ident)
        require(row["approval"] == token, "Review the current definition first.")
        if decision in ("once","always"):
            require(row["status"] == "review", "This run is no longer awaiting approval.")
            require(grant(json.loads(row["spec"]), row["sha"],row["inputs"]) == token,
                    "The runtime changed. Refresh the review before approving.")
            if json.loads(row["spec"])["steps"][0]["op"]=="collect":
                require(all(digest(k)==v for k,v in row["inputs"].items()),"A prerequisite output changed.")
            else:
                require(inputs.snapshot(json.loads(row["spec"]))==row["inputs"],"Secondary inputs changed. Queue a new run.")
            require(not row["source"] or digest(row["source"]) == row["sha"], "Input changed. Reject this run and queue again.")
        else:
            require(decision in ("cancel", "resolved"), "Unknown review decision.")
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if decision in ("once", "always"):
                changed = db.execute("UPDATE runs SET status='queued' WHERE id=? AND status='review' AND approval=?",(ident,token))
                require(changed.rowcount, "Already reviewed.")
                if decision == "always":
                    job=json.loads(row["spec"])
                    if job["version"]==2:
                        db.executemany("INSERT OR IGNORE INTO step_grants VALUES(?,?,?)",
                            [(row["job"],idx,pin) for idx,c,pin in everyday.keys(job,row["sha"],row["inputs"])
                             if c in ("repeat","inputs")])
                    else:
                        db.execute("INSERT OR IGNORE INTO grants VALUES(?,?)", (token,row["job"]))
            else:
                allowed = ("uncertain",) if decision == "resolved" else ("review","queued")
                require(row["status"] in allowed, "Run cannot be changed.")
                changed = db.execute("""UPDATE runs SET status=?,finished=?
                    WHERE id=? AND status=? AND approval=?""",
                    ("resolved" if decision=="resolved" else "cancelled",time.time(),ident,row["status"],token))
                require(changed.rowcount, "The run has already changed. Check its current status.")

    def _watch(self, job, anchor, now, seen):
        ident, trigger = job["id"], job["trigger"]
        folder = Path(trigger["folder"])
        require(folder.is_dir(), "Inbox unavailable.")
        errors = 0
        candidates=sorted(folder.glob(trigger["pattern"]))
        selection=job.get("policy",{}).get("inputs","latest" if job["version"]==2 else "each")
        if selection=="combine":
            files=inputs.files(job["steps"][0]) if any(everyday.candidate(f) for f in candidates) else []
            stamps=[(str(f),f.stat()) for f in files]
            candidates=files[:1]
        elif selection=="latest":
            candidates=[everyday.newest(trigger)] if any(everyday.candidate(f) for f in candidates) else []
        for path in candidates:
            if path.name.startswith((".", "~")) or path.suffix.lower() in (
                    ".part", ".tmp", ".crdownload", ".download", ".partial"):
                continue
            try:
                info = path.lstat()
                if not stat.S_ISREG(info.st_mode):
                    continue
                key = (ident, anchor, str(path))
                stamp = (info.st_mtime_ns, info.st_ctime_ns, info.st_size, info.st_ino)
                if selection=="combine":
                    stamp=tuple((name,m.st_mtime_ns,m.st_ctime_ns,m.st_size,m.st_ino) for name,m in stamps)
                prior = self.seen.get(key)
                if not prior or prior[0] != stamp:
                    seen[key] = (stamp, now)
                elif prior[1] is not None and now - prior[1] >= 3:
                    self.queue(ident, path, expected=job, now=now)
                    seen[key] = (stamp, None)
                else:
                    seen[key] = prior
            except (OSError, ValueError):
                # One locked or unsupported file cannot stall later candidates.
                errors += 1
        if errors:
            return f"Skipped {errors} unavailable or incompatible file(s). Check the pattern and permissions."
        return ""

    def _expire(self, db, now):
        for row in db.execute("""SELECT r.id, r.created, j.spec FROM runs r JOIN jobs j ON j.id=r.job
                                 WHERE r.status IN ('queued','review') AND j.spec LIKE '%"expires":%'"""):
            ttl = json.loads(row["spec"]).get("expires", 0)
            if ttl and now >= row["created"] + 60*ttl:
                db.execute("""UPDATE runs SET status='expired',finished=?
                              WHERE id=? AND status IN ('queued','review')""", (now,row["id"]))

    def tick(self, now=None):
        now = time.time() if now is None else now
        with self.db() as db:
            self._expire(db, now)
            jobs = list(db.execute("SELECT * FROM jobs WHERE enabled=1"))
        seen = {}
        for row in jobs:
            job = json.loads(row["spec"])
            ident, t = job["id"],job["trigger"]
            kind = t["kind"]
            error = ""
            try:
                if kind == "watch":
                    error = self._watch(job, row["anchor"], now, seen)
                elif kind in ("interval", "daily", "weekdays", "monthly"):
                    everyday.schedule(self,row,job,now)
                elif kind == "startup":
                    self.queue(ident,event="start/"+self.session,expected=job,now=now)
                elif kind == "application":
                    from .desktop import windows
                    handles = {w["hwnd"] for w in windows() if w["app"].casefold()==t["app"].casefold()}
                    if handles and not self.seen.get(ident):
                        self.queue(ident,event="app/"+str(now),expected=job,now=now)
                    seen[ident] = handles
                elif kind=="after_all":
                    ready = []
                    with self.db() as db:
                        if t.get("pairBy")=="date":
                            group,day,missing=reports.batch(db,job,row["anchor"])
                            ready=[item["id"] for item in group]
                            if day and missing:
                                error="Waiting for "+day+" · "+", ".join(missing)
                        for task in ([] if t.get("pairBy")=="date" else t["jobs"]):
                            result = db.execute("""SELECT id FROM runs WHERE job=? AND status='done'
                              AND finished>=? AND coalesce(event,'') NOT LIKE 'copilot/%' AND coalesce(event,'') NOT LIKE 'trial/%'
                              AND NOT EXISTS (SELECT 1 FROM links WHERE parent=runs.id AND child=?)
                              ORDER BY finished,rowid LIMIT 1""",(task,row["anchor"],ident)).fetchone()
                            if not result:
                                break
                            ready.append(result[0])
                    if len(ready)==len(t["jobs"]):
                        self.queue(ident,event="after/"+fingerprint(ready),expected=job,dependencies=ready,now=now)
                elif kind == "after":
                    with self.db() as db:
                        parents = list(db.execute("""SELECT id,output FROM runs WHERE job=? AND status='done'
                            AND coalesce(event,'') NOT LIKE 'copilot/%' AND coalesce(event,'') NOT LIKE 'trial/%' AND finished>=? AND id NOT IN (SELECT parent FROM links WHERE child=?)""",
                            (t["job"],row["anchor"],ident)))
                    for p in parents:
                        try:
                            available = p["output"] and Path(p["output"]).is_file()
                            self.queue(ident, p["output"] if available else None,
                                       "after/"+p["id"], expected=job, now=now)
                        except (OSError, ValueError):
                            error = "A prerequisite output is missing or incompatible. Check its history."
                            continue
                        with self.db() as db:
                            db.execute("INSERT OR IGNORE INTO links VALUES(?,?)",(p["id"],ident))
            except (OSError, ValueError, RuntimeError, TypeError, KeyError) as exc:
                error = str(exc) if isinstance(exc,ValueError) else "Source unavailable. Check permissions and paths."
            if row["error"] != error:
                with self.db() as db:
                    db.execute("UPDATE jobs SET error=? WHERE id=? AND anchor=?", (error,ident,row["anchor"]))
        self.seen = seen

    def sql_date(self, run):
        """A retry keeps the original local date, even after an overnight hold."""
        seen = set()
        with self.db() as db:
            pinned=db.execute("SELECT day FROM report_days WHERE run=?",(run["id"],)).fetchone()
            if pinned:
                return datetime.fromisoformat(pinned[0]).date()
            while (run["event"] or "").startswith("retry/"):
                parent = run["event"][6:]
                require(parent not in seen, "Invalid retry history. Check previous attempts.")
                seen.add(parent)
                run = db.execute("SELECT id,event,created FROM runs WHERE id=?", (parent,)).fetchone()
                require(run, "Missing retry history. Check previous attempts.")
            if (run["event"] or "").startswith("time/"):
                slot=db.execute("SELECT day FROM occurrences WHERE run=?",(run["id"],)).fetchone()
                if slot:
                    return datetime.fromisoformat(slot["day"]).date()
                return datetime.fromtimestamp(float(run["event"][5:])).date()
        return datetime.fromtimestamp(run["created"]).date()

    def retry(self, ident):
        row = self.get(ident)
        require(row["status"] in ("failed","resolved","cancelled","expired"), "Resolve the outcome first.")
        require(not row["retryBlocked"],"This report was isolated or superseded. Check its history and scheduled dates.")
        require(json.loads(row["spec"])["trigger"]["kind"]!="after_all",
                "Check all prerequisites and let the next complete set start this job.")
        require(not (row["event"] or "").startswith("trial/"),"Start a new supervised test.")
        require(not (row["event"] or "").startswith("copilot/"),
                "Start a fresh Copilot request after checking the outcome.")
        job = json.loads(row["spec"])
        require(not row["source"] or digest(row["source"])==row["sha"], "File changed. Submit a fresh run.")
        return self.queue(row["job"],row["source"] or None,"retry/"+ident,expected=job,expected_sha=row["sha"],expected_inputs=row["inputs"])

    def prune(self, days, now=None):
        """Remove only terminal run history and staging copies. Keep outputs and duplicate markers."""
        require(type(days) is int and 1<=days<=3650,"Choose 1 to 3650 days.")
        import shutil
        cutoff = (now or time.time())-days*86400
        with self.db() as db:
            old = db.execute("""SELECT id FROM runs WHERE finished<? AND status IN
                    ('done','cancelled','resolved','expired','failed')""",(cutoff,)).fetchall()
            for row in old:
                path = self.root/"Processing"/row["id"]
                if path.is_dir() and not path.is_symlink():
                    shutil.rmtree(path)
                db.execute("DELETE FROM secondary WHERE run=?",(row["id"],))
                db.execute("DELETE FROM artifacts WHERE run=?",(row["id"],))
                db.execute("DELETE FROM totals WHERE run=?",(row["id"],))
                db.execute("DELETE FROM timeline WHERE run=?",(row["id"],))
                for table in ("progress","named_files","row_sets","checkpoints","waits","notices","metrics","volumes","feedback","connectivity"):
                    db.execute(f"DELETE FROM {table} WHERE run=?",(row["id"],))
                db.execute("""UPDATE runs SET status='archived',spec='{}',source='',message='',output='',
                        approval='',sha='' WHERE id=?""",(row["id"],))
            return len(old)

    def claim(self, now=None, interactive=True, *, limits=None, desktop_available=True):
        now = time.time() if now is None else now
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            limits = capacity(limits if limits is not None else {"workers": 1})
            running = [json.loads(r[0]) for r in db.execute("SELECT spec FROM runs WHERE status='running'")]
            if any(j.get("policy",{}).get("resources")=="light" for j in running):
                return
            active = [resources(j) for j in running]
            if len(active) >= limits["workers"]:
                return
            for row in db.execute("""SELECT r.* FROM runs r JOIN jobs j ON j.id=r.job
                    WHERE (j.enabled OR r.event LIKE 'trial/%') AND r.status='queued' AND NOT EXISTS
                    (SELECT 1 FROM runs x WHERE x.job=r.job AND x.status IN ('uncertain','held'))
                    ORDER BY r.priority + CAST((? - r.created)/600 AS INTEGER) DESC,r.created,r.rowid""", (now,)):
                job = json.loads(row["spec"])
                expiry = job.get("expires",0)
                if expiry and now - row["created"] >= expiry*60:
                    db.execute("UPDATE runs SET status='expired',finished=? WHERE id=?", (now,row["id"]))
                    continue
                if active and job.get("policy",{}).get("resources")=="light":
                    continue
                if not desktop_available and any(s["op"]=="desktop" for s in job["steps"]):
                    continue
                if not available(job, active, limits) or not in_window(job["trigger"].get("window"),now):
                    continue
                if job["version"]==2:
                    from .laptop import permitted
                    if not everyday.ready_date(db,row,job,now) or not permitted(db,row,job,interactive,now):
                        continue
                elif not interactive and any(s["op"] in RISK | {"monitor"} for s in job["steps"]):
                    continue
                token = grant(job,row["sha"],auxiliary(db,row["id"]))
                if token != row["approval"]:
                    db.execute("UPDATE runs SET status='review',approval=? WHERE id=?", (token,row["id"]))
                    continue
                db.execute("UPDATE runs SET status='running',started=? WHERE id=?", (now,row["id"]))
                return row["id"]

    def finish(self, ident, status, message="", output=""):
        with self.db() as db:
            updated=db.execute("UPDATE runs SET status=?,message=?,output=?,finished=? WHERE id=? AND status='running'",
                       (status,message,str(output or ""),time.time(),ident))

            if updated.rowcount and status=="done":
                # Keep a single accepted change baseline. Pending, failed and trial runs cannot replace it.
                baseline=db.execute("""SELECT s.pin FROM row_sets s JOIN runs r ON r.id=s.run
                    WHERE s.run=? AND coalesce(r.event,'') NOT LIKE 'trial/%'""",(ident,)).fetchone()
                if baseline:
                    db.execute("DELETE FROM row_sets WHERE pin=? AND run<>?",(baseline[0],ident))
                else:
                    db.execute("DELETE FROM row_sets WHERE run=?",(ident,))
                db.execute("UPDATE trials SET completed=? WHERE run=?",(time.time(),ident))

    def recover(self):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""UPDATE runs SET status='cancelled',finished=?,message='Copilot session ended.'
                          WHERE event LIKE 'copilot/%' AND status IN ('queued','review')""", (time.time(),))
            # Discard feedback routes when their exact task or runtime has changed.
            for route in db.execute("SELECT routes.job,routes.pin,jobs.spec FROM routes LEFT JOIN jobs ON routes.job=jobs.id").fetchall():
                if not route["spec"] or route["pin"]!=everyday.trial_pin(json.loads(route["spec"])):
                    db.execute("DELETE FROM routes WHERE job=?",(route["job"],))
            db.execute("""UPDATE waits SET allowed=0,wake=CASE WHEN wake=-1 THEN 0 ELSE wake END
                       WHERE run IN (SELECT id FROM runs WHERE status IN ('queued','review'))""")
            for task in db.execute("SELECT spec FROM jobs WHERE enabled=1").fetchall():
                job=json.loads(task[0])
                if job["version"]==2 and not everyday.passed(db,job):
                    db.execute("UPDATE jobs SET enabled=0,error='Version changed. Test before reactivating.' WHERE id=?",
                               (job["id"],))
            for row in db.execute("SELECT id,spec,sha,approval FROM runs WHERE status IN ('queued','review')"):
                spec = json.loads(row["spec"])
                manifest = auxiliary(db,row["id"])
                if not manifest and any(s["op"] in inputs.TABLES | {"combine"} for s in spec["steps"]):
                    db.execute("""UPDATE runs SET status='cancelled',finished=?,message='Queue again to verify secondary inputs.'
                                  WHERE id=?""",(time.time(),row["id"]))
                    continue
                token = grant(spec,row["sha"],manifest)
                if token != row["approval"]:
                    if spec["version"]==2:
                        # Trial pins and approvals include the interpreter and release.
                        # Never run an obsolete trial or strand its replacement behind it.
                        db.execute("""UPDATE runs SET status='cancelled',finished=?,
                            message='Runtime changed. Test the current version before reactivating.'
                            WHERE id=?""",(time.time(),row["id"]))
                        continue
                    status = "review" if any(s["op"] in RISK for s in spec["steps"]) else "queued"
                    db.execute("UPDATE runs SET status=?,approval=? WHERE id=?", (status,token,row["id"]))
            db.execute("""UPDATE runs SET status='uncertain',finished=?,
                       message='Runner interrupted. Check effects before resolving. No automatic replay.'
                       WHERE status='running'""", (time.time(),))

    def state(self):
        now = time.time()
        midnight = datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        with self.db() as db:
            db.execute("BEGIN")
            jobs, schedule, revisions = [], {}, {}
            for row in db.execute("SELECT * FROM jobs ORDER BY id"):
                spec = json.loads(row["spec"])
                jobs.append(dict(**spec, enabled=bool(row["enabled"]), error=row["error"]))
                revisions[row["id"]] = fingerprint(spec)
                if row["enabled"]:
                    schedule[row["id"]] = next_time(spec["trigger"], now, row["anchor"])
            # Never hide an outstanding approval or reconciliation behind a history limit.
            fields = "SELECT id,job,status,created,started,finished,step,message,output FROM runs "
            active = db.execute(fields + """WHERE status IN ('running','review','uncertain','queued','held')
                ORDER BY status='running' DESC,status='uncertain' DESC, priority DESC,created""")
            runs = [dict(r) for r in active]
            recent = db.execute(fields + """WHERE status NOT IN ('running','review','uncertain','queued','held','archived')
                ORDER BY created DESC LIMIT 300""")
            runs.extend(dict(r) for r in recent)
            extra=everyday.status(db)
            from statistics import median
            durations={}
            for r in runs:
                if r["status"]=="done" and r["started"] and r["finished"]:
                    durations.setdefault(r["job"],[]).append(max(0,r["finished"]-r["started"]))
            extra["estimates"]={k:round(median(v[:10]),1) for k,v in durations.items() if len(v)>=2}
            completed = db.execute("SELECT count(*) FROM runs WHERE status='done' AND finished>=?",(midnight,)).fetchone()[0]
        return dict(**extra,jobs=jobs,runs=runs,paused=bool(self.setting("paused")),root=str(self.root),
                    schedule=schedule,revisions=revisions,completedToday=completed)

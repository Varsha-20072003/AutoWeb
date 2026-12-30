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
import uuid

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


def grant(job, sha):
    return fingerprint([VERSION, job, sha, sys.executable, sys.version])


def due_time(trigger, now, anchor):
    if trigger["kind"] == "interval":
        seconds = trigger["minutes"] * 60
        return anchor + int((now - anchor) // seconds) * seconds
    hour, minute = map(int, trigger["time"].split(":"))
    local = datetime.fromtimestamp(now)
    due = local.replace(hour=hour, minute=minute, second=0, microsecond=0, fold=0)
    if due > local:
        due -= timedelta(days=1)
    days = trigger.get("days") or (range(5) if trigger["kind"]=="weekdays" else range(7))
    while due.weekday() not in days:
        due -= timedelta(days=1)
    return due.timestamp()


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
        self.seen = {}
        self.session = uuid.uuid4().hex
        with self.db() as db:
            db.executescript("""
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
            CREATE TABLE IF NOT EXISTS grants(approval TEXT PRIMARY KEY, job TEXT);
            CREATE TABLE IF NOT EXISTS timeline(
              run TEXT, step INTEGER, action TEXT, start REAL, end REAL, PRIMARY KEY(run,step));
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
            CREATE TABLE IF NOT EXISTS links(parent TEXT,child TEXT,PRIMARY KEY(parent,child));
            """)

    @contextmanager
    def db(self):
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

    def save(self, job, enabled=True):
        job = json.loads(encode(validate(job)))
        ident = job["id"]
        now = time.time()
        for obj, key in ((job,"source"),(job["trigger"],"folder")):
            if obj.get(key):
                path = Path(obj[key])
                obj[key] = str(path.absolute() if path.is_absolute() else (self.root / path).resolve())
        for step in job["steps"]:
            for key in ("file","folder"):
                if step.get(key) and not Path(step[key]).is_absolute():
                    step[key] = str((self.root / step[key]).resolve())
            if step["op"]=="sql" and not step.get("url"):
                from tools.sql_script import CONFIG
                require(CONFIG.is_file(), "Enter the approved SQL Lab URL.")
                step["url"] = json.loads(CONFIG.read_text(encoding="utf-8"))["url"]
        spec = encode(validate(job))
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            known = {r["id"]:json.loads(r["spec"]) for r in db.execute("SELECT * FROM jobs")}
            parent, visited = job, {ident}
            while parent["trigger"]["kind"] == "after":
                key = parent["trigger"]["job"]
                require(key in known and key not in visited, "Missing prerequisite or circular job dependency.")
                visited.add(key)
                parent = known[key]
            require(not db.execute("SELECT 1 FROM runs WHERE status='running' AND job=?", (ident,)).fetchone(),
                    "Wait until this job finishes before changing it.")
            if known.get(ident) == job:
                db.execute("UPDATE jobs SET enabled=? WHERE id=?", (enabled, ident))
                return ident
            db.execute("UPDATE runs SET status='cancelled',finished=? WHERE job=? AND status IN ('queued','review')", (now, ident))
            db.execute("DELETE FROM grants WHERE job=?", (ident,))
            db.execute("INSERT OR REPLACE INTO jobs(id,spec,enabled,anchor,last) VALUES(?,?,?,?,?)",
                       (ident, spec, enabled, now, now))
            db.execute("INSERT INTO versions VALUES(?,?,?)", (ident, now, spec))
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
            return dict(row)

    def queue(self, ident, source=None, event=None, *, expected=None, now=None):
        job = self.job(ident)
        if expected:
            require(job == expected, "Job changed during scheduling.")
        now = time.time() if now is None else now
        if event:
            with self.db() as db:
                if db.execute("SELECT 1 FROM runs WHERE job=? AND event=?", (ident,event)).fetchone():
                    return
        source = source or job.get("source")
        if job["trigger"]["kind"] == "watch" and not source:
            raise ValueError("Add a matching file to this job's inbox.")
        sha = digest(source) if source else ""
        if source and job["trigger"]["kind"] == "watch" and event is None:
            event = "inbox/" + sha
        token = grant(job, sha)
        rid = uuid.uuid4().hex
        ops = {s["op"] for s in job["steps"]}
        if "python" in ops:
            require(source and Path(source).suffix.lower() == ".py", "Python requires a .py source.")
        if "sql" in ops:
            require(source and Path(source).suffix.lower() == ".sql", "SQL Lab requires a .sql source.")
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT * FROM jobs WHERE id=?", (ident,)).fetchone()
            require(current["enabled"] and current["spec"] == encode(job), "Job disabled or changed.")
            approved = db.execute("SELECT 1 FROM grants WHERE approval=?", (token,)).fetchone()
            status = "review" if ops & RISK and not approved else "queued"
            if event and not event.startswith(("inbox/", "after/", "retry/")) and db.execute(
                "SELECT 1 FROM runs WHERE job=? AND status IN ('queued','running','review','uncertain')", (ident,)).fetchone():
                return
            db.execute("""INSERT OR IGNORE INTO runs
                (id,job,spec,event,status,priority,created,source,sha,approval) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (rid,ident,encode(job),event,status,job.get("priority",5),now,str(source or ""),sha,token))
            return rid if db.execute("SELECT changes()").fetchone()[0] else None

    def review(self, ident, decision, token):
        row = self.get(ident)
        require(row["approval"] == token, "Review the current definition first.")
        if decision in ("once","always"):
            require(row["status"] == "review", "This run is no longer awaiting approval.")
            require(not row["source"] or digest(row["source"]) == row["sha"], "Input changed. Reject this run and queue again.")
        else:
            require(decision in ("cancel", "resolved"), "Unknown review decision.")
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if decision in ("once", "always"):
                changed = db.execute("UPDATE runs SET status='queued' WHERE id=? AND status='review'",(ident,))
                require(changed.rowcount, "Already reviewed.")
                if decision == "always":
                    db.execute("INSERT OR IGNORE INTO grants VALUES(?,?)", (token,row["job"]))
            else:
                allowed = ("uncertain",) if decision == "resolved" else ("review","queued")
                require(row["status"] in allowed, "Run cannot be changed.")
                db.execute("UPDATE runs SET status=?,finished=? WHERE id=? AND status=?",
                           ("resolved" if decision=="resolved" else "cancelled",time.time(),ident,row["status"]))

    def tick(self, now=None):
        now = time.time() if now is None else now
        with self.db() as db:
            jobs = list(db.execute("SELECT * FROM jobs WHERE enabled=1"))
        for row in jobs:
            job = json.loads(row["spec"])
            ident, t = job["id"],job["trigger"]
            kind = t["kind"]
            error = ""
            try:
                if kind == "watch":
                    folder = Path(t["folder"])
                    require(folder.is_dir(), "Inbox unavailable.")
                    for path in sorted(folder.glob(t["pattern"])):
                        if not path.is_file() or path.name.startswith((".", "~")) or path.suffix.lower() in (
                                ".part",".tmp",".crdownload",".download",".partial"):
                            continue
                        info = path.stat()
                        key = (ident,row["anchor"],str(path))
                        stamp = (info.st_mtime_ns,info.st_size,info.st_ino)
                        prior = self.seen.get(key)
                        if not prior or prior[0] != stamp:
                            self.seen[key] = (stamp,now)
                        elif prior[1] is not None and now-prior[1] >= 3:
                            self.queue(ident,path,expected=job,now=now)
                            self.seen[key] = (stamp,None)
                elif kind in ("interval", "daily", "weekdays"):
                    due = due_time(t,now,row["anchor"])
                    if due > row["last"]:
                        if t.get("catchup",True) or now-due < 60:
                            self.queue(ident,event="time/"+str(due),expected=job,now=now)
                        with self.db() as db:
                            db.execute("UPDATE jobs SET last=? WHERE id=? AND anchor=?", (due,ident,row["anchor"]))
                elif kind == "startup":
                    self.queue(ident,event="start/"+self.session,expected=job,now=now)
                elif kind == "application":
                    from .desktop import windows
                    handles = {w["hwnd"] for w in windows() if w["app"].casefold()==t["app"].casefold()}
                    if handles and not self.seen.get(ident):
                        self.queue(ident,event="app/"+str(now),expected=job,now=now)
                    self.seen[ident] = handles
                elif kind == "after":
                    with self.db() as db:
                        parents = list(db.execute("""SELECT id,output FROM runs WHERE job=? AND status='done'
                            AND finished>=? AND id NOT IN (SELECT parent FROM links WHERE child=?)""",
                            (t["job"],row["anchor"],ident)))
                    for p in parents:
                        self.queue(ident,p["output"] if Path(p["output"]).is_file() else None,"after/"+p["id"],expected=job,now=now)
                        with self.db() as db:
                            db.execute("INSERT OR IGNORE INTO links VALUES(?,?)",(p["id"],ident))
            except (OSError, ValueError, RuntimeError, TypeError, KeyError) as exc:
                error = str(exc) if isinstance(exc,ValueError) else "Source unavailable. Check permissions and paths."
            if row["error"] != error:
                with self.db() as db:
                    db.execute("UPDATE jobs SET error=? WHERE id=?", (error,ident))

    def retry(self, ident):
        row = self.get(ident)
        require(row["status"] in ("failed","resolved","cancelled","expired"), "Resolve the outcome first.")
        job = json.loads(row["spec"])
        require(not row["source"] or digest(row["source"])==row["sha"], "File changed. Submit a fresh run.")
        return self.queue(row["job"],row["source"] or None,"retry/"+ident,expected=job)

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
                db.execute("DELETE FROM timeline WHERE run=?",(row["id"],))
                db.execute("""UPDATE runs SET status='archived',spec='{}',source='',message='',output='',
                        approval='',sha='' WHERE id=?""",(row["id"],))
            return len(old)

    def claim(self, now=None, interactive=True):
        now = time.time() if now is None else now
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM runs WHERE status='running'").fetchone():
                return
            for row in db.execute("""SELECT r.* FROM runs r JOIN jobs j ON j.id=r.job
                    WHERE j.enabled AND r.status='queued' AND NOT EXISTS
                    (SELECT 1 FROM runs x WHERE x.job=r.job AND x.status='uncertain')
                    ORDER BY r.priority DESC,r.created,r.rowid"""):
                job = json.loads(row["spec"])
                expiry = job.get("expires",0)
                if expiry and now - row["created"] > expiry*60:
                    db.execute("UPDATE runs SET status='expired',finished=? WHERE id=?", (now,row["id"]))
                    continue
                if not in_window(job["trigger"].get("window"),now):
                    continue
                if not interactive and any(s["op"] in RISK | {"monitor"} for s in job["steps"]):
                    continue
                if grant(job,row["sha"]) != row["approval"]:
                    db.execute("UPDATE runs SET status='review',approval=? WHERE id=?", (grant(job,row["sha"]),row["id"]))
                    continue
                db.execute("UPDATE runs SET status='running',started=? WHERE id=?", (now,row["id"]))
                return row["id"]

    def finish(self, ident, status, message="", output=""):
        with self.db() as db:
            db.execute("UPDATE runs SET status=?,message=?,output=?,finished=? WHERE id=? AND status='running'",
                       (status,message,str(output or ""),time.time(),ident))

    def recover(self):
        with self.db() as db:
            db.execute("""UPDATE runs SET status='uncertain',finished=?,
                       message='Runner interrupted. Check effects before resolving. No automatic replay.'
                       WHERE status='running'""", (time.time(),))

    def state(self):
        with self.db() as db:
            jobs = [dict(**json.loads(r["spec"]),enabled=bool(r["enabled"]),error=r["error"])
                    for r in db.execute("SELECT * FROM jobs ORDER BY id")]
            runs = [dict(r) for r in db.execute("""SELECT id,job,status,created,finished,step,message,output FROM runs WHERE status!='archived'
                    ORDER BY status IN ('running','queued','review','uncertain') DESC,created DESC LIMIT 300""")]
        return dict(jobs=jobs,runs=runs,paused=bool(self.setting("paused")),root=str(self.root))

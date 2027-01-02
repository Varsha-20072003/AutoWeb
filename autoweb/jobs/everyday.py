"""Version 2 task policies. Runtime authorizations are bound to local runs."""
import csv
from datetime import datetime
from pathlib import Path
import json
import re
import sys
import time

from .model import VERSION, RISK, fingerprint, integer, require
from .schedules import next_time, due_time

SCHEMA = """
CREATE TABLE IF NOT EXISTS occurrences(
 job TEXT, anchor REAL, due REAL, day TEXT, state TEXT, run TEXT, PRIMARY KEY(job,anchor,due));
CREATE INDEX IF NOT EXISTS occurrence_run ON occurrences(run);
CREATE TABLE IF NOT EXISTS trials(
 run TEXT PRIMARY KEY, job TEXT, pin TEXT, completed REAL, activated INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS trials_job ON trials(job,pin,completed);
CREATE TABLE IF NOT EXISTS trial_inputs(run TEXT PRIMARY KEY, sha TEXT, inbox TEXT);
CREATE TABLE IF NOT EXISTS step_grants(job TEXT, step INTEGER, pin TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS connectivity(run TEXT PRIMARY KEY, checked REAL);
CREATE TABLE IF NOT EXISTS waits(
 run TEXT PRIMARY KEY, reason TEXT, attempts INTEGER DEFAULT 0, wake REAL DEFAULT 0, allowed REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS metrics(run TEXT PRIMARY KEY, pin TEXT, rows INTEGER, accepted INTEGER, at REAL);
CREATE TABLE IF NOT EXISTS volumes(run TEXT, pin TEXT, rows INTEGER, accepted INTEGER, at REAL,PRIMARY KEY(run,pin));
CREATE INDEX IF NOT EXISTS volume_group ON volumes(pin,accepted,at);
CREATE TABLE IF NOT EXISTS notices(run TEXT,status TEXT,at REAL,PRIMARY KEY(run,status));
CREATE TABLE IF NOT EXISTS backups(at REAL PRIMARY KEY, path TEXT, sha TEXT);
CREATE TABLE IF NOT EXISTS repair_requests(request TEXT PRIMARY KEY,run TEXT);
CREATE TABLE IF NOT EXISTS design_terms(request TEXT PRIMARY KEY,terms TEXT);
CREATE TABLE IF NOT EXISTS proposals(id TEXT PRIMARY KEY, at REAL, state TEXT, context TEXT, draft TEXT);
CREATE TABLE IF NOT EXISTS checkpoints(run TEXT,step INTEGER,data TEXT,PRIMARY KEY(run,step));
"""
CLOCK = {"daily","weekdays","monthly","interval"}
BROWSER = {"lookup","sql","monitor","web","download","deliver"}
MODES = ("silent","assisted","interactive")
MISSED = ("latest","all","ask","skip")
PERMISSIONS = ("ask","repeat","inputs","manual","disabled")


def validate(job):
    p = job.get("policy",{})
    require(isinstance(p,dict) and set(p)<={
        "mode","missed","inputs","columns","locked","anomaly","permissions","limit","notify","resources",
        "network","layout","threshold","sharing","deadline","pauseBefore"},
        "Check the task policies.")
    for k,choices in (("mode",MODES),("missed",MISSED),("inputs",("latest","each","ask","combine")),
                      ("layout",("run","daily","weekly","monthly")),("sharing",("local","summary","offer")),
                      ("resources",("adaptive","light"))):
        require(k not in p or p[k] in choices,"Check the "+k+" policy.")
    for k in ("locked","anomaly","notify","network"):
        require(k not in p or type(p[k]) is bool,"Use a checkbox for "+k+".")
    for k,maximum in (("limit",100),("threshold",500),("deadline",525600)):
        require(k not in p or integer(p[k],1,maximum),"Check "+k+".")
    ops = {s["op"] for s in job["steps"]}
    require(not (p.get("mode")=="silent" and ops & {"python","desktop","deliver"}),
            "Desktop, Python and delivery steps require assisted or interactive execution.")
    if p.get("locked"):
        require(p.get("mode")=="silent" and not ops & {"web","download","deliver","python","desktop"}
                and not any(s.get("create") for s in job["steps"]),
                "Only silent local work, monitors and reviewed read-only queries can run while locked.")
    columns = p.get("columns",[])
    require(isinstance(columns,list) and len(columns)<=256 and all(isinstance(k,str) and k.strip() for k in columns)
            and len(set(columns))==len(columns), "Enter distinct CSV column names.")
    permissions = p.get("permissions",{})
    require(isinstance(permissions,dict) and all(k in {str(i) for i in range(1,len(job["steps"])+1)}
            and v in PERMISSIONS for k,v in permissions.items()),"Choose permissions for existing steps.")
    for i,s in enumerate(job["steps"],1):
        if permissions.get(str(i))=="inputs":
            require(s["op"]=="lookup" and columns and s.get("key","account_number") in columns
                    and job["trigger"]["kind"]=="watch" and job["trigger"]["pattern"].lower().endswith(".csv"),
                    "Recurring inputs require a single lookup, watched CSV pattern and exact column list including the ID.")
    if "inputs" in p:
        require(job["trigger"]["kind"]=="watch","Input selection applies to folder watches.")
    pauses = p.get("pauseBefore",[])
    require(isinstance(pauses,list) and all(integer(i,1,len(job["steps"])) for i in pauses),
            "Choose step numbers for review.")
    if p.get("inputs")=="combine":
        require(job["trigger"]["kind"]=="watch" and job["steps"][0]["op"]=="combine"
                and job["steps"][0]["folder"]==job["trigger"]["folder"]
                and job["steps"][0]["pattern"]==job["trigger"]["pattern"],
                "Start with Combine using the watched folder and pattern.")


def trial_pin(job):
    return fingerprint([VERSION,sys.executable,sys.version,job])


def passed(db,job,sha=None):
    if sha is not None and any(s["op"] in ("python","sql") for s in job["steps"]):
        return bool(db.execute("""SELECT 1 FROM trials JOIN trial_inputs USING(run)
            WHERE job=? AND pin=? AND completed IS NOT NULL AND sha=?""",
            (job["id"],trial_pin(job),sha)).fetchone())
    return bool(db.execute("SELECT 1 FROM trials WHERE job=? AND pin=? AND completed IS NOT NULL",
                           (job["id"],trial_pin(job))).fetchone())


def permission(job,index):
    p=job.get("policy",{})
    if index in p.get("pauseBefore",[]):
        return "ask"
    return p.get("permissions",{}).get(str(index),"ask")


def keys(job,sha,manifest):
    p=job.get("policy",{})
    for i,s in enumerate(job["steps"],1):
        if s["op"] in RISK|{"monitor"} or i in p.get("pauseBefore",[]) or str(i) in p.get("permissions",{}):
            choice = permission(job,i)
            yield i,choice,fingerprint([trial_pin(job),i,manifest,"schema" if choice=="inputs" else sha])


def check_source(job,source,staged=None):
    p=job.get("policy",{})
    if "inputs" not in p.get("permissions",{}).values():
        return
    from .store import regular
    t=job["trigger"]
    path=regular(source)
    require(path.parent==Path(t["folder"]) and path.match(t["pattern"]) and path.suffix.lower()==".csv",
            "Choose an input from the approved folder and pattern.")
    with (staged or path).open(encoding="utf-8-sig",newline="") as file:
        require(next(csv.reader(file,strict=True),None)==p["columns"],"CSV columns changed. Review the input rule.")


def schedule(store,row,job,now):
    """Journal missing slots before advancing the cursor. Recover a crash between enqueue and linking."""
    t = job["trigger"]
    p = job.get("policy",{})
    recovery = p.get("missed","latest" if t.get("catchup",True) else "skip")
    ident,anchor,last = row["id"],row["anchor"],row["last"]
    latest=due_time(t,now,anchor)
    if latest>last:
        slots=[]
        while last<latest and len(slots)<2048:
            due=next_time(t,last,anchor)
            if due<=last or due>now:
                break
            missed=now-due>=60
            status="due"
            if recovery=="latest" and due<latest:
                status="missed"
            elif missed and recovery in ("ask","skip"):
                status="choose" if recovery=="ask" else "skipped"
            slots.append((ident,anchor,due,datetime.fromtimestamp(due).date().isoformat(),status))
            last=due
        with store.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("UPDATE jobs SET last=? WHERE id=? AND anchor=? AND last=? AND enabled=1",
                              (last,ident,anchor,row["last"])).rowcount:
                return
            if recovery=="latest":
                # A previous slot may be waiting for connectivity or approval. Only
                # replace work which never started. Preserve human-requested backfills.
                if job["version"]==2:
                    pending=db.execute("""SELECT o.run FROM occurrences o JOIN runs r ON o.run=r.id
                         WHERE o.job=? AND o.anchor=? AND o.state='queued' AND o.due<?
                         AND r.status IN ('queued','review') AND r.started IS NULL""",
                         (ident,anchor,latest)).fetchall()
                    for prior in pending:
                        db.execute("""UPDATE runs SET event='replaced/'||id,status='cancelled',finished=?,
                                   message='Replaced by a newer scheduled date.' WHERE id=?""",(now,prior[0]))
                        db.execute("UPDATE occurrences SET state='missed',run=NULL WHERE run=?",(prior[0],))
                db.execute("UPDATE occurrences SET state='missed' WHERE job=? AND anchor=? AND state='due' AND due<?",
                           (ident,anchor,latest))
            db.executemany("INSERT OR IGNORE INTO occurrences VALUES(?,?,?,?,?,NULL)",slots)
            if recovery=="all":
                db.execute("""UPDATE occurrences SET state='choose' WHERE job=? AND anchor=? AND state='due'
                    AND due NOT IN (SELECT due FROM occurrences WHERE job=? AND anchor=? AND state='due'
                                    ORDER BY due DESC LIMIT ?)""",(ident,anchor,ident,anchor,p.get("limit",10)))
    with store.db() as db:
        slot=db.execute("""SELECT * FROM occurrences WHERE job=? AND anchor=? AND state IN ('due','recover')
                          ORDER BY state='recover' DESC,due LIMIT 1""",(ident,anchor)).fetchone()
    if not slot:
        return
    if p.get("deadline") and now-slot["due"]>=60*p["deadline"] and slot["state"]=="due":
        with store.db() as db:
            db.execute("UPDATE occurrences SET state='expired' WHERE job=? AND anchor=? AND due=? AND state='due'",
                       (ident,anchor,slot["due"]))
        return
    event="time/"+str(slot["due"])
    store.queue(ident,event=event,expected=job,now=now)
    with store.db() as db:
        run=db.execute("SELECT id FROM runs WHERE job=? AND event=?",(ident,event)).fetchone()
        if run:
            db.execute("UPDATE occurrences SET run=?, state=CASE WHEN state IN ('recover','manual') THEN 'manual' ELSE 'queued' END WHERE job=? AND anchor=? AND due=?",
                       (run[0],ident,anchor,slot["due"]))


def ready_date(db,run,job,now):
    if not (run["event"] or "").startswith("time/"):
        return True
    slot=db.execute("SELECT * FROM occurrences WHERE run=?",(run["id"],)).fetchone()
    if not slot or slot["state"]=="manual":
        return True
    p=job.get("policy",{})
    t=job["trigger"]
    if p.get("deadline") and now-slot["due"]>=60*p["deadline"]:
        db.execute("UPDATE runs SET status='expired',finished=?,message='Report deadline passed.' WHERE id=?",
                   (now,run["id"]))
        return False
    if p.get("missed","latest" if t.get("catchup",True) else "skip")=="latest":
        return due_time(t,now,slot["anchor"])<=slot["due"]
    return True


def decide(store,ident,due,anchor,skip=False):
    with store.db() as db:
        updated=db.execute("""UPDATE occurrences SET state=? WHERE job=? AND due=? AND anchor=?
                AND state IN ('choose','missed','expired','skipped') AND run IS NULL
                AND EXISTS(SELECT 1 FROM jobs j WHERE j.id=occurrences.job AND j.anchor=occurrences.anchor)""",
                ("skipped" if skip else "recover",ident,due,anchor))
        require(updated.rowcount,"Schedule changed or this date is already accounted for.")


def status(db):
    runs = [dict(r) for r in db.execute("""SELECT o.job,o.due,o.anchor,o.day,o.run,coalesce(r.status,o.state) state
        FROM occurrences o JOIN jobs j ON j.id=o.job AND j.anchor=o.anchor LEFT JOIN runs r ON o.run=r.id
        ORDER BY o.state='choose' DESC,o.due DESC LIMIT 200""")]
    waiting = {r["run"]:dict(r) for r in db.execute("""SELECT w.* FROM waits w JOIN runs r ON r.id=w.run
                                 WHERE r.status IN ('queued','review')""")}
    tested=[r["id"] for r in db.execute("SELECT id,spec FROM jobs") if passed(db,json.loads(r["spec"]))]
    return dict(occurrences=runs,waiting=waiting,tested=tested)

def candidate(path):
    return path.is_file() and not path.name.startswith((".","~")) and path.suffix.lower() not in (
        ".part",".tmp",".crdownload",".download",".partial")


def newest(trigger):
    choices=sorted(((p.stat().st_mtime_ns,p) for p in Path(trigger["folder"]).glob(trigger["pattern"])
                    if candidate(p)),reverse=True)
    require(choices,"No complete matching file yet.")
    require(len(choices)==1 or choices[0][0]!=choices[1][0],"Two newest files have the same time. Choose one explicitly.")
    return choices[0][1]

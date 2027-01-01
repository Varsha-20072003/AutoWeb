"""Readiness checks before launch. No connectivity retry after the worker starts."""
import ctypes as c
import json
import os
from pathlib import Path
import shutil
import socket
import time
from urllib.parse import urlsplit

from .everyday import BROWSER, passed
from .model import require, web_url

DELAYS=(60,120,300,600,1800)
ATTENTION="Ready for you. Starting this task can open a window or use your keyboard."


def visible(job):
    return job.get("policy",{}).get("mode")!="silent" and any(
        s["op"] in BROWSER|{"desktop","python"} for s in job["steps"])


def silent_locked(job):
    if job["version"]!=2:
        return False
    p=job.get("policy",{})
    return p.get("mode")=="silent" and p.get("locked") is True


def targets(job):
    sites=set()
    for s in job["steps"]:
        if s["op"] in BROWSER:
            origin=web_url(s["flow"]["url"] if s["op"]=="web" else s["url"])
            addr=urlsplit(origin)
            sites.add((addr.hostname,addr.port or (443 if addr.scheme=="https" else 80)))
    return sites


def initial_wait(db,rid,job,now):
    network=job.get("policy",{}).get("network",True) and targets(job)
    reason="Checking the approved site." if network else ATTENTION if visible(job) else ""
    db.execute("INSERT INTO waits(run,reason,wake) VALUES(?,?,?)",(rid,reason,now if network else -1))


def quiet(db,now):
    from .store import in_window
    row=db.execute("SELECT value FROM settings WHERE key='preferences'").fetchone()
    p=json.loads(row[0]) if row else {}
    return p.get("dnd") or (p.get("quiet") and in_window(p["quiet"],now))


def permitted(db,run,job,unlocked,now):
    trial=(run["event"] or "").startswith("trial/")
    if not trial and not passed(db,job,run["sha"]):
        return False
    wait=db.execute("SELECT * FROM waits WHERE run=?",(run["id"],)).fetchone()
    if not wait or wait["wake"]>=0:
        return False
    if not unlocked and (trial or visible(job) or targets(job) and not silent_locked(job)):
        if wait["allowed"]:
            db.execute("UPDATE waits SET allowed=0,reason=? WHERE run=?",(ATTENTION,run["id"]))
        return False
    if job.get("policy",{}).get("network",True) and targets(job) and (not visible(job) or wait["allowed"]>now):
        # A successful check before sleep or a long queue is no longer reliable.
        stamp=db.execute("SELECT checked FROM connectivity WHERE run=?",(run["id"],)).fetchone()
        if not stamp or now-stamp[0]>60 or stamp[0]-now>120:
            db.execute("UPDATE waits SET wake=?,reason='Checking the approved site.' WHERE run=?",(now,run["id"]))
            return False
    if visible(job):
        if quiet(db,now):
            if wait["allowed"]:
                db.execute("UPDATE waits SET allowed=0, reason=? WHERE run=?",(ATTENTION,run["id"]))
            return False
        if wait["allowed"]<=now or wait["allowed"]>now+30:
            if wait["reason"]!=ATTENTION:
                db.execute("UPDATE waits SET reason=?,allowed=0 WHERE run=?",(ATTENTION,run["id"]))
            return False
    return True


def respond(store,rid,action):
    require(action in ("start","later","recheck"),"Choose Start now, Postpone or Check now.")
    with store.db() as db:
        db.execute("BEGIN IMMEDIATE")
        r=db.execute("""SELECT r.spec,w.* FROM waits w JOIN runs r ON r.id=w.run
                       WHERE r.id=? AND r.status='queued'""",(rid,)).fetchone()
        require(r,"This run is no longer waiting.")
        now=time.time()
        if action=="start":
            require(not quiet(db,now),"Wait for quiet hours to end or turn off Do not disturb.")
            require(r["wake"]<0 and visible(json.loads(r["spec"])),"Wait for readiness checks.")
            db.execute("UPDATE waits SET allowed=?, reason='Starting when available' WHERE run=?",(now+30,rid))
        else:
            db.execute("UPDATE waits SET allowed=0,wake=?,reason=? WHERE run=?",
                       (now+900 if action=="later" else now,"Postponed" if action=="later" else "Checking",rid))


def online(site):
    try:
        with socket.create_connection(site,timeout=3):
            return True
    except OSError:
        return False


def scan(store,now=None,*,closing=None):
    simulated=now is not None
    now=time.time() if now is None else now
    with store.db() as db:
        rows=db.execute("""SELECT r.spec,w.* FROM waits w JOIN runs r ON r.id=w.run
                JOIN jobs j ON r.job=j.id WHERE r.status='queued' AND (j.enabled OR r.event LIKE 'trial/%')
                AND w.wake>=0 AND w.wake<=? ORDER BY w.wake LIMIT 8""",(now,)).fetchall()
    cached={}
    for row in rows:
        if closing and closing.is_set():
            return
        job=json.loads(row["spec"])
        reason=""
        if job.get("policy",{}).get("network",True):
            for site in targets(job):
                if closing and closing.is_set():
                    return
                if site not in cached:
                    cached[site]=online(site)
                if not cached[site]:
                    reason="Site unreachable. Check your connection or VPN."
                    break
        n=row["attempts"]
        checked=now if simulated else time.time()
        with store.db() as db:
            updated=db.execute("""UPDATE waits SET wake=?,attempts=?,reason=? WHERE run=? AND wake=?""",
                       (checked+DELAYS[min(n,4)] if reason else -1,n+1 if reason else 0,
                        reason or (ATTENTION if visible(job) else ""),row["run"],row["wake"]))
            if updated.rowcount and not reason:
                db.execute("INSERT OR REPLACE INTO connectivity VALUES(?,?)",(row["run"],checked))


def preferences(store,values=None):
    base=dict(mode="adaptive",quiet="",dnd=False,backup="",errors=False)
    if values is None:
        return {**base,**(store.setting("preferences") or {})}
    require(isinstance(values,dict) and set(values)<=base.keys(),"Check preferences.")
    v={**preferences(store),**values}
    import re
    require(v["mode"] in ("adaptive","light","fast") and all(type(v[k]) is bool for k in ("dnd","errors"))
            and isinstance(v["backup"],str) and isinstance(v["quiet"],str) and (not v["quiet"] or re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d-(?:[01]\d|2[0-3]):[0-5]\d",v["quiet"])),
            "Check speed or quiet hours. Use HH:MM-HH:MM.")
    if "backup" in values:
        from .vault import discover
        folder=v["backup"]
        items=discover(store,folder) if folder else []
        with store.db() as db:
            owned={r[0] for r in db.execute("SELECT path FROM backups")}
        imported=[r for r in items if str(Path(folder)/"AutoWeb Backups"/(r["sha"]+".snapshot")) not in owned]
        store.setting("backupIndex",dict(folder=folder,items=imported[:24]))
    return store.setting("preferences",v)


def measure():
    if os.name!="nt":
        return None
    from .desktop import kernel,user
    class Memory(c.Structure):
        _fields_=[("size",c.c_uint32),("load",c.c_uint32),("numbers",c.c_uint64*7)]
    memory=Memory()
    memory.size=c.sizeof(memory)
    power=(c.c_ubyte*12)()
    ticks=[c.c_uint64() for _ in range(3)]
    last=(c.c_uint32*2)(8,0)
    if not (kernel.GlobalMemoryStatusEx(c.byref(memory)) and kernel.GetSystemPowerStatus(power)
            and kernel.GetSystemTimes(*(c.byref(t) for t in ticks)) and user.GetLastInputInfo(last)):
        return None
    return dict(memory=100-memory.load,battery=power[0]==0,low=power[2]<=20 and power[0]==0,
                active=((kernel.GetTickCount()-last[1])&0xffffffff)<90000,
                idle=ticks[0].value,total=ticks[1].value+ticks[2].value)


class Budget:
    def __init__(self):
        self.last=None
        self.cap=None
        self.busy=0
        self.healthy=0
        self.reason=""
        self.next=0
        self.space=True

    def sample(self,store,limit):
        now=time.monotonic()
        if now<self.next:
            return min(limit,self.cap or limit)
        self.next=now+5
        self.space=shutil.disk_usage(store.root).free>=128*1024**2
        self.adjust(limit,preferences(store)["mode"],measure())
        return self.cap

    def adjust(self,limit,mode,reading):
        self.cap=min(self.cap or limit,limit)
        cpu=0
        if reading and self.last and reading["total"]>self.last["total"]:
            cpu=100*(1-(reading["idle"]-self.last["idle"])/(reading["total"]-self.last["total"]))
        self.last=reading
        self.busy=self.busy+1 if cpu>75 else 0
        if not self.space:
            self.reason="Less than 128 MiB free. New work is paused."
            return
        if mode=="light" or (reading and (reading["memory"]<5 or reading["low"])):
            target=1
        elif mode=="adaptive" and reading:
            target=1 if self.busy>=2 or reading["memory"]<15 else min(2,limit) if reading["battery"] or reading["active"] else limit
        else:
            target=limit
        self.healthy=self.healthy+1 if self.cap<target else 0
        if target<=self.cap or self.healthy>=3:
            self.cap=min(self.cap+1,target)
            self.healthy=0
        self.reason="Reduced parallelism" if self.cap<limit else ""

"""Local content-addressed backups. No run database, input bytes, secrets or grants."""
from datetime import datetime
import json
from pathlib import Path
import re
import time

from .model import require, encode, fingerprint, VERSION
from .store import regular


def directory(store,value):
    path=Path(value)
    require(path.is_absolute() and path.is_dir() and not str(path).startswith(("\\\\","//"))
            and not path.resolve().is_relative_to(store.root.resolve()),"Choose an existing local backup folder outside the workspace.")
    require(not any(p.is_symlink() or getattr(p.lstat(),"st_file_attributes",0)&1024 for p in [path,*path.parents]),
            "Choose a backup folder without links.")
    return path


def base(store):
    from .laptop import preferences
    root=directory(store,preferences(store)["backup"])/"AutoWeb Backups"
    root.mkdir(exist_ok=True,mode=0o700)
    return directory(store,root)


def portable(job):
    # Do not store free-form payloads that can contain credentials or business data.
    job=json.loads(encode(job))
    missing=[]
    def scrub(step,keys,prefix):
        for k in keys:
            if step.get(k):
                del step[k]
                missing.append(prefix+k)
    for n,s in enumerate(job["steps"],1):
        scrub(s,("args","value","template","inputs","message","account","contains","equals","subject"),str(n)+".")
        if "url" in s and any(x in s["url"] for x in "?#"):
            scrub(s,("url",),str(n)+".")
        if "flow" in s:
            # Recorded workflows may embed typed values or a private navigation target.
            scrub(s,("flow",),str(n)+".")
    return dict(job=job,reenter=missing)


def atomic(path,data):
    # Exclusive creation prevents a user-owned file from being overwritten.
    with path.open("xb") as f:
        f.write(encode(data).encode("utf-8"))


def read(root,name):
    path=regular(root/name)
    require(path.stat().st_size<=8*1024**2,"Backup item too large.")
    data=json.loads(path.read_bytes())
    require(fingerprint(data)==name.split(".")[0],"Backup integrity check failed.")
    return data


def save(store,automatic=False,now=None):
    now=now or time.time()
    root=base(store)
    today=datetime.fromtimestamp(now).date()
    with store.db() as db:
        if automatic:
            for row in db.execute("SELECT at,path FROM backups ORDER BY at DESC LIMIT 1"):
                if Path(row["path"]).parent==root and datetime.fromtimestamp(row["at"]).date()==today:
                    return
        jobs=[json.loads(row[0]) for row in db.execute("SELECT spec FROM jobs ORDER BY id")]
    manifest=dict(format=1,at=now,version=VERSION,jobs={})
    for job in jobs:
        data=portable(job)
        key=fingerprint(data)
        path=root/(key+".task")
        if not path.exists():
            atomic(path,data)
        read(root,path.name)
        manifest["jobs"][job["id"]]=key
    sha=fingerprint(manifest)
    file=root/(sha+".snapshot")
    atomic(file,manifest)
    with store.db() as db:
        db.execute("INSERT INTO backups VALUES(?,?,?)",(now,str(file),sha))
    prune(store,root)
    return sha


def prune(store,root):
    days,weeks,keep,remove=set(),set(),set(),[]
    with store.db() as db:
        for r in db.execute("SELECT * FROM backups ORDER BY at DESC"):
            path=Path(r["path"])
            if path.parent!=root or not path.exists():
                continue
            data=read(root,path.name)
            day=datetime.fromtimestamp(r["at"]).date()
            week=day.isocalendar()[:2]
            retain=(day not in days and len(days)<14) or (week not in weeks and len(weeks)<8)
            days.add(day)
            weeks.add(week)
            if retain:
                keep.update(data["jobs"].values())
            else:
                remove.append((path,data))
        for path,data in remove:
            for key in set(data["jobs"].values())-keep:
                item=root/(key+".task")
                if item.exists():
                    read(root,item.name)
                    item.unlink()
            path.unlink()
            db.execute("DELETE FROM backups WHERE path=?",(str(path),))


def contents(store,sha):
    root=base(store)
    require(isinstance(sha,str) and re.fullmatch("[0-9a-f]{64}",sha),"Choose a snapshot.")
    manifest=read(root,sha+".snapshot")
    require(manifest["format"]==1,"Unsupported backup.")
    live={j["id"]:j for j in store.state()["jobs"]}
    result=[]
    for ident,key in manifest["jobs"].items():
        require(re.fullmatch("[0-9a-f]{64}",key),"Invalid backup reference.")
        saved=read(root,key+".task")
        require(saved["job"]["id"]==ident,"Unexpected task ID.")
        state="missing"
        if ident in live:
            current={k:v for k,v in live[ident].items() if k not in ("error","enabled")}
            state="same" if fingerprint(portable(current))==key else "changed"
        result.append(dict(**saved,state=state))
    return dict(items=result,localOnly=sorted(set(live)-manifest["jobs"].keys()))


def restore(store,library,sha,selection):
    """Restore as new disabled drafts so dependencies, paths and approvals are reviewed locally."""
    import secrets
    manifest=contents(store,sha)["items"]
    requested={item["job"]["id"] for item in manifest} if selection=="*" else {selection}
    items=[item for item in manifest if item["job"]["id"] in requested]
    require(items and len(items)==len(requested),"Choose a backup task.")
    with store.db() as db:
        db.execute("BEGIN IMMEDIATE")
        for item in items:
            job=item["job"]
            job["id"]=""
            job["name"]=("Restored "+job["name"])[:100]
            job["version"]=2
            db.execute("INSERT INTO drafts VALUES(?,?,?,?,?)",(secrets.token_hex(16),1,time.time(),job["name"],
                encode(dict(job=job,original=None,revision=None))))
    return len(items)

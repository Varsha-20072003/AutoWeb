"""Studio controls shared with the local operator APIs."""
from pathlib import Path
import time

from . import laptop, feedback, quality, vault, everyday
from .model import require, ROOT


def status(runner):
    store=runner.store
    prefs=laptop.preferences(store)
    snapshots=vault.catalogue(store,prefs["backup"])
    with store.db() as db:
        linked=[r[0] for r in db.execute("SELECT job FROM routes")]
        replies={r["run"]:r["state"] for r in db.execute("SELECT * FROM feedback ORDER BY at DESC LIMIT 100")}
    return dict(preferences=prefs,backups=snapshots,linked=linked,feedback=replies,
        budget=dict(workers=runner.budget.cap or runner.limits["workers"],reason=runner.budget.reason),
        lessons=store.setting("lessons") or [])


def dispatch(app,data):
    runner,store=app.runner,app.store
    op,ident=data["op"],data.get("id")
    if op in ("compareReports","downloadReport","archiveReport"):
        from .reports import report_action
        return report_action(store,op,data)
    if op=="terms":
        return store.setting("designerTerms") or ""
    if op=="columns":
        import csv
        line=data["line"]
        require(isinstance(line,str) and len(line)<=65535 and "\n" not in line and "\r" not in line,
                "Choose a single header row up to 64 KiB.")
        try:
            fields=next(csv.reader([line],strict=True,delimiter="\t" if data.get("tsv") else ","))
        except csv.Error:
            raise ValueError("Check the header quotes.") from None
        require(0<len(fields)<=256 and len(fields)==len(set(fields)) and all(
            f.strip() and len(f)<=256 for f in fields),"Choose up to 256 unique column headers.")
        return fields
    if op=="sampleRows":
        return sample_rows(store,data["job"])
    if op=="preferences":
        result=laptop.preferences(store,data["values"])
        runner.budget.next=runner.next_backup=0
    elif op=="master":
        return (ROOT/"docs"/"Copilot-Designer.md").read_text(encoding="utf-8")
    elif op=="lesson":
        require(isinstance(ident,str) and ident.isdigit() and int(ident)<10,"Choose a lesson.")
        return store.setting("lessons",sorted(set(store.setting("lessons") or [])|{ident}))
    elif op=="backup":
        return vault.save(store)
    elif op=="preview":
        return vault.contents(store,ident)
    elif op=="restore":
        return vault.restore(store,app.library,ident,data["selection"])
    elif op=="destination":
        return feedback.destination(store,ident)
    elif op=="link":
        return feedback.link(store,ident,data.get("enable") is True,data.get("pin"))
    elif op=="report":
        return quality.reports(store,ident)
    elif op in ("accept","dismiss"):
        quality.resolve(store,ident,op=="accept")
    elif op in ("recover","skip"):
        everyday.decide(store,ident,data["due"],data["anchor"],op=="skip")
    elif op in ("start","later","recheck"):
        laptop.respond(store,ident,op)
    elif op=="test":
        rid=store.queue(ident,trial=True)
        require(rid,"Finish the outstanding run before another test.")
        runner.wake.set()
        return store.get(rid)["status"]
    else:
        raise ValueError("Unknown control.")
    runner.wake.set()
    return True


def notice(store,boot):
    from .store import in_window
    prefs=laptop.preferences(store)
    if prefs["dnd"] or prefs["quiet"] and in_window(prefs["quiet"],time.time()):
        return
    with store.db() as db:
        rows=db.execute("""SELECT r.id, r.status, r.spec,w.reason
            FROM runs r LEFT JOIN waits w ON w.run=r.id
            WHERE (r.created>=? OR r.finished>=?) AND (r.status IN ('done','held','review','failed','expired','uncertain')
              OR (r.status='queued' AND w.reason=? AND w.allowed<=?))
            AND NOT EXISTS(SELECT 1 FROM notices WHERE run=r.id AND status=r.status)
            ORDER BY r.created DESC LIMIT 40""",(boot,boot,laptop.ATTENTION,time.time())).fetchall()
        if not rows:
            return
        import json
        db.executemany("INSERT OR IGNORE INTO notices VALUES(?,?,?)",[(r["id"],r["status"],time.time()) for r in rows])
        visible=[r for r in rows if r["status"]!="done" or json.loads(r["spec"]).get("policy",{}).get("notify",True)]
        if visible:
            done=sum(r["status"]=="done" for r in visible)
            return f"{done} completed, {len(visible)-done} need attention. Open Studio for details."

def sample_rows(store,job):
    """Local data preview never creates a worker or calls a user-defined action."""
    from itertools import islice
    from datetime import date
    from .actions import transform,table
    from .store import regular
    from ..common import iter_data
    spec=store.prepare(dict(version=1,id="preview",name="Preview",trigger={"kind":"manual"},
                            steps=job["steps"],source=job.get("source","")))
    first,*rest=spec["steps"]
    if first["op"]=="sample":
        rows=[{"region":"North","amount":"25"},{"region":"South","amount":"12"},{"region":"North","amount":"11"}]
    else:
        require(first["op"]=="read","Start with sample rows or a single input file.")
        path=regular(spec["source"])
        require(path.suffix.lower() in (".csv",".tsv",".xlsx",".jsonl") and path.stat().st_size<=8*1024**2,
                "Preview a local table up to 8 MiB.")
        source=table(path,first.get("sheet")) if path.suffix.lower()==".xlsx" else iter_data(path)
        rows=list(islice(source,100))
    for s in rest:
        if s["op"]=="quality":
            quality.check(rows,s,date.today())
        else:
            require(s["op"] in ("filter","map","calculate","sort","group","validate","clean"),
                    "Preview only transforms local rows.")
            rows=transform(rows,s)
    return dict(count=len(rows),sample=[{k[:100]:str(v)[:200] for k,v in islice(row.items(),25)}
                                        for row in rows[:20]])

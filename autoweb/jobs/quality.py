"""Report validation and isolation. Never submit a downstream action from a hold."""
from datetime import date
from decimal import Decimal, InvalidOperation
from statistics import median
from pathlib import Path
import json
import time

from .model import fingerprint, require
from .store import digest


def check(rows,s,day):
    numbers=[v.strip() for v in s.get("numbers","").split(",") if v.strip()]
    total=s.get("total")
    if total and total not in numbers:
        numbers.append(total)
    require(rows,"The report is empty.")
    amount=Decimal(0)
    try:
        for row in rows:
            if s.get("date"):
                require(date.fromisoformat(str(row.get(s["date"])))==day,"Unexpected report date.")
            for k in numbers:
                value=Decimal(str(row.get(k)))
                require(value.is_finite() and abs(value.adjusted())<100,"Unexpected numeric value.")
                if k==total:
                    amount+=value
        if total:
            require(amount==Decimal(str(s["equals"])),"Report total does not reconcile.")
    except (InvalidOperation,KeyError,ValueError) as error:
        raise ValueError("Check the report dates, numeric columns and expected total.") from error


def inspect(store,rid,job,output,count,step):
    if job["version"]!=2 or not job.get("policy",{}).get("anomaly",True):
        return False
    if not output or count is None:
        return False
    pin=fingerprint([job,step])
    threshold=job.get("policy",{}).get("threshold",50)
    with store.db() as db:
        prior=[r[0] for r in db.execute("""SELECT m.rows FROM volumes m JOIN runs r ON m.run=r.id
            WHERE m.pin=? AND m.accepted=1 AND r.status='done' AND coalesce(r.event,'') NOT LIKE 'trial/%'
            ORDER BY m.at DESC LIMIT 10""",(pin,))]
        avg=median(prior) if len(prior)>=5 else None
        hold=avg is not None and abs(count-avg)*100>=threshold*max(1,avg)
        db.execute("INSERT OR REPLACE INTO volumes VALUES(?,?,?,?,?)",(rid,pin,count,int(not hold),time.time()))
        db.execute("INSERT OR REPLACE INTO metrics VALUES(?,?,?,?,?)",(rid,pin,count,int(not hold),time.time()))
    if hold:
        sha=digest(output)
        with store.db() as db:
            db.execute("INSERT OR REPLACE INTO artifacts VALUES(?,?)",(rid,sha))
        store.finish(rid,"held",f"Unusual volume. {count} rows against a median of {avg:g}. Check before release.",output)
    return hold


def resolve(store,rid,accept):
    run=store.get(rid)
    require(run["status"]=="held","This report was already reviewed.")
    if accept:
        with store.db() as db:
            token=db.execute("SELECT sha FROM artifacts WHERE run=?",(rid,)).fetchone()
        require(token and digest(run["output"])==token[0],"The held report changed.")
    job=json.loads(run["spec"])
    complete=run["step"]==len(job["steps"])
    status="done" if accept and complete else "cancelled"
    message=("Accepted after review." if status=="done" else
             "Report retained. Remaining actions were not executed. Review effects before another run.")
    with store.db() as db:
        db.execute("BEGIN IMMEDIATE")
        require(db.execute("UPDATE runs SET status=?,message=? WHERE id=? AND status='held'",
                           (status,message,rid)).rowcount,"Review is no longer current.")
        if status=="done":
            db.execute("UPDATE trials SET completed=? WHERE run=?",(time.time(),rid))
        db.execute("UPDATE volumes SET accepted=? WHERE run=?",(int(status=="done"),rid))
        db.execute("UPDATE metrics SET accepted=? WHERE run=?",(int(status=="done"),rid))


def reports(store,rid):
    from ..tools.rows import iter_data
    from .store import regular
    from itertools import islice
    run=store.get(rid)
    require(run["status"] in ("done","held"),"Only completed and held outputs are available.")
    path=regular(run["output"])
    require(path.is_relative_to(store.root/"Output") and path.parent.name.endswith("-"+rid)
            and path.stat().st_size<=8*1024**2,"Preview supports generated reports up to 8 MiB.")
    if path.suffix.lower()==".xlsx":
        from ..tools.sheets import read_sheet
        try:
            rows=read_sheet(path,"Data")
        except (KeyError,ValueError):
            rows=read_sheet(path,"Summary")
    else:
        require(path.suffix.lower() in (".jsonl",".csv",".tsv"),"Open this report locally.")
        rows=iter_data(path)
    return [{k[:100]:str(v)[:200] for k,v in islice(r.items(),25)} for r in islice(rows,20)]

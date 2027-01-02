"""Date-bound report inputs and verified local progress. Never replay external actions."""
from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import json
import re

from .model import DATA, encode, fingerprint, require

SCHEMA = """
CREATE TABLE IF NOT EXISTS report_days(run TEXT PRIMARY KEY, day TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS named_files(run TEXT, name TEXT, path TEXT, sha TEXT, PRIMARY KEY(run,name));
CREATE TABLE IF NOT EXISTS row_sets(run TEXT PRIMARY KEY, pin TEXT, payload TEXT);
CREATE INDEX IF NOT EXISTS row_sets_pin ON row_sets(pin);
CREATE TABLE IF NOT EXISTS progress(run TEXT PRIMARY KEY, step INTEGER, sha TEXT);
"""


def threshold(value):
    try:
        number=Decimal(str(value))
    except InvalidOperation:
        raise ValueError("Choose a numeric highlighting threshold.") from None
    require(number.is_finite() and abs(number.adjusted())<100,"Choose a finite highlighting threshold.")
    return str(number)


def bindings(values):
    require(isinstance(values,dict) and len(values)<=32,"Supply up to 32 named date or integer parameters.")
    for key,value in values.items():
        require(isinstance(key,str) and re.fullmatch("[a-z][a-z0-9_]{0,39}",key),"Use a simple parameter name.")
        if type(value) is int and abs(value)<2**53:
            continue
        require(isinstance(value,str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",value),
                "Use a whole number or ISO date as a SQL parameter.")
        date.fromisoformat(value)


def render_sql(text, day, values, holidays=()):
    bindings(values)
    previous=day-timedelta(days=1)
    excluded=set(holidays)
    while previous.weekday()>4 or previous.isoformat() in excluded:
        previous-=timedelta(days=1)
    dates={"today":day, "yesterday":day-timedelta(days=1), "previous_business_day":previous,
           "month_end":day.replace(day=monthrange(day.year,day.month)[1]),
           "previous_month_end":day.replace(day=1)-timedelta(days=1)}
    for key,value in dates.items():
        text=text.replace("{{"+key+"}}",value.isoformat())
    for key,value in values.items():
        tag="{{param."+key+"}}"
        require(tag in text,"An approved parameter is missing from the SQL template.")
        text=text.replace(tag,str(value) if type(value) is int else "DATE '"+value+"'")
    require("{{param." not in text,"Supply all SQL parameter values before submitting.")
    return text


def batch(db,job,anchor,trial=False):
    """Pair unused completions, keeping the original local day across late runs and retries."""
    tasks=job["trigger"]["jobs"]
    dated=job["trigger"].get("pairBy")=="date"
    slots=",".join("?" for _ in tasks)
    rows=db.execute(f"""SELECT r.id,r.job,r.output,
          coalesce(d.day,o.day,date(r.created,'unixepoch','localtime')) AS report_day
        FROM runs r LEFT JOIN report_days d ON d.run=r.id LEFT JOIN occurrences o ON o.run=r.id
        WHERE r.job IN ({slots}) AND r.status='done' AND coalesce(r.event,'') NOT LIKE 'copilot/%'
        AND (? OR (r.finished>=? AND coalesce(r.event,'') NOT LIKE 'trial/%'
          AND NOT EXISTS(SELECT 1 FROM links WHERE parent=r.id AND child=?)))
        ORDER BY {"report_day DESC," if trial and dated else "report_day ASC," if dated else ""}r.finished {'DESC' if trial else 'ASC'},r.rowid""",
        (*tasks,trial,anchor,job["id"]))
    days={}
    for row in rows:
        key=row["report_day"] if dated else ""
        group=days.setdefault(key,{})
        group.setdefault(row["job"],row)
        if len(group)==len(tasks):
            return [group[k] for k in tasks],key,[]
    if days:
        day=next(iter(days))
        return [],day,[k for k in tasks if k not in days[day]]
    return [],"",tasks


def collect_inputs(store,rows):
    from .store import digest,regular
    files={}
    for row in rows:
        path=regular(row["output"])
        require(path.is_relative_to(store.root/"Output") and path.parent.name.endswith("-"+row["id"])
                and path.suffix.lower() in DATA and str(path) not in files,
                "Each prerequisite must produce its own local table.")
        with store.db() as db:
            receipt=db.execute("SELECT sha FROM artifacts WHERE run=?",(row["id"],)).fetchone()
        require(receipt and receipt[0]==digest(path),"A prerequisite report changed or lacks a receipt. Check its history.")
        files[str(path)]=receipt[0]
    return files


def delta(store,run,rows,key,column=None):
    """Keep row hashes and the optional numeric comparison value only after success."""
    from .actions import index,amount
    require(len(rows)<=100000,"Use disk-backed Match for more than 100,000 rows.")
    mapping=index(rows,key)
    require(not column or all(not {"previous_value","difference","change"} & r.keys() for r in rows),
            "Reserve previous_value, difference and change for the comparison.")
    pin=fingerprint(json.loads(run["spec"]))
    with store.db() as db:
        prior=db.execute("""SELECT s.payload FROM row_sets s JOIN runs r ON r.id=s.run
                     WHERE s.pin=? AND r.status='done' AND coalesce(r.event,'') NOT LIKE 'trial/%'
                     ORDER BY r.finished DESC,r.rowid DESC LIMIT 1""",(pin,)).fetchone()
    before=json.loads(prior[0]) if prior else {}
    result=[]
    current={}
    for identity,row in mapping.items():
        token=fingerprint(identity)
        value=threshold(row.get(column)) if column else None
        current[token]=[fingerprint(row),value]
        prior=before.get(token)
        if prior!=current[token]:
            if column:
                row={**row,"previous_value":prior[1] if prior else "",
                     "difference":str(amount(value)-amount(prior[1])) if prior else "",
                     "change":"changed" if prior else "added"}
            result.append(row)
    payload=encode(current)
    with store.db() as db:
        db.execute("INSERT INTO row_sets VALUES(?,?,?)",(run["id"],pin,payload))
    return result


def checkpoint(store,run,step,rows):
    from .store import digest
    content=json.dumps(rows,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()
    require(len(content)<=32*1024**2,"Choose a smaller local checkpoint (32 MiB maximum).")
    folder=store.root/"Processing"/run["id"]
    folder.mkdir(mode=0o700,exist_ok=True)
    path=folder/f"progress-{step}.json"
    with path.open("xb") as f:
        f.write(content)
    sha=digest(path)
    with store.db() as db:
        db.execute("INSERT OR REPLACE INTO progress VALUES(?,?,?)",(run["id"],step,sha))
        db.execute("INSERT INTO checkpoints VALUES(?,?,?)",(run["id"],step,encode({"localRows":len(rows)})))


def resume(store,run,job):
    from .store import regular
    import hashlib
    if not (run["event"] or "").startswith("retry/") or not any(s["op"]=="checkpoint" for s in job["steps"]):
        return 0,[]
    parent=store.get(run["event"][6:])
    require(parent["approval"]==run["approval"] and parent["spec"]==run["spec"],
            "Inputs, software or approval changed. Start a fresh run.")
    with store.db() as db:
        row=db.execute("SELECT * FROM progress WHERE run=?",(parent["id"],)).fetchone()
    if not row:
        return 0,[]
    step=row["step"]
    path=regular(store.root/"Processing"/parent["id"]/f"progress-{step}.json")
    with path.open("rb") as stream:
        raw=stream.read(32*1024**2+1)
    require(job["steps"][step-1]["op"]=="checkpoint" and hashlib.sha256(raw).hexdigest()==row["sha"],
            "Local checkpoint changed. Start a fresh run.")
    return step,json.loads(raw)

def verified_output(store,rid,key=None):
    """Resolve only generated tables by receipt, never a client-supplied path."""
    from .store import digest,regular
    run=store.get(rid)
    require(run["status"]=="done","Only successful reports are available here.")
    with store.db() as db:
        if key:
            receipt=db.execute("SELECT sha,path FROM named_files WHERE run=? AND name=?",(rid,key)).fetchone()
        else:
            receipt=db.execute("SELECT sha FROM artifacts WHERE run=?",(rid,)).fetchone()
    require(receipt,"Missing file receipt. Inspect the original folder locally.")
    path=regular(receipt["path"] if key else run["output"])
    require(path.is_relative_to(store.root/"Output") and path.parent.name.endswith("-"+rid)
            and path.suffix.lower() in DATA and path.stat().st_size<=8*1024**2,
            "Choose a generated table up to 8 MiB. Use the folder for larger files.")
    require(digest(path)==receipt["sha"],"The report changed. Inspect the local copy.")
    return path,receipt["sha"]


def report_action(store,op,data):
    from .store import digest
    from .actions import index,table
    import base64
    import hashlib
    rid=data["id"]
    path,sha=verified_output(store,rid,data.get("key"))
    if op=="compareReports":
        other,old_sha=verified_output(store,data["other"])
        column=data["column"]
        require(other!=path and isinstance(column,str) and column.strip(),"Choose another report and a unique ID column.")
        def load(p):
            return index(table(p,"Data" if p.suffix.lower()==".xlsx" else None),column)
        current=load(path)
        previous=load(other)
        require(digest(path)==sha and digest(other)==old_sha,"One report changed during comparison.")
        return dict(added=len(current.keys()-previous.keys()),removed=len(previous.keys()-current.keys()),
                    changed=sum(current[k]!=previous[k] for k in current.keys() & previous.keys()))
    raw=path.read_bytes()
    require(hashlib.sha256(raw).hexdigest()==sha,"The report changed. Inspect the local copy.")
    if op=="archiveReport":
        target=store.root/"Archive"/(rid+"-"+path.name)
        with target.open("xb") as f:
            f.write(raw)
        return str(target)
    require(op=="downloadReport","Unknown report command.")
    return dict(name=path.name,body=base64.b64encode(raw).decode("ascii"))

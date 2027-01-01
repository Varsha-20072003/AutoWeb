"""Optional, locally scoped CSV projection for an individually verified web chat."""
import re
import secrets

from ..tools.rows import iter_data, write_rows
from ..tools.sheets import read_sheet
from .model import integer, require
from .store import digest, regular


def permission(job, columns, maximum):
    if not columns:
        return None
    if isinstance(columns,str):
        columns = [c.strip() for c in columns.split(",")]
    require(isinstance(columns,list) and 1<=len(columns)<=32 and
            all(isinstance(k,str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}",k) for k in columns)
            and len({k.casefold() for k in columns})==len(columns) and integer(maximum,1,10000),
            "Choose distinct column names and a return limit from 1 to 10,000 rows.")
    step = job["steps"][-1]
    require(step["op"]=="lookup" or step["op"]=="export" and step["name"].lower().endswith(".csv"),
            "File return requires a lookup or a final CSV export.")
    require(not any(s["op"] in ("guard","if_rows") for s in job["steps"]), "Use an unconditional export for file return.")
    return dict(columns=columns,maximum=maximum)


def prepare(store, rid, policy, dest):
    """Only derive a new CSV from the worker's exact output. Never upload the source."""
    run = store.get(rid)
    require(run["status"]=="done" and run["event"].startswith("copilot/"),"No verified conversation result.")
    path = regular(run["output"])
    require(path.is_relative_to(store.root/"Output") and path.parent.name.endswith("-"+rid)
            and path.suffix.lower() in (".csv",".xlsx") and path.stat().st_size<=8*1024**2,
            "Review the generated file locally. File return supports up to 8 MiB.")
    with store.db() as db:
        receipt = db.execute("SELECT sha FROM artifacts WHERE run=?",(rid,)).fetchone()
    require(receipt and digest(path)==receipt[0],"Result changed. Nothing uploaded.")
    rows = read_sheet(path,"Data") if path.suffix.lower()==".xlsx" else iter_data(path)
    def project():
        for i,row in enumerate(rows,1):
            require(i<=policy["maximum"],"The result exceeds the permitted number of rows.")
            require(all(k in row for k in policy["columns"]), "Check permitted column names.")
            yield {k:row[k] for k in policy["columns"]}
    count = write_rows(dest,project(),safe_csv=True)
    require(count and digest(path)==receipt[0] and dest.stat().st_size<=2*1024**2,
            "Return file missing, changed or larger than 2 MiB.")
    return digest(dest)


def send_file(channel, message, expected, current, *, store=None, rid=None, policy=None):
    """An upload is already a disclosure. Do not retry after any failure."""
    dest = channel.outbox/("report-"+secrets.token_hex(8)+".csv")
    try:
        if store is None:
            dest.write_text("example\nsynthetic\n",encoding="utf-8")
            sha = digest(dest)
        else:
            sha = prepare(store,rid,policy,dest)
        require(channel.read()==expected and not expected["draft"] and expected["complete"] and current(),
                "Verify the latest private reply and empty draft.")
        channel.verify()
        control = channel.one("file")
        require(digest(dest)==sha and current(),"Result changed or sharing stopped.")
        control.upload(dest.name,approval="summary")
        channel.page.wait_for(channel.controls["attachment"])
        channel.uploaded = dest.name
        channel.send(message,expected,current)
        channel.uploaded = None
        return dest.name
    finally:
        dest.unlink(missing_ok=True)

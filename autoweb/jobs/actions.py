"""Run one immutable job snapshot in a separate worker. No shell or eval steps."""
from datetime import datetime
from decimal import Decimal, InvalidOperation
import json
import operator
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from ..common import iter_data, read_data, write_data, write_rows, write_workbook
from ..sync_api import Browser
from . import inputs, large, quality, reports
from .model import DATA, RISK, filename, fingerprint, integer, require, validate, web_url
from .store import Store, digest, grant, regular


def table(path, sheet=None):
    path = regular(path)
    require(path.suffix.lower() in DATA, "Choose a supported table.")
    data = read_data(path, sheet=sheet or None)
    require(isinstance(data,list) and all(isinstance(r,dict) for r in data), "Expected a list of records.")
    return data


def index(rows, key):
    result = {}
    for r in rows:
        require(key in r and r[key] is not None and str(r[key]).strip() and r[key] not in result,
                "Missing or duplicate key. Check the ID column.")
        result[r[key]] = r
    return result


def amount(value):
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        raise ValueError("Expected a numeric value.") from None
    require(number.is_finite(), "Expected a finite number. Check the amount column.")
    return number


def combine(files,sheet=None):
    # Each row is checked once, even when merging many daily reports.
    rows = []
    for path in files:
        chunk = table(path,sheet if path.suffix.lower()==".xlsx" else None)
        if chunk:
            keys = (rows or chunk)[0].keys()
            require(all(row.keys()==keys for row in chunk), "Table columns differ.")
            rows.extend(chunk)
    return rows


def transform(rows, s):
    op, key, column = s["op"], s.get("key"), s.get("column")
    if op == "validate":
        columns = s.get("required", [])
        if isinstance(columns,str):
            columns = [c.strip() for c in columns.split(",") if c.strip()]
        require(len(rows) >= s.get("minimum",1) and len(rows) == s.get("expected",len(rows)),
                "Row count outside the configured range.")
        require(all(r.get(k) is not None and str(r[k]).strip() for r in rows for k in columns),
                "A required column or value is missing.")
        if key:
            index(rows,key)
    elif op == "clean":
        found = set()
        result = []
        for r in rows:
            row = {k:v.strip() if isinstance(v,str) else v for k,v in r.items()}
            marker = fingerprint(row[key] if key else row)
            if marker not in found:
                result.append(row)
                found.add(marker)
        return result
    elif op == "filter":
        return [r for r in rows if str(r[column]) == str(s["equals"])]
    elif op == "sort":
        return sorted(rows,key=lambda r:r[column],reverse=s.get("descending",False))
    elif op == "map":
        mapping = s["columns"]
        require(mapping and len(set(mapping.values()))==len(mapping), "Choose distinct output columns.")
        return [{v:r[k] for k,v in mapping.items()} for r in rows]
    elif op == "calculate":
        fn = {"+":operator.add,"-":operator.sub,"*":operator.mul,"/":operator.truediv}[s["operator"]]
        return [{**r, column:str(fn(amount(r[s["left"]]), amount(r[s["right"]])))} for r in rows]
    elif op == "group":
        totals = {}
        for r in rows:
            total = totals.setdefault(r[key], {"group":r[key], "count":0, "total":Decimal(0)})
            total["count"] += 1
            if column:
                total["total"] += amount(r[column])
        return [{**r, "total":str(r["total"])} for r in totals.values()]
    elif op == "merge":
        other = table(s["file"])
        all_rows = rows + other
        require(all(r.keys() == all_rows[0].keys() for r in all_rows), "Table columns differ.")
        return all_rows
    elif op in ("compare", "join"):
        left, right = index(rows,key), index(table(s["file"]),key)
        if op == "join":
            fields = list(dict.fromkeys(k for r in right.values() for k in r if k != key))
            names = {"match."+k for k in fields}
            require(all(names.isdisjoint(r) for r in left.values()), "Join would overwrite a match column.")
            return [{**r, **{"match."+k:right.get(i,{}).get(k) for k in fields}} for i,r in left.items()]
        return [{"id":i,"change":"added" if i not in right else "removed" if i not in left else "changed"}
                for i in dict.fromkeys([*left,*right]) if left.get(i)!=right.get(i)]
    else:
        raise ValueError("Unknown data action.")
    return rows


def deliver(page, s, output, expected_hash=None):
    """Require an unambiguous, empty composer and a fresh receipt. Never retry a send."""
    def target(key):
        loc = page.locator(s[key+"Selector"])
        require(loc.count()==1, "Expected one conversation control.")
        return loc

    def verify():
        require(page.url()==s["url"] and target("account").text().strip()==s["account"],
                "Check the conversation and signed-in work account.")
    page.wait_for(s["accountSelector"])
    verify()
    require(not page.locator(s["attachmentSelector"]).count() and not target("message").value(),
            "Review the existing draft before attaching anything.")
    verify()
    if expected_hash:
        require(digest(output)==expected_hash, "Export changed before upload. Inspect the local file.")
    target("file").upload(output.name,approval="deliver")
    page.wait_for(s["attachmentSelector"])
    require(target("attachment").text().strip()==output.name,"Check the uploaded file.")
    verify()
    target("message").fill(s["message"],approval="deliver")
    verify()
    require(target("attachment").text().strip()==output.name,"Attachment changed.")
    require(target("message").value()==s["message"],"The draft changed. Check the message before sending.")
    before = page.locator(s["receiptSelector"]).count()
    verify()
    target("send").click(approval="deliver")
    for _ in range(40):
        verify()
        if page.locator(s["receiptSelector"]).count() == before+1:
            return
        time.sleep(.25)
    raise ValueError("No new receipt. Inspect the conversation before retrying.")


def browser_action(s,folder,rows,output,expected_hash=None):
    op = s["op"]
    url = s["flow"]["url"] if op=="web" else s["url"]
    origin = web_url(url)
    names = s.get("approvals",[]) if op=="web" else [op]
    if op == "deliver":
        require(output and regular(output).parent==folder and output.suffix.lower() in DATA, "Choose a generated table.")
        allowed = {k.strip() for k in s["allowedColumns"].split(",") if k.strip()}
        require(rows and allowed and all(set(r) == allowed for r in rows), "Output columns differ from the approved set.")
        count = 0
        for count, r in enumerate(iter_data(output),1):
            require(set(r)==allowed, "Unexpected fields in the exported file.")
        require(count==len(rows), "Export changed. Verify the report before delivery.")
    with Browser(s.get("browser","edge"), origins=[origin], strict=True, approvals={origin:names},
                 headless=s.get("_silent",False),profile=s.get("profile","jobs"), download_dir=folder, upload_dir=folder if op=="deliver" else None,
                 timeout=20000,launch_timeout=60000) as browser:
        if op == "web":
            result = browser.run_workflow(s["flow"],inputs=s.get("inputs",{}),rows=rows)
            s["_repairs"]=result.get("repairs",[])
            return result["rows"], output
        page = browser.new_page()
        page.goto(url)
        if op == "monitor":
            page.wait_for(s.get("css","body"))
            require(s.get("contains","") in page.locator(s.get("css","body")).text(),"Expected content missing.")
        elif op == "download":
            page.download(page.locator(s["css"]),s["name"],approval="download")
            output = regular(folder / s["name"])
        else:
            deliver(page,s,output,expected_hash)
    return rows, output


def prepare_sql(s,source,store,day):
    from tools.sql_script import parse_script, schedule, verified_width
    require(source.stat().st_size <= 512*1024,"SQL file too large.")
    text = source.read_text(encoding="utf-8-sig")
    text=reports.render_sql(text,day,s.get("bindings",{}),s.get("_holidays",[]))
    try:
        steps = parse_script(text)
    except ValueError as error:
        # Parser errors are fixed descriptions and stage numbers, never query text.
        require(False, str(error))
    browser = s.get("browser","edge")
    url = s.get("url")
    require(url, "Configure and review the exact SQL Lab URL in the job.")
    context = {k:s[k] for k in ("database","catalog","schema") if s.get(k)}
    # A stable path preserves the existing SQL journal across queue retries.
    lock_key = [url,browser,context,steps]
    if s.get("parallel",1)>1:
        if schedule(text,steps,s["parallel"],s.get("each",False)):
            verified_width(url,browser,s["parallel"])
        # A change in comments, parallel width or flags must never bypass CREATE receipts.
        if all(step["kind"]=="select" for step in steps):
            lock_key.append(text)
    path = store.root / "Jobs" / (fingerprint(lock_key) + ".sql")
    if not path.exists():
        with path.open("x",encoding="utf-8",newline="") as stream:
            stream.write(text)
    # Comments outside statements can change without changing a CREATE journal.
    snapshot = regular(path).read_text(encoding="utf-8")
    require(parse_script(snapshot) == steps and (s.get("parallel",1)==1 or snapshot==text), "SQL snapshot changed.")
    return path, steps, url, browser, context


def sql_step(s,prepared,folder):
    from tools.sql_script import run_script
    path, steps, url, browser, context = prepared
    export = steps[-1]["kind"]=="select" or s.get("each") and any(st["kind"]=="select" for st in steps)
    result = run_script(path,s.get("limit",10),folder/"results.csv" if export else None,
                        url=url,browser=browser,silent=s.get("_silent",False),allow_create=s.get("create",False),
                        each=s.get("each",False),context=context,expected_steps=steps,parallel=s.get("parallel",1),
                        expected_hash=digest(path) if s.get("parallel",1)>1 else None)
    return result[-1] if isinstance(result,list) else result


def execute(store, ident):
    run = store.get(ident)
    job = validate(json.loads(run["spec"]))
    require(run["status"]=="running" and grant(job,run["sha"],run["inputs"])==run["approval"], "Run is not authorized.")
    directory=store.root/"Output"
    layout=job.get("policy",{}).get("layout","run")
    if layout!="run":
        directory=directory/layout/store.sql_date(run).strftime({"daily":"%Y-%m-%d","weekly":"%G-W%V","monthly":"%Y-%m"}[layout])
    folder=directory/(datetime.now().strftime("%Y%m%d-%H%M%S-")+ident)
    folder.mkdir(mode=0o700,parents=True)
    source = output = None
    if run["source"]:
        work = store.root/"Processing"/ident
        work.mkdir(mode=0o700)
        source = work / ("input"+Path(run["source"]).suffix.lower())
        with source.open("xb") as stream:
            require(digest(run["source"],stream)==run["sha"],"Input changed after it was queued. Submit it again.")
        from .everyday import check_source
        check_source(job,run["source"],source)
    staged = inputs.stage(job,run["inputs"],store.root/"Processing"/ident)
    restored,rows=reports.resume(store,run,job)
    volume = None
    # Once an external action has started, later local errors must not offer
    # an unguarded replay of an already executed script or submitted form.
    has_effect = False
    completed = skipped = 0
    report_hash = None
    skip = 0
    branches = []
    last = None
    last_input = None
    warnings=[]
    try:
        for number,s in enumerate(job["steps"],1):
            if number<=restored:
                continue
            if skip:
                skipped += 1
                skip -= 1
                continue
            op = s["op"]
            control = op in ("if_rows","otherwise","end_if")
            if op=="if_rows":
                branches.append(len(rows)>=s["minimum"])
            elif op=="otherwise":
                branches[-1] = not branches[-1]
            elif op=="end_if":
                branches.pop()
            if not control and not all(branches):
                skipped += 1
                continue
            if op=="web":
                s=dict(s)
            if op in ("sql","lookup","monitor","web","download","deliver") and job.get("policy",{}).get("mode")=="silent":
                s=dict(s,_silent=True)
            volume=None
            if op in inputs.TABLES:
                s = dict(s,file=str(staged[number][0]))
            with store.db() as db:
                db.execute("INSERT INTO timeline VALUES(?,?,?,?,NULL)",(ident,number,op,time.time()))
                db.execute("UPDATE runs SET step=?,message=? WHERE id=?", (number,op,ident))
            if control:
                pass
            elif op=="sample":
                rows = [{"region":"North","amount":"25"},{"region":"South","amount":"12"},{"region":"North","amount":"11"}]
            elif op=="guard":
                if len(rows)<s["minimum"]:
                    skip = s["skip"]
            elif op in ("stream","match"):
                output = folder/filename(s["name"])
                require(not output.exists(),"Choose a distinct output name.")
                counts = large.process(source,s,output)
                volume=counts["rows"]
                with store.db() as db:
                    db.execute("INSERT OR REPLACE INTO totals VALUES(?,?)",(ident,json.dumps(counts)))
            elif op=="read":
                rows = table(output or source,s.get("sheet"))
            elif op in ("combine","collect"):
                rows = combine(staged[number],s.get("sheet"))
            elif op=="checkpoint":
                reports.checkpoint(store,run,number,rows)
            elif op=="delta":
                rows=reports.delta(store,run,rows,s["key"],s.get("column"))
            elif op=="quality":
                quality.check(rows,s,store.sql_date(run))
            elif op=="workbook":
                from .workbook import report
                output=folder/filename(s["name"])
                report(output,rows,s["key"],s["column"],pivot=s.get("pivot",False),below=s.get("highlightBelow"))
                volume=len(rows)
            elif op=="mail":
                from email.message import EmailMessage
                from email.policy import SMTP
                msg=EmailMessage()
                msg["Subject"]=s["subject"]
                msg["X-Unsent"]="1"
                msg.set_content(s.get("message",""))
                draft=folder/f"draft-{number}.eml"
                with draft.open("xb") as stream:
                    stream.write(msg.as_bytes(policy=SMTP))
                output=output or draft
            elif op=="export":
                volume=len(rows)
                output = folder/filename(s["name"])
                require(not output.exists(),"Choose a distinct output name.")
                if output.suffix.lower()==".xlsx":
                    sheets = {"Summary":[{"records":len(rows)}]}
                    if rows:
                        sheets["Data"] = rows
                    write_workbook(output,sheets)
                else:
                    write_data(output,rows,safe_csv=True)
                if number<len(job["steps"]) and job["steps"][number]["op"]=="deliver":
                    report_hash = digest(output)
            elif op=="split":
                size = s["size"]
                require(integer(size,1,1000000),"Enter a positive number of rows.")
                for i in range(0,len(rows),size):
                    output = folder/f"part-{number}-{1+i//size}.csv"
                    write_data(output,rows[i:i+size],safe_csv=True)
            elif op in ("copy","archive"):
                dest = (store.root/"Archive"/(ident+"-"+source.name)) if op=="archive" else folder/filename(s["name"])
                require(dest.suffix.lower()==source.suffix.lower(), "Keep the original file type.")
                with source.open("rb") as data, dest.open("xb") as stream:
                    shutil.copyfileobj(data,stream)
                if op=="copy":
                    output = dest
            elif op=="lookup":
                from .lookup import lookup
                def submitted():
                    nonlocal has_effect
                    has_effect = True
                output, counts = lookup(s, source, folder, submitted)
                volume=counts.get("rows")
                with store.db() as db:
                    db.execute("INSERT INTO totals VALUES (?,?)", (ident, json.dumps(counts)))
            elif op=="sql":
                from tools.sql_lab import SqlDiagnostic,stage_observer
                from tools.sql_script import CreateNotApproved
                prepared = prepare_sql(dict(s,_holidays=job["trigger"].get("holidays",[])),source,store,store.sql_date(run))
                earlier_effect = has_effect
                has_effect = True
                def progress(stage,phase):
                    if 1<=stage<=len(prepared[1]):
                        with store.db() as db:
                            db.execute("UPDATE runs SET message=? WHERE id=? AND status='running'",
                                       (f"SQL stage {stage} of {len(prepared[1])} · {phase}",ident))
                observer=stage_observer.set(progress)
                try:
                    output = sql_step(s,prepared,folder)
                except CreateNotApproved:
                    has_effect = earlier_effect
                    require(False, "This script needs CREATE permission. Review the stages before enabling CREATE TABLE AS.")
                except SqlDiagnostic as diagnostic:
                    require(False, str(diagnostic))
                finally:
                    stage_observer.reset(observer)
                rows = []
                if output and job["version"]==2:
                    volume=sum(1 for _ in iter_data(output))
                    if volume>=s.get("limit",10):
                        warnings.append("The result reached the SQL limit. Check for truncation.")
                        with store.db() as db:
                            db.execute("INSERT OR REPLACE INTO totals VALUES(?,?)",(ident,json.dumps(
                                {"rows":volume,"limitReached":True})))
                if output and number<len(job["steps"]) and job["steps"][number]["op"]!="read" and any(
                        follow["op"] not in ("archive","handoff","delay","read") for follow in job["steps"][number:]):
                    rows = table(output)
            elif op=="python":
                require(digest(source)==run["sha"],"The reviewed script changed.")
                env = {k:v for k,v in os.environ.items() if k.upper() in (
                    "PATH","SYSTEMROOT","WINDIR","TEMP","TMP","USERPROFILE","LOCALAPPDATA","APPDATA")}
                has_effect = True
                output = folder / "stdout.txt"
                with output.open("xb") as out, (folder/"stderr.txt").open("xb") as err:
                    subprocess.run([sys.executable,"-I",str(source),*s.get("args",[])],cwd=folder,
                                   stdin=subprocess.DEVNULL,stdout=out,stderr=err,env=env,check=True)
            elif op in ("monitor","download","web","deliver"):
                if op=="deliver":
                    require(last=="export","Delivery requires a fresh export.")
                has_effect |= op in RISK
                rows, output = browser_action(s,folder,rows,output,report_hash)
            elif op=="desktop":
                from .desktop import act,input_stamp
                if job["version"]==2 and last_input is not None:
                    require(input_stamp()==last_input,"Keyboard or mouse activity detected. Check the last completed step.")
                has_effect |= s["action"] not in ("wait","focus")
                act(s)
                if job["version"]==2:
                    last_input=input_stamp()
            elif op=="delay":
                time.sleep(s["seconds"])
            elif op=="handoff":
                packet = folder/"Copilot.txt"
                with packet.open("x",encoding="utf-8") as stream:
                    stream.write(f"Destination  {s.get('destination','Copilot')}\n{ s.get('message','Review this result.') }\n"
                                 f"Result  {output.name if output else 'See this folder'}\n"
                                 f"Rows in memory  {len(rows)}\nReview before attaching. Nothing has been sent.\n")
                output = output or packet
            else:
                rows = transform(rows,s)
            if s.get("outputKey"):
                sha=digest(output)
                with store.db() as db:
                    db.execute("INSERT INTO named_files VALUES(?,?,?,?)",(ident,s["outputKey"],str(output),sha))
            with store.db() as db:
                db.execute("UPDATE timeline SET end=? WHERE run=? AND step=?",(time.time(),ident,number))
                if volume is not None or s.get("_repairs"):
                    checkpoint={"rows":volume} if volume is not None else {"readAlternatives":s["_repairs"]}
                    db.execute("INSERT OR REPLACE INTO checkpoints VALUES(?,?,?)",(ident,number,json.dumps(checkpoint)))
            if volume is not None and quality.inspect(store,ident,job,output,volume,number):
                return
            completed += 1
            last = op
        summary = f"Completed {completed} step" + ("" if completed==1 else "s")
        if skipped:
            summary += f", skipped {skipped}"
        if restored:
            summary+=f", resumed after step {restored}"
        if warnings:
            summary+=". "+" ".join(dict.fromkeys(warnings)).rstrip(".")
        if output and output.suffix.lower() in DATA and output.stat().st_size<=1024**3:
            sha = digest(output)
            with store.db() as db:
                db.execute("INSERT INTO artifacts VALUES(?,?)",(ident,sha))
        store.finish(ident,"done",summary+".",output or folder)
    except Exception as exc:
        message = str(exc) if type(exc) is ValueError and _internal_message(exc) else (
            f"{type(exc).__name__} during {op}. Check inputs, controls and permissions.")
        if has_effect:
            message += " Verify the outcome before another run."
        store.finish(ident,"uncertain" if has_effect else "failed",message,folder)


def _internal_message(exc):
    tb = exc.__traceback__
    while tb.tb_next:
        tb = tb.tb_next
    return tb.tb_frame.f_code.co_name == "require"


if __name__ == "__main__":
    if sys.stdin.buffer.readline() != b"GO\n":
        sys.exit(2)
    store = Store()
    try:
        execute(store,sys.argv[1])
    except Exception:
        # If even finalizing a receipt failed after the timeline began, preserve
        # the hold. A later coordinator recovery also treats running as uncertain.
        if store.get(sys.argv[1])["step"]:
            store.finish(sys.argv[1],"uncertain","Unable to finalize the run. Verify the outcome before retrying.")
        else:
            store.finish(sys.argv[1],"failed","Check that the input still matches the reviewed file and is readable.")

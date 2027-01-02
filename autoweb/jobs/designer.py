"""Translate a scoped, untrusted proposal into an inert local review. No execution here."""
import json
import secrets
import time

from .model import ACTIONS, DESKTOP, LIMITS, ROOT, VERSION, encode, fingerprint, require, slug, validate
from .library import Library

FORMAT="autoweb/draft/1"
KIND={"file":"file","folder":"folder","app":"app","url":"url","source":"file"}
SUPPORTED=set(ACTIONS)-{"web","deliver","handoff","collect"}


def locations(store):
    return {v["alias"]:v for v in Library(store).state()["places"]}


def begin(store,aliases,repair=None,terms="",remember=False):
    require(isinstance(terms,str) and len(terms)<=2000,"Use up to 2,000 characters of approved terminology.")
    known=locations(store)
    require(isinstance(aliases,list) and len(aliases)<=50 and all(a in known for a in aliases),
            "Select saved locations to share by alias.")
    if repair:
        run=store.get(repair)
        require(run["status"] in ("failed","uncertain","held"),"Choose a failed or held run.")
    request=secrets.token_hex(10)
    scope={k:dict(kind=known[k]["kind"],pin=fingerprint(known[k])) for k in aliases}
    with store.db() as db:
        db.execute("INSERT INTO proposals VALUES(?,?, 'open',?,NULL)",(request,time.time(),encode(scope)))
        db.execute("DELETE FROM design_terms WHERE request IN (SELECT id FROM proposals WHERE at<?)",(time.time()-1800,))
        if terms:
            db.execute("INSERT INTO design_terms VALUES(?,?)",(request,terms))
        if remember is True:
            db.execute("INSERT OR REPLACE INTO settings VALUES('designerTerms',?)",(encode(terms),))
        if repair:
            db.execute("INSERT INTO repair_requests VALUES(?,?)",(request,repair))
    return request


def repair_summary(store,request):
    with store.db() as db:
        row=db.execute("""SELECT spec,status,step FROM runs JOIN repair_requests x ON x.run=runs.id
                           WHERE x.request=?""",(request,)).fetchone()
    if not row or row["status"]=="archived":
        return None
    return dict(status=row["status"],step=row["step"],actions=[s["op"] for s in json.loads(row["spec"])["steps"]],
                instruction="Propose a replacement for local review. Ask for missing details. Never resubmit.")


def guide(store,request):
    with store.db() as db:
        terms=db.execute("SELECT terms FROM design_terms WHERE request=?",(request,)).fetchone()
        row=db.execute("SELECT context FROM proposals WHERE id=?",(request,)).fetchone()
    require(row,"Choose a current design request.")
    catalogue={k:dict(purpose=ACTIONS[k][0],fields=ACTIONS[k][1]) for k in sorted(SUPPORTED)}
    example=dict(protocol=FORMAT,request=request,name="Regional totals",steps=[
        dict(op="sample"),dict(op="group",key="region",column="amount"),dict(op="export",name="totals.xlsx")])
    return (ROOT/"docs"/"Copilot-Designer.md").read_text(encoding="utf-8")+"\n\n## Session\n\n"+encode(dict(
        version=VERSION,request=request,terminology=terms[0] if terms else "",repair=repair_summary(store,request),aliases={k:v["kind"] for k,v in json.loads(row[0]).items()},
        actions=catalogue,desktop=DESKTOP,limits=LIMITS,example=example))


def convert(store,item,scope):
    require(set(item)<={"protocol","request","name","trigger","steps","script","source"}
            and item.get("protocol")==FORMAT,"Use the draft protocol and supported fields.")
    name=item.get("name")
    steps=item.get("steps")
    require(isinstance(name,str) and name.strip() and len(name)<=100 and isinstance(steps,list)
            and 0<len(steps)<=100,"Provide a name and 1–100 proposed steps.")
    known=locations(store)
    def resolve(key,value):
        require(isinstance(value,str) and value in scope and value in known and
                scope[value]["pin"]==fingerprint(known[value]) and scope[value]["kind"]==KIND[key],
                "Check the selected location aliases and their types.")
        return known[value]["value"]
    t=item.get("trigger",{"kind":"manual"})
    require(isinstance(t,dict) and t.get("kind") in ("daily","weekdays","monthly","manual","interval","watch"),
            "Use a manual, calendar, interval or watch trigger.")
    t=dict(t)
    if "folder" in t:
        t["folder"]=resolve("folder",t["folder"])
    spec=dict(id=slug(name) or "proposal",name=name,steps=[],trigger=t,version=2,policy=dict(mode="assisted"))
    script=item.get("script")
    require(script is None or isinstance(script,dict) and set(script)=={"kind","text"} and
            script["kind"] in ("sql","python") and isinstance(script["text"],str) and script["text"].strip()
            and "source" not in item and t["kind"]!="watch","Provide a single separate SQL or Python draft.")
    if "source" in item:
        spec["source"]=resolve("source",item["source"])
    for s in steps:
        require(isinstance(s,dict) and s.get("op") in SUPPORTED and not s.get("args"),
                "Unsupported step or arguments. Review advanced steps locally.")
        step={k:resolve(k,v) if k in KIND else v for k,v in s.items()}
        if step["op"]=="sql":
            require(step.get("url"),"Choose a SQL Lab alias.")
            step["create"]=False
        spec["steps"].append(step)
    if script:
        require([s["op"] for s in steps if s["op"] in ("sql","python")]==[script["kind"]],
                "The proposed script must match one action.")
        if script["kind"]=="sql":
            from tools.sql_script import parse_script
            parse_script(script["text"])
        spec["source"]="review." + ("sql" if script["kind"]=="sql" else "py")
    return dict(job=validate(spec),script=script)


def receive(store,request,item):
    require(item.get("request")==request,"This reply belongs to a different conversation.")
    with store.db() as db:
        row=db.execute("SELECT * FROM proposals WHERE id=? AND state='open'",(request,)).fetchone()
    require(row and 0<=time.time()-row["at"]<1800,"Draft request expired or already consumed.")
    review=convert(store,item,json.loads(row["context"]))
    with store.db() as db:
        require(db.execute("UPDATE proposals SET state='review',draft=? WHERE id=? AND state='open'",
                           (encode(review),request)).rowcount,"This proposal has already been collected.")


def dispatch(store,data):
    request=data.get("id")
    with store.db() as db:
        db.execute("BEGIN IMMEDIATE")
        row=db.execute("SELECT * FROM proposals WHERE id=? AND state='review'",(request,)).fetchone()
        require(row,"Choose a pending draft.")
        review=json.loads(row["draft"])
        pin=fingerprint(review)
        if data["op"]=="preview":
            return dict(**review,pin=pin,repair=repair_summary(store,request))
        require(data.get("pin")==pin,"Review this draft again.")
        require(data["op"] in ("adopt","discard"),"Choose Review or Discard.")
        spec=review["job"]
        if data["op"]=="adopt":
            if review["script"]:
                require(data.get("codeReviewed") is True,"Read the entire source and confirm local storage first.")
                folder=store.root/"Jobs"/"Reviewed"
                folder.mkdir(mode=0o700,exist_ok=True)
                require(folder.resolve()==folder.absolute(),"Choose local non-linked storage.")
                path=folder/(secrets.token_hex(16)+"."+spec["source"].split(".")[-1])
                with path.open("x",encoding="utf-8") as f:
                    f.write(review["script"]["text"])
                spec["source"]=str(path)
            spec["id"]=""
            key=secrets.token_hex(16)
            db.execute("INSERT INTO drafts VALUES(?,?,?,?,?)",(key,1,time.time(),spec["name"],
                       encode(dict(job=spec,original=None,revision=None))))
        require(db.execute("UPDATE proposals SET state=?,draft=NULL WHERE id=? AND state='review'",
                           (data["op"],request)).rowcount,"Another tab already reviewed this draft.")
        db.execute("DELETE FROM design_terms WHERE request=?",(request,))
    return key if data["op"]=="adopt" else True


def pending(store):
    with store.db() as db:
        return [dict(id=r["id"],name=json.loads(r["draft"])["job"]["name"],at=r["at"])
                for r in db.execute("SELECT * FROM proposals WHERE state='review' ORDER BY at DESC LIMIT 40")]

"""Private Studio conveniences. Nothing saved here can authorize a run."""
import json
from pathlib import Path
import re
import time

from .model import ACTIONS, TRIGGERS, encode, integer, require, web_url
from .store import regular


class Library:
    def __init__(self,store):
        self.store = store
        with store.db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS favorites(id TEXT PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS places(alias TEXT PRIMARY KEY, kind TEXT, value TEXT);
                CREATE TABLE IF NOT EXISTS drafts(
                    id TEXT PRIMARY KEY, sequence INTEGER, updated REAL, name TEXT, data TEXT);
            """)
            db.execute("DELETE FROM drafts WHERE updated<?",(time.time()-30*86400,))

    def state(self):
        with self.store.db() as db:
            return dict(favorites=[x[0] for x in db.execute("SELECT id FROM favorites ORDER BY id")],
                        places=[dict(x) for x in db.execute("SELECT * FROM places ORDER BY alias")],
                        drafts=[dict(x) for x in db.execute("""SELECT id,updated,name FROM drafts
                              WHERE data IS NOT NULL ORDER BY updated DESC LIMIT 30""")],
                        autosave=bool(self.store.setting("autosave")))

    def dispatch(self,request):
        op = request["op"]
        ident = request.get("id")
        if op=="autosave":
            return self.store.setting("autosave",request.get("enabled") is True)
        with self.store.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if op=="favorite":
                require(db.execute("SELECT 1 FROM jobs WHERE id=?",(ident,)).fetchone(),"Unknown task.")
                sql = "INSERT OR IGNORE INTO favorites VALUES (?)" if request.get("enabled") is True else "DELETE FROM favorites WHERE id=?"
                db.execute(sql,(ident,))
            elif op=="forget":
                db.execute("DELETE FROM places WHERE alias=?",(ident,))
            elif op=="place":
                kind, value = request["kind"],request["value"]
                require(isinstance(ident,str) and re.fullmatch("[a-z][a-z0-9_-]{0,47}",ident),
                        "Use a short lowercase alias starting with a letter.")
                require(kind in ("file","folder","app","url") and isinstance(value,str) and 0<len(value)<=4096,
                        "Choose a supported location.")
                if kind=="url":
                    web_url(value)
                    require("?" not in value and "#" not in value,"Use a URL without tokens, query or fragment.")
                else:
                    path = Path(value)
                    require(path.is_absolute(),"Choose a full path.")
                    if kind=="folder":
                        require(path.is_dir() and not path.is_symlink(),"Select an existing local folder.")
                    else:
                        regular(path)
                        require(kind!="app" or path.suffix.lower()==".exe","Choose an application executable.")
                require(not db.execute("SELECT 1 FROM places WHERE alias=?",(ident,)).fetchone(),
                        "That alias is in use. Remove it first or choose another.")
                db.execute("INSERT INTO places VALUES(?,?,?)",(ident,kind,value))
            elif op in ("draft","openDraft","deleteDraft"):
                require(isinstance(ident,str) and re.fullmatch("[a-f0-9]{32}",ident),"Invalid draft.")
                row = db.execute("SELECT * FROM drafts WHERE id=?",(ident,)).fetchone()
                if op=="openDraft":
                    require(row and row["data"],"This draft is no longer available.")
                    return dict(json.loads(row["data"]),sequence=row["sequence"])
                if op=="deleteDraft":
                    # Tombstones prevent a delayed save from resurrecting a discarded draft.
                    db.execute("INSERT OR REPLACE INTO drafts VALUES (?,0,?,'',NULL)",(ident,time.time()))
                    return True
                seq, job = request["sequence"],request["job"]
                require(integer(seq,1,2**31-1),"Invalid draft order.")
                if row and (not row["data"] or seq<=row["sequence"]):
                    return False
                require(isinstance(job,dict) and job.get("version") in (1,2) and isinstance(job.get("name"),str)
                        and isinstance(job.get("steps"),list) and len(job["steps"])<=200
                        and all(isinstance(s,dict) and s.get("op") in ACTIONS for s in job["steps"])
                        and job.get("trigger",{}).get("kind") in TRIGGERS, "Check the task draft.")
                data = encode(dict(job=job,original=request.get("original"),revision=request.get("revision")))
                require(len(data)<=512*1024, "Draft exceeds 512 KiB. Save as a task instead.")
                db.execute("INSERT OR REPLACE INTO drafts VALUES(?,?,?,?,?)",
                           (ident,seq,time.time(),job["name"][:120] or "Untitled task",data))
                db.execute("""DELETE FROM drafts WHERE id IN
                              (SELECT id FROM drafts WHERE data IS NOT NULL ORDER BY updated DESC LIMIT -1 OFFSET 30)""")
            else:
                raise ValueError("Unknown library action.")
        return True


def guidance(run, job):
    """Offline, fixed remediation. Never forward site diagnostics to a model."""
    state = run["status"]
    if state=="uncertain":
        return "Check the target application and its receipts first. Resolving the hold does not undo a submission."
    if state=="review":
        return "Review the steps, file hashes and destination. Choose once for a single attempt."
    if state=="expired":
        return "Check the run window and expiry time. Queue a fresh run if it is still useful."
    if state!="failed":
        return ""
    if not run["step"]:
        return "Check source files and folder membership. Queue a fresh run after any changes."
    op = job["steps"][run["step"]-1]["op"]
    if op in ("sql","lookup"):
        return "Review the database, catalog, schema and history. Recheck the editor pilot before using parallel mode."
    if op in ("match","stream","validate","join","compare"):
        return "Check column spelling, blank or duplicate IDs, the reference table and expected row count."
    if op=="desktop":
        return "Check window title, control identity, display scaling and the emergency shortcut."
    if op in ("web","monitor","deliver","download"):
        return "Check sign-in and the target address. Re-record a changed control on a test page."
    return "Inspect the failed step and its inputs. Try a local preview before queueing again."

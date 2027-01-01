"""Send one fixed status packet per run to an explicitly linked, verified chat."""
import json
import os
import time

from . import chat, desktop
from .everyday import trial_pin
from .laptop import preferences
from .model import fingerprint, require, encode

SCHEMA="""
CREATE TABLE IF NOT EXISTS routes(job TEXT PRIMARY KEY,pin TEXT,destination TEXT,after REAL);
CREATE TABLE IF NOT EXISTS feedback(run TEXT PRIMARY KEY,state TEXT,at REAL);
"""


def destination(store,ident):
    from .copilot import verified
    config=store.setting("chat-teams")
    require(config and verified(store,config),"Verify your private Teams conversation first.")
    job=store.job(ident)
    require(job.get("policy",{}).get("sharing") in ("summary","offer"),
            "Choose summary sharing on this task before linking it.")
    return dict(name=job["name"],account=config["account"],thread=config["thread"],pin=fingerprint([config,trial_pin(job)]))


def link(store,ident,enabled,pin):
    from .copilot import verified
    if not enabled:
        with store.db() as db:
            db.execute("DELETE FROM routes WHERE job=?",(ident,))
        return True
    config=store.setting("chat-teams")
    job=store.job(ident)
    require(config and pin==fingerprint([config,trial_pin(job)]) and verified(store,config) and job["version"]==2 and
            job.get("policy",{}).get("sharing") in ("summary","offer"),
            "Choose summary sharing on the task, then verify the private Teams destination.")
    with store.db() as db:
        db.execute("BEGIN IMMEDIATE")
        require(db.execute("SELECT 1 FROM jobs WHERE id=? AND spec=? AND enabled=1",(ident,encode(job))).fetchone()
                and store.setting("chat-teams")==config and verified(store,config),
                "Activate the tested task and recheck the verified destination before linking.")
        db.execute("INSERT OR REPLACE INTO routes VALUES(?,?,?,?)",
                   (ident,trial_pin(job),fingerprint(config),time.time()))
    return True


def payload(store,row):
    result=dict(protocol="autoweb/report/1",receipt=row["id"][:12],status=row["status"])
    if row["status"]!="done":
        spec=json.loads(row["spec"])
        result.update(step=row["step"],action=spec["steps"][row["step"]-1]["op"] if row["step"] else "preflight",
                      instruction="Explain likely causes. Suggest a revised draft only. Never resubmit.")
    else:
        with store.db() as db:
            total=db.execute("SELECT rows FROM metrics WHERE run=?",(row["id"],)).fetchone()
            counts=db.execute("SELECT counts FROM totals WHERE run=?",(row["id"],)).fetchone()
        if total:
            result["rows"]=total[0]
        if counts:
            data=json.loads(counts[0])
            result["counts"]={k:data[k] for k in ("unique","matched","missing","rows") if type(data.get(k)) is int}
    return result


def poll(assistant):
    from .copilot import verified
    r,store=assistant.r,assistant.store
    if os.name!="nt" or not r.interactive or assistant.live or not desktop.unlocked():
        return
    config=store.setting("chat-teams")
    if not config or not verified(store,config):
        return
    with store.db() as db:
        from .laptop import quiet
        if quiet(db,time.time()):
            return
        row=db.execute("""SELECT r.*,q.pin FROM runs r JOIN routes q ON q.job=r.job
           JOIN jobs j ON j.id=r.job AND j.spec=r.spec AND j.enabled
           WHERE q.destination=? AND r.created>=q.after AND r.status IN ('done','failed','uncertain')
           AND coalesce(r.event,'') NOT LIKE 'trial/%' AND coalesce(r.event,'') NOT LIKE 'copilot/%'
           AND NOT EXISTS(SELECT 1 FROM feedback f WHERE f.run=r.id)
           ORDER BY r.finished LIMIT 1""",(fingerprint(config),)).fetchone()
    if not row or row["pin"]!=trial_pin(json.loads(row["spec"])):
        return
    failure=row["status"]!="done"
    if failure and not preferences(store)["errors"]:
        with store.db() as db:
            db.execute("INSERT OR IGNORE INTO feedback VALUES(?,'local',?)",(row["id"],time.time()))
        return
    with r.lock:
        if assistant.live or assistant.relay or r.recording or r.browser_recording or any(w.desktop for w in r.workers.values()):
            return
        assistant.relay=True
    def current():
        with store.db() as db:
            if quiet(db,time.time()):
                return False
            active=db.execute("""SELECT 1 FROM routes q JOIN jobs j ON q.job=j.id
              WHERE j.id=? AND j.enabled AND j.spec=? AND q.pin=? AND q.destination=? AND q.after<=?""",
              (row["job"],row["spec"],row["pin"],fingerprint(config),row["created"])).fetchone()
        return bool(active and not r.recording and not r.browser_recording and not r.closing.is_set() and not store.setting("paused") and
                    (not failure or preferences(store)["errors"]) and desktop.unlocked() and
                    store.setting("chat-teams")==config and verified(store,config))
    channel=None
    try:
        channel=chat.open_chat(config)
        snap=channel.read()
        if snap["draft"] or not snap["complete"] or not current():
            return
        packet=encode(payload(store,row))
        with store.db() as db:
            if not db.execute("INSERT OR IGNORE INTO feedback VALUES(?,'uncertain',?)",(row["id"],time.time())).rowcount:
                return
        channel.send(packet,snap,current)
        for _ in range(20):
            time.sleep(.35)
            require(current(),chat.BLOCKED)
            check=channel.read()
            if check["human"]==packet and not check["draft"]:
                with store.db() as db:
                    db.execute("UPDATE feedback SET state='sent' WHERE run=?",(row["id"],))
                return
        raise ValueError(chat.BLOCKED)
    except Exception:
        r.alert="Check the verified Teams conversation. No unconfirmed message will be repeated."
    finally:
        try:
            if channel:
                channel.close()
        finally:
            with r.lock:
                assistant.relay=False

"""Release qualification using disposable workspaces and fictitious inputs."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from autoweb.jobs import everyday, feedback, laptop, quality, vault
from autoweb.jobs.actions import execute
from autoweb.jobs.model import Job, fingerprint
from autoweb.jobs.runner import Runner
from autoweb.jobs.server import Studio
from autoweb.jobs.store import Store


class Qualification(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.store=Store(self.root/"workspace")
        with patch("autoweb.jobs.runner.capabilities",return_value=dict(browsers=[],windows=False)):
            self.runner=Runner(self.store)
            self.app=Studio(self.runner)

    def register(self,job):
        key=self.store.save(job.spec)
        rid=self.store.queue(key,trial=True)
        self.assertEqual(self.store.claim(),rid)
        execute(self.store,rid)
        self.assertEqual(self.store.get(rid)["status"],"done")
        self.store.enable(key,True)
        return key

    def task(self,**settings):
        return Job("daily").policies(mode="silent",**settings).step("sample").export_excel("totals.csv")

    def test_upgrade_unblocks_retest_even_for_disabled_jobs(self):
        task=self.register(self.task())
        old=self.store.queue(task)
        self.store.enable(task,False)
        with patch("autoweb.jobs.everyday.VERSION","next"),patch("autoweb.jobs.store.VERSION","next"):
            self.store.recover()
            self.assertEqual(self.store.get(old)["status"],"cancelled")
            self.assertTrue(self.store.queue(task,trial=True))
            self.assertFalse(self.store.state()["jobs"][0]["enabled"])

    def test_upgrade_cancels_unstarted_test_but_preserves_running_hold(self):
        k=self.store.save(self.task().spec)
        rid=self.store.queue(k,trial=True)
        with patch("autoweb.jobs.everyday.VERSION","next"),patch("autoweb.jobs.store.VERSION","next"):
            self.store.recover()
            self.assertEqual(self.store.get(rid)["status"],"cancelled")
            replacement=self.store.queue(k,trial=True)
            self.assertEqual(self.store.claim(),replacement)
            self.store.recover()
            self.assertEqual(self.store.get(replacement)["status"],"uncertain")
            self.assertIsNone(self.store.queue(k,trial=True))

    def test_supervised_retest_keeps_missed_dates(self):
        key=self.register(self.task().trigger("interval",minutes=30))
        now=time.time()+7200
        self.store.tick(now)
        entry=self.store.state()["occurrences"][0]
        self.assertEqual(self.store.claim(now),entry["run"])
        self.store.finish(entry["run"],"done")
        self.store.enable(key,False)
        rid=self.store.queue(key,trial=True)
        self.assertEqual(self.store.claim(),rid)
        self.store.finish(rid,"done")
        self.store.enable(key,True)
        self.assertEqual(len(self.store.state()["occurrences"]),4)

    def test_backlog_limit_and_manual_recovery(self):
        key=self.register(self.task(missed="all",limit=2).trigger("interval",minutes=10))
        now=time.time()+3600
        self.store.tick(now)
        rows=self.store.state()["occurrences"]
        self.assertEqual(sum(r["state"]=="choose" for r in rows),4)
        selected=next(r for r in rows if r["state"]=="choose")
        everyday.decide(self.store,key,selected["due"],selected["anchor"])
        first=self.store.claim(now)
        self.store.finish(first,"done")
        self.store.tick(now)
        self.assertEqual(self.store.get(self.store.claim(now))["event"],"time/"+str(selected["due"]))

    def test_superseded_date_has_only_one_recovery_path(self):
        self.register(self.task().trigger("interval",minutes=30))
        now=time.time()
        self.store.tick(now+1800)
        old=self.store.state()["occurrences"][0]["run"]
        self.store.tick(now+3600)
        with self.assertRaises(ValueError):
            self.store.retry(old)

    def test_interrupted_launch_does_not_reuse_start_permission(self):
        key=self.store.save(Job("site").policies(network=False).step("monitor",url="https://example.invalid").spec)
        rid=self.store.queue(key,trial=True)
        self.store.review(rid,"once",self.store.get(rid)["approval"])
        laptop.respond(self.store,rid,"start")
        self.store.recover()
        laptop.scan(self.store)
        self.assertIsNone(self.store.claim())
        laptop.respond(self.store,rid,"start")
        self.assertIsNone(self.store.claim(interactive=False))
        self.assertIsNone(self.store.claim())

    def test_two_scanners_one_run_one_claim(self):
        self.register(self.task().trigger("daily",time="08:00"))
        now=(datetime.now()+timedelta(days=4)).timestamp()
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(self.store.tick,[now]*4))
            claims=list(pool.map(self.store.claim,[now]*4))
        self.assertEqual(sum(bool(c) for c in claims),1)
        self.assertEqual(len([r for r in self.store.state()["occurrences"] if r["run"]]),1)

    def test_dismissed_anomaly_cannot_replay_prior_effects(self):
        file=self.root/"input.csv"
        file.write_text("id\n1\n2\n")
        key=self.register(Job("trend",source=file).policies().step("read").export_excel("data.csv")
                          .step("mail",subject="test"))
        for n in range(6):
            if n==5:
                file.write_text("id\n1\n")
            rid=self.store.queue(key)
            self.assertEqual(self.store.claim(),rid)
            execute(self.store,rid)
        row=self.store.get(rid)
        self.assertEqual(row["status"],"held")
        self.assertFalse(list(Path(row["output"]).parent.glob("*.eml")))
        quality.resolve(self.store,rid,True)
        self.assertEqual(self.store.get(rid)["status"],"cancelled")
        with self.assertRaises(ValueError):
            self.store.retry(rid)

    def test_no_background_trial_side_effects_after_quiet_hours(self):
        key=self.store.save(Job("site").policies(network=False).step("monitor",url="https://example.invalid").spec)
        rid=self.store.queue(key,trial=True)
        self.store.review(rid,"once",self.store.get(rid)["approval"])
        laptop.respond(self.store,rid,"start")
        laptop.preferences(self.store,dict(quiet="00:00-23:59"))
        self.assertIsNone(self.store.claim())
        laptop.preferences(self.store,dict(quiet=""))
        self.assertIsNone(self.store.claim())

    def test_backup_rotation_recovery_without_original_database(self):
        self.register(self.task())
        laptop.preferences(self.store,dict(backup=str(self.root)))
        today=datetime.now().replace(hour=12)
        for n in range(60,0,-1):
            vault.save(self.store,now=(today-timedelta(days=n)).timestamp())
        snapshots=list(vault.base(self.store).glob("*.snapshot"))
        self.assertGreaterEqual(len(snapshots),14)
        self.assertLessEqual(len(snapshots),22)
        # A fresh laptop has the backup folder but no old runner.sqlite.
        replacement=Store(self.root/"fresh")
        laptop.preferences(replacement,dict(backup=str(self.root)))
        restored=Studio(Runner(replacement))
        available=restored.dispatch("state",{})["backups"]
        self.assertEqual(len(available),len(snapshots))
        sha=available[0]["sha"]
        restored.dispatch("console",dict(op="restore",id=sha,selection="*"))
        self.assertFalse(replacement.state()["jobs"])
        self.assertEqual(len(restored.library.state()["drafts"]),1)

    def test_preflight_expires_before_silent_launch(self):
        key=self.store.save(Job("monitor").policies(mode="silent").step(
            "monitor",url="https://example.invalid",contains="demo").spec)
        rid=self.store.queue(key,trial=True)
        self.store.review(rid,"once",self.store.get(rid)["approval"])
        start=time.time()
        with patch.object(laptop,"online",return_value=True):
            laptop.scan(self.store,start)
        self.assertIsNone(self.store.claim(start+61))
        with patch.object(laptop,"online",return_value=False):
            laptop.scan(self.store,start+62)
        self.assertIsNone(self.store.claim(start+63))
        self.assertEqual(self.store.state()["waiting"][rid]["attempts"],1)
        with patch.object(laptop,"online",return_value=True):
            laptop.scan(self.store,start+123)
        self.assertEqual(self.store.claim(start+124),rid)

    def test_local_calendar_runs_while_network_check_blocks(self):
        import threading
        entered,release=threading.Event(),threading.Event()
        def blocked(*args,**kwargs):
            entered.set()
            release.wait(15)
        with patch.object(laptop,"scan",blocked):
            thread=threading.Thread(target=self.runner.loop,daemon=True)
            thread.start()
            try:
                self.assertTrue(entered.wait(4))
                self.store.save(Job("local").trigger("interval",minutes=1).step("sample").export_excel("data.csv").spec)
                with self.store.db() as db:
                    db.execute("UPDATE jobs SET anchor=anchor-120,last=last-120")
                deadline=time.monotonic()+11
                while time.monotonic()<deadline and not self.store.state()["completedToday"]:
                    self.runner.wake.set()
                    time.sleep(.2)
                self.assertEqual(self.store.state()["completedToday"],1)
                self.assertFalse(self.runner.alert)
            finally:
                release.set()
                self.runner.command("exit")
                thread.join(6)
            self.assertFalse(thread.is_alive())

    def test_silent_read_with_real_browser_and_rehearsal(self):
        from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
        import threading
        hits=[]
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):
                pass
            def do_GET(self):
                hits.append(self.path)
                self.send_response(200)
                self.send_header("Content-Type","text/html")
                self.end_headers()
                self.wfile.write(b'<p id="ready">Test report</p>')
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            url=f"http://127.0.0.1:{server.server_port}/report"
            browser=os.environ.get("AUTOWEB_BROWSER","edge" if os.name=="nt" else "chromium")
            job=Job("site").policies(mode="silent",locked=True,permissions={"1":"repeat"}).step(
                "monitor",url=url,browser=browser,css="#ready",contains="Test report")
            key=self.store.save(job.spec)
            # Use a disposable profile even on Windows. The control flow still
            # uses the actual browser, DevTools, selector and readiness gate.
            from autoweb.jobs.actions import Browser
            def launch(*args,**kwargs):
                self.assertTrue(kwargs["headless"])
                return Browser(*args,**dict(kwargs,profile=None))
            with patch("autoweb.jobs.actions.Browser",side_effect=launch):
                for trial in (True,False):
                    rid=self.store.queue(key,trial=trial)
                    if trial:
                        self.store.review(rid,"always",self.store.get(rid)["approval"])
                    laptop.scan(self.store)
                    self.assertEqual(self.store.claim(interactive=trial),rid)
                    execute(self.store,rid)
                    result=self.store.get(rid)
                    self.assertEqual(result["status"],"done",result["message"])
                    if trial:
                        self.store.enable(key,True)
                self.assertEqual(hits.count("/report"),2)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(3)

    def verified_route(self):
        from autoweb.jobs.model import VERSION
        config=dict(connector="teams",account="demo",thread="Private test")
        self.store.setting("chat-teams",config)
        self.store.setting("chatReceipt-teams",dict(pin=fingerprint([VERSION,config]),at=time.time()))
        key=self.register(self.task(sharing="summary"))
        route=self.app.dispatch("console",dict(op="destination",id=key))
        self.app.dispatch("console",dict(op="link",id=key,enable=True,pin=route["pin"]))
        return key,route

    def test_link_bound_to_revision_and_destination(self):
        key,route=self.verified_route()
        updated=self.task(sharing="summary",notify=False)
        self.register(updated)
        with self.assertRaises(ValueError):
            self.app.dispatch("console",dict(op="link",id=key,enable=True,pin=route["pin"]))
        self.assertEqual(self.app.dispatch("state",{})["linked"],[])

    def test_private_summary_receipt_and_uncertain_send_never_repeated(self):
        from types import SimpleNamespace
        key,_=self.verified_route()
        from unittest.mock import Mock
        channel=Mock()
        snap=dict(human="test",assistant="ready",complete=True,draft="")
        channel.read.side_effect=lambda:dict(snap)
        sent=[]
        def submit(packet,expected,current):
            self.assertTrue(current())
            sent.append(json.loads(packet))
            if len(sent)==2:
                raise RuntimeError("simulated lost receipt")
            snap["human"]=packet
        channel.send.side_effect=submit
        self.runner.interactive=True
        for i in range(2):
            rid=self.store.queue(key)
            self.assertEqual(self.store.claim(),rid)
            execute(self.store,rid)
            with patch.object(feedback,"os",SimpleNamespace(name="nt")),patch.object(feedback.desktop,"unlocked",return_value=True), \
                    patch.object(feedback.chat,"open_chat",return_value=channel):
                feedback.poll(self.runner.copilot)
                feedback.poll(self.runner.copilot)
            state=self.app.dispatch("state",{})
            self.assertEqual(state["feedback"][rid],"sent" if i==0 else "uncertain")
            self.assertEqual(len(sent),i+1)
            self.assertEqual(set(sent[i]),{"protocol","status","rows","receipt"})
            self.assertEqual(sent[i]["rows"],3)

    def test_proposal_requires_current_alias_and_no_implicit_grants(self):
        call=self.runner.copilot.dispatch
        location=self.root/"demo.csv"
        location.write_text("name\ndemo\n")
        self.app.library.dispatch(dict(op="place",id="input",kind="file",value=str(location)))
        session=call(dict(op="design",connector="manual",aliases=["input"]))
        self.assertNotIn(str(location),session["instructions"])
        body=dict(protocol="autoweb/draft/1",request=session["request"],name="Proposed",
                  source="input",steps=[dict(op="read"),dict(op="export",name="sample.csv")])
        for invalid in (dict(source=str(location)),dict(enabled=True),dict(steps=[dict(op="deliver")]),
                        dict(request="stale"),dict(policy={"permissions":{"1":"repeat"}})):
            with self.assertRaises(ValueError):
                call(dict(op="submit",response=json.dumps({**body,**invalid})))
        self.app.library.dispatch(dict(op="forget",id="input"))
        with self.assertRaises(ValueError):
            call(dict(op="submit",response=json.dumps(body)))
        self.assertFalse(self.store.state()["runs"])
        self.assertFalse(self.store.state()["jobs"])

    def test_approval_concurrency_one_decision(self):
        task=Job("help").policies(pauseBefore=[1]).step("sample")
        rid=self.store.queue(self.store.save(task.spec),trial=True)
        pin=self.store.get(rid)["approval"]
        def choose(_):
            try:
                self.store.review(rid,"once",pin)
                return 1
            except ValueError:
                return 0
        with ThreadPoolExecutor(6) as pool:
            self.assertEqual(sum(pool.map(choose,range(6))),1)
        self.assertEqual(self.store.claim(),rid)

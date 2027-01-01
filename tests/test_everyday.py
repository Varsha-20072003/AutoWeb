"""Synthetic laptop, review, scheduling and delivery boundary rehearsals."""
from datetime import datetime, date
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from zipfile import ZipFile
from xml.etree import ElementTree

from autoweb.jobs import everyday, laptop, quality, vault, feedback
from autoweb.jobs.actions import execute
from autoweb.jobs.model import Job
from autoweb.jobs.runner import Runner
from autoweb.jobs.server import Studio
from autoweb.jobs.store import Store
from autoweb.tools.sheets import read_sheet


class Daily(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.db=Store(self.root/"working")
        self.file=self.db.root/"Inbox"/"source.csv"
        with patch("autoweb.jobs.runner.capabilities",return_value=dict(browsers=[],windows=False)):
            self.runner=Runner(self.db)
            self.studio=Studio(self.runner)

    def sample(self,**opts):
        return Job("sample").policies(mode="silent",**opts).step("sample").export_excel("out.xlsx")

    def complete(self,rid,now=None):
        self.assertEqual(self.db.claim(now),rid)
        execute(self.db,rid)
        run=self.db.get(rid)
        self.assertEqual(run["status"],"done",run["message"])
        return run

    def activate(self,job):
        key=self.db.save(job.spec)
        with self.assertRaises(ValueError):
            self.db.enable(key,True)
        result=self.complete(self.db.queue(key,trial=True))
        self.db.enable(key,True)
        return result

    def test_report_and_activation(self):
        job=Job("regions").policies(mode="silent",layout="daily").step("sample").step(
            "quality",numbers="amount",total="amount",equals="48").step(
            "workbook",name="totals.xlsx",key="region",column="amount")
        r=self.activate(job)
        book=Path(r["output"])
        self.assertIn("daily",book.parts)
        with ZipFile(book) as z:
            self.assertIn("xl/charts/chart1.xml",z.namelist())
            for part in z.namelist():
                ElementTree.fromstring(z.read(part))
        self.assertEqual(len(read_sheet(book,"Data")),3)
        self.assertEqual(quality.reports(self.db,r["id"])[0]["region"],"North")
        self.db.save(job.policies(notify=False).spec)
        with self.assertRaises(ValueError):
            self.db.enable("regions",True)

    def test_latest_backfill_and_date(self):
        self.activate(self.sample().trigger("daily",time="09:00"))
        start=datetime(2025,4,1,8).timestamp()
        now=datetime(2025,4,4,15).timestamp()
        with self.db.db() as db:
            db.execute("UPDATE jobs SET anchor=?,last=?",(start,start))
        self.db.tick(now)
        self.db.tick(now)
        entries=self.db.state()["occurrences"]
        self.assertEqual([r["state"] for r in entries],["queued","missed","missed","missed"])
        self.assertEqual(self.db.sql_date(self.complete(entries[0]["run"],now)),date(2025,4,4))
        slot=entries[-1]
        everyday.decide(self.db,"sample",slot["due"],start)
        self.db.tick(now)
        backfill=self.db.state()["occurrences"][-1]["run"]
        self.assertEqual(self.db.sql_date(self.complete(backfill)),date(2025,4,1))
        with self.assertRaises(ValueError):
            everyday.decide(self.db,"sample",slot["due"],start)

    def test_pending_slot_replaced_on_return(self):
        self.activate(self.sample().trigger("interval",minutes=60))
        start=time.time()
        self.db.tick(start+3600)
        old=self.db.state()["occurrences"][0]["run"]
        self.assertIsNone(self.db.claim(start+7200))
        self.db.tick(start+7200)
        self.assertEqual(self.db.get(old)["status"],"cancelled")
        entries=self.db.state()["occurrences"]
        self.assertEqual(entries[1]["state"],"missed")
        self.assertEqual(self.db.claim(start+7200),entries[0]["run"])

    def test_watch_consumes_trial_input_once(self):
        self.file.write_text("id\n001\n")
        job=Job("watch").policies().watch_folder(self.file.parent).step("read").export_excel("out.csv")
        self.activate(job)
        now=time.time()
        self.db.tick(now)
        self.db.tick(now+4)
        self.assertIsNone(self.db.claim())
        self.file.write_text("id\n002\n003\n")
        self.db.tick(now+8)
        self.db.tick(now+12)
        self.assertIsNotNone(self.db.claim(interactive=False))

    def test_script_change_needs_new_test(self):
        source=self.root/"demo.py"
        source.write_text("print(1)")
        key=self.db.save(Job("local",source=source).policies(permissions={"1":"repeat"}).step("python").spec)
        rid=self.db.queue(key,trial=True)
        self.db.review(rid,"always",self.db.get(rid)["approval"])
        self.assertIsNone(self.db.claim())
        laptop.preferences(self.db,dict(dnd=True))
        with self.assertRaises(ValueError):
            laptop.respond(self.db,rid,"start")
        laptop.preferences(self.db,dict(dnd=False))
        laptop.respond(self.db,rid,"start")
        self.complete(rid)
        self.db.enable(key,True)
        source.write_text("print(2)")
        with self.assertRaisesRegex(ValueError,"supervised test"):
            self.db.queue(key)

    def test_network_backoff_and_locked_scope(self):
        self.file.write_text("account_number\n001\n")
        job=Job("accounts").policies(mode="silent",locked=True,columns=["account_number"],
                   permissions={"1":"inputs"}).watch_folder(self.file.parent).step("lookup",
                   template="SELECT account_number FROM demo WHERE account_number IN (:accounts)",
                   url="https://example.invalid/sqllab/",database="training",catalog="test",schema="public",name="demo.xlsx")
        key=self.db.save(job.spec)
        rid=self.db.queue(key,trial=True)
        self.db.review(rid,"always",self.db.get(rid)["approval"])
        now=time.time()
        with patch.object(laptop,"online",return_value=False) as test:
            laptop.scan(self.db,now)
            laptop.scan(self.db,now+59)
            self.assertEqual(test.call_count,1)
        self.assertIsNone(self.db.claim())
        with patch.object(laptop,"online",return_value=True):
            laptop.scan(self.db,now+61)
            self.assertIsNone(self.db.claim(interactive=False))
            self.assertEqual(self.db.claim(),rid)
            self.db.finish(rid,"done")
            self.db.enable(key,True)
            self.file.write_text("account_number\n002\n")
            second=self.db.queue(key,self.file)
            laptop.scan(self.db)
            self.assertEqual(self.db.claim(interactive=False),second)
        self.file.write_text("another\n002\n")
        with self.assertRaisesRegex(ValueError,"columns changed"):
            self.db.queue(key,self.file)

    def test_hold_before_dispatch_and_tamper(self):
        self.file.write_text("id\n1\n2\n")
        job=Job("guarded",source=self.file).policies().step("read").export_excel("out.csv")
        self.activate(job)
        for _ in range(5):
            self.complete(self.db.queue("guarded"))
        self.file.write_text("id\n1\n")
        rid=self.db.queue("guarded")
        self.assertEqual(self.db.claim(),rid)
        execute(self.db,rid)
        held=self.db.get(rid)
        self.assertEqual(held["status"],"held")
        self.db.queue("guarded")
        self.assertIsNone(self.db.claim())
        Path(held["output"]).write_text("changed")
        with self.assertRaises(ValueError):
            quality.resolve(self.db,rid,True)
        quality.resolve(self.db,rid,False)
        self.assertIsNotNone(self.db.claim())

    def test_designer_untrusted_and_backup(self):
        call=self.runner.copilot.dispatch
        state=call(dict(op="design",connector="manual",aliases=[]))
        example=json.loads(state["instructions"].splitlines()[-1])["example"]
        call(dict(op="submit",response=json.dumps(example)))
        args=dict(id=example["request"])
        review=call(dict(op="preview",**args))
        with self.assertRaises(ValueError):
            call(dict(op="adopt",pin="stale",**args))
        call(dict(op="adopt",pin=review["pin"],**args))
        self.assertFalse(self.db.state()["jobs"])
        self.assertFalse(self.db.state()["runs"])
        with self.assertRaises(ValueError):
            call(dict(op="adopt",pin=review["pin"],**args))
        self.db.save(self.sample().spec)
        laptop.preferences(self.db,dict(backup=str(self.root)))
        snap=vault.save(self.db)
        self.assertIsNone(vault.save(self.db,automatic=True))
        self.assertEqual(vault.contents(self.db,snap)["items"][0]["state"],"same")
        vault.restore(self.db,self.studio.library,snap,"*")
        self.assertFalse(self.db.state()["jobs"][0]["enabled"])
        next(vault.base(self.db).glob("*.task")).write_text("{}")
        with self.assertRaisesRegex(ValueError,"integrity"):
            vault.contents(self.db,snap)

    def test_dependency_practice_is_separate_from_activation(self):
        self.activate(self.sample())
        job=Job("next").policies().trigger("after",job="sample").step("read",sheet="Data").export_excel("next.xlsx")
        child=self.activate(job)
        self.assertTrue(Path(child["source"]).is_file())
        self.db.tick()
        self.assertIsNone(self.db.claim())
        self.complete(self.db.queue("sample"))
        self.db.tick()
        self.assertEqual(self.db.get(self.db.claim())["job"],"next")

    def test_step_preview_never_runs_tasks(self):
        job=self.sample().spec
        job["steps"][-1]=dict(op="group",key="region",column="amount")
        preview=self.studio.dispatch("console",dict(op="sampleRows",job=job))
        self.assertEqual(preview["sample"][0]["total"],"36")
        job["steps"].append(dict(op="mail",subject="Unsent"))
        with self.assertRaises(ValueError):
            self.studio.dispatch("console",dict(op="sampleRows",job=job))
        self.assertFalse(self.db.state()["runs"])

    def test_repair_shares_action_names_only(self):
        key=self.db.save(self.sample().spec)
        rid=self.db.queue(key,trial=True)
        self.db.claim()
        self.db.finish(rid,"failed","private reason")
        call=self.runner.copilot.dispatch
        state=call(dict(op="design",connector="manual",aliases=[],repair=rid))
        context=json.loads(state["instructions"].splitlines()[-1])
        self.assertEqual(context["repair"]["actions"],["sample","export"])
        self.assertNotIn("private reason",state["instructions"])
        self.assertNotIn("out.xlsx",state["instructions"])
        call(dict(op="submit",response=json.dumps(context["example"])))
        review=call(dict(op="preview",id=context["request"]))
        self.assertEqual(review["repair"],context["repair"])

    def test_feedback_and_budget(self):
        r=self.activate(self.sample())
        packet=feedback.payload(self.db,r)
        self.assertEqual(set(packet),{"protocol","receipt","status","rows"})
        self.assertNotIn("sample",json.dumps(packet))
        with self.assertRaises(ValueError):
            feedback.link(self.db,"sample",True,"stale")
        b=laptop.Budget()
        reading=dict(total=123,idle=10,memory=60,low=True,active=False,battery=False)
        b.adjust(4,"adaptive",reading)
        self.assertEqual(b.cap,1)
        for _ in range(3):
            b.adjust(4,"adaptive",dict(reading,low=False))
        self.assertEqual(b.cap,2)

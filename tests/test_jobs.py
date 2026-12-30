from datetime import datetime
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.request import Request,urlopen
from urllib.error import HTTPError

from autoweb import Job,read_data,write_data
from autoweb.jobs.actions import execute, transform, deliver
from autoweb.jobs.desktop import coordinates,match
from autoweb.jobs.model import validate,plan,filename
from autoweb.jobs.runner import Runner,instance
from autoweb.jobs.server import studio,Studio
from autoweb.jobs.store import Store,due_time,in_window
from autoweb.jobs.templates import templates


class Jobs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="AutoWeb jobs ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(os.environ,AUTOWEB_HOME=str(self.root))
        env.start()
        self.addCleanup(env.stop)
        self.store = Store()
        self.inbox = self.root/"Inbox"
        self.py = self.inbox/"hello.py"
        self.py.write_text("print(123)")

    def runner(self):
        with patch("autoweb.jobs.runner.capabilities",return_value={}):
            return Runner(self.store)

    def test_no_live_actions_in_preview(self):
        self.assertEqual(len(templates()),15)
        with patch("subprocess.Popen",side_effect=AssertionError):
            for job in templates():
                self.assertTrue(plan(job))
        self.assertEqual(self.store.state()["jobs"],[])

    def test_single_instance(self):
        with instance(self.root) as first, instance(self.root) as second:
            self.assertTrue(first)
            self.assertFalse(second)

    def test_demo_and_after_success_only(self):
        self.store.save(templates()[0])
        Job("Next").trigger("after",job="first-report").step("read",sheet="Data").validate(["group"]).save()
        rid = self.store.queue("first-report")
        self.store.tick()
        self.assertEqual(self.store.claim(),rid)
        execute(self.store,rid)
        output = Path(self.store.get(rid)["output"])
        self.assertEqual(read_data(output,sheet="Data")[0],dict(group="North",count="2",total="36"))
        for _ in range(2):
            self.store.tick()
        self.assertEqual(len(self.store.state()["runs"]),2)
        second = self.store.claim()
        execute(self.store,second)
        self.assertEqual(self.store.get(second)["status"],"done")
        with self.assertRaises(ValueError):
            Job("First report").trigger("after",job="next").step("sample").save()

    def test_watcher_stability_dedupe_change_restart_and_partial_files(self):
        Job("Watch").watch_folder("Inbox","*").archive_input().save()
        (self.inbox/"partial.crdownload").write_text("new")
        self.store.tick(1)
        self.store.tick(2)
        self.assertFalse(self.store.claim())
        self.store.tick(6)
        other = Store()
        other.tick(7)
        other.tick(12)
        self.assertEqual(len(other.state()["runs"]),1)
        self.py.write_text("print(1234)")
        other.tick(13)
        other.tick(18)
        self.assertEqual(len(other.state()["runs"]),2)

    def test_changed_script_cannot_inherit_approval(self):
        job = Job("Python",source=self.py).step("python")
        job.save()
        rid = job.run()
        self.assertIsNone(self.store.claim())
        token = self.store.get(rid)["approval"]
        self.store.review(rid,"always",token)
        self.assertEqual(self.store.claim(),rid)
        self.store.finish(rid,"done")
        self.assertEqual(self.store.get(job.run())["status"],"queued")
        self.py.write_text("raise Exception()")
        self.assertEqual(self.store.get(job.run())["status"],"review")
        job.spec["steps"][0]["args"] = ["changed"]
        job.save()
        self.assertEqual(self.store.get(job.run())["status"],"review")

    def test_isolated_approved_python_worker(self):
        job = Job("Test",source=self.py).step("python")
        job.save()
        rid = job.run()
        self.store.review(rid,"once",self.store.get(rid)["approval"])
        runner = self.runner()
        runner.step()
        self.assertIsNotNone(runner.worker)
        runner.worker.proc.wait(15)
        runner.step()
        row = self.store.get(rid)
        self.assertEqual(row["status"],"done",row)
        self.assertEqual(Path(row["output"]).read_text().strip(),"123")
        self.assertEqual(self.store.get(job.run())["status"],"review")

    def test_priority_no_replay_and_recovery(self):
        for name,priority in (("Low",1),("High",9)):
            j=Job(name,priority=priority).step("sample")
            j.save()
            j.run()
        second = j.run()
        self.assertEqual(self.store.get(self.store.claim())["job"],"high")
        self.assertIsNone(self.store.claim())
        self.store.recover()
        self.assertEqual(self.store.get(self.store.claim())["job"],"low")
        self.store.recover()
        self.assertIsNone(self.store.claim())
        self.assertEqual(self.store.get(second)["status"],"queued")

    def test_expiry_and_catch_up(self):
        job = Job("Interval",expires=1).trigger("interval",minutes=20).step("sample")
        job.save()
        now = time.time()+7200
        self.store.tick(now)
        self.store.tick(now+2)
        self.assertEqual(len(self.store.state()["runs"]),1)
        self.assertIsNone(self.store.claim(now+100))
        self.assertEqual(self.store.state()["runs"][0]["status"],"expired")
        self.assertTrue(in_window("23:00-05:00",datetime(2025,2,15,1,0).timestamp()))
        friday = due_time({"kind":"weekdays","time":"10:05"},datetime(2025,2,16,1,0).timestamp(),0)
        self.assertEqual(datetime.fromtimestamp(friday),datetime(2025,2,14,10,5))

    def test_trigger_and_path_guards(self):
        for path in ("../a","test/b","nul.csv","X:secret","..","a."):
            with self.assertRaises(ValueError):
                filename(path)
        for step in (dict(op="shell"),dict(op="download",url="file:///tmp",name="x.csv"),
                     dict(op="deliver",url="https://example.org/"),dict(op="desktop",action="click")):
            with self.assertRaises(ValueError):
                validate(dict(version=1,name="test",id="test",trigger=dict(kind="manual"),steps=[step]))
        with self.assertRaises(ValueError):
            Job("Test").trigger("daily",time="10:30",days=[8]).step("sample").save()

    def test_stop_and_pause(self):
        job=Job("Wait").step("delay",seconds=30)
        job.save()
        rid=job.run()
        runner=self.runner()
        runner.command("pause")
        runner.step()
        self.assertIsNone(runner.worker)
        runner.command("resume")
        runner.step()
        self.assertIsNotNone(runner.worker)
        runner.command("stop")
        self.assertEqual(self.store.get(rid)["status"],"uncertain")
        self.assertTrue(self.store.state()["paused"])

    def test_data_and_tsv(self):
        path=self.inbox/"data.tsv"
        rows=[{"id":"1","a":"12","b":"1.50"}]
        write_data(path,rows)
        self.assertIn("\t",path.read_text())
        self.assertEqual(read_data(path),rows)
        calc=transform(rows,dict(op="calculate",operator="-",left="a",right="b",column="net"))
        self.assertEqual(calc[0]["net"],"10.50")
        self.assertEqual(transform(calc,dict(op="compare",key="id",file=path))[0]["change"],"changed")
        self.assertEqual(transform(rows*2,dict(op="clean")),rows)
        with self.assertRaises(ValueError):
            transform(rows*2,dict(op="validate",key="id"))

    def test_display_coordinates_and_identity(self):
        window=dict(x=-1200,y=32,width=960,height=800,dpi=120,app="Example.exe",title="Example")
        self.assertEqual(coordinates(window,window,50,70),(-1150,102))
        self.assertFalse(match([window],dict(window,title="Other")))
        with self.assertRaises(ValueError):
            coordinates(window,dict(window,dpi=96),50,70)
        with self.assertRaises(ValueError):
            coordinates(window,window,960,70)

    def test_delivery_requires_exact_conversation_before_any_upload(self):
        from unittest.mock import Mock
        page=Mock()
        page.url.return_value="https://example.org/other"
        with self.assertRaises(ValueError):
            deliver(page,dict(url="https://example.org/approved",accountSelector="#user"),self.py)
        page.locator.assert_not_called()

    def test_loopback_auth_and_review(self):
        runner=self.runner()
        server=studio(runner,"private")
        self.addCleanup(server.server_close)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        base="http://127.0.0.1:"+str(server.server_port)
        def post(origin,key):
            with urlopen(Request(base+"/api",data=b'{"action":"state"}',headers={
                "Content-Type":"application/json","Origin":origin,"Authorization":"Bearer "+key}),timeout=3) as res:
                return json.load(res)
        for origin,key in ((base,"wrong"),("https://outside.invalid","private")):
            with self.assertRaises(HTTPError) as result:
                post(origin,key)
            self.assertEqual(result.exception.code,403)
        self.assertFalse(post(base,"private")["data"]["paused"])
        app=Studio(runner)
        job=Job("Test",source=self.py).step("python")
        job.save()
        rid=job.run()
        self.py.write_text("print(999)")
        with self.assertRaises(ValueError):
            app.dispatch("inspect",dict(id=rid))
        with self.assertRaises(ValueError):
            self.store.review(rid,"once",self.store.get(rid)["approval"])


    def test_confirm_then_retry_only_once(self):
        job=Job("Risk").step("sample")
        job.save()
        rid=job.run()
        self.store.claim()
        self.store.recover()
        with self.assertRaises(ValueError):
            self.store.retry(rid)
        self.store.review(rid,"resolved",self.store.get(rid)["approval"])
        self.assertTrue(self.store.retry(rid))
        self.assertIsNone(self.store.retry(rid))

    def test_streaming_and_retention_preserve_source_and_output(self):
        source=self.inbox/"report.csv"
        source.write_text("id,value\n1,=SUM(A1)\n2,ok\n")
        job=Job("Incoming",source=source).step("stream",name="data.tsv",expected=2,required="id")
        job.save()
        job.run()
        rid=self.store.claim()
        execute(self.store,rid)
        output=Path(self.store.get(rid)["output"])
        self.assertEqual(read_data(output)[0]["value"],"'=SUM(A1)")
        self.assertEqual(self.store.prune(1,time.time()+86401),1)
        self.assertTrue(source.exists() and output.exists())
        self.assertFalse((self.root/"Processing"/rid).exists())

    def test_branch_and_unchanged_approval(self):
        job=Job("Branch").step("sample").step("guard",minimum=4,skip=1).step("export",name="skipped.csv")
        job.save()
        job.run()
        rid=self.store.claim()
        execute(self.store,rid)
        row=self.store.get(rid)
        self.assertEqual(row["status"],"done")
        self.assertFalse(list(Path(row["output"]).iterdir()))

    def test_per_statement_sql_files(self):
        from tools.sql_script import run_script
        sql=self.root/"both.sql"
        sql.write_text("SELECT 1; SELECT 2")
        def fake(job):
            for number in (1,2):
                (Path(job["folder"])/f"stage-{number}.csv").write_text(f"i\n{number}\n")
        with patch("tools.sql_lab._browser",side_effect=fake):
            out=run_script(sql,each=True,output=self.root/"data.csv",url="https://example.invalid/sqllab/")
            self.assertEqual([p.name for p in out],["data-1.csv","data-2.csv"])

    def test_locked_desktop_leaves_interactive_jobs_queued(self):
        job=Job("Check").step("monitor",url="https://example.invalid/")
        job.save()
        job.run()
        self.assertIsNone(self.store.claim(interactive=False))

    def test_unchanged_watched_file_does_not_replay_after_cleanup(self):
        job=Job("Archive").watch_folder("Inbox","*.py").archive_input()
        job.save()
        self.store.tick(10)
        self.store.tick(14)
        rid=self.store.claim()
        execute(self.store,rid)
        self.store.prune(1,time.time()+86401)
        other=Store()
        other.tick(20)
        other.tick(25)
        self.assertIsNone(other.claim())

    @unittest.skipUnless(os.name=="nt","Requires interactive Windows desktop")
    def test_native_provider(self):
        from autoweb.jobs.desktop import legacy,windows,unlocked
        if not unlocked():
            self.skipTest("Unlock the Windows desktop to probe UI Automation")
        self.assertTrue(legacy()["available"])
        self.assertIsInstance(windows(),list)

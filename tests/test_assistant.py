"""AutoWeb 6 cross-layer contracts using disposable, synthetic workspaces."""
from datetime import date,datetime
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from autoweb import Browser,Job,read_data
from autoweb.jobs import desktop,designer,health,reports
from autoweb.jobs.actions import execute,transform
from autoweb.jobs.model import ROOT,validate,plan
from autoweb.jobs.recipe import compile_job
from autoweb.jobs.runner import Runner
from autoweb.jobs.server import Studio,studio
from autoweb.jobs.store import Store


class Assistant(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store=Store(temp.name)
        self.root=self.store.root
        self.recipe=json.loads((ROOT/"examples"/"regional.recipe.json").read_text())

    def run_job(self,rid,status="done"):
        self.assertTrue(rid)
        self.assertEqual(self.store.claim(),rid)
        execute(self.store,rid)
        run=self.store.get(rid)
        self.assertEqual(run["status"],status,run["message"])
        return run

    def activate(self,job):
        ident=self.store.save(job.spec)
        trial=self.run_job(self.store.queue(ident,trial=True))
        self.store.enable(ident,True)
        return trial

    def test_compile_test_and_output_receipt(self):
        job=Job.from_recipe(self.recipe,filename="personal.xlsx")
        self.assertEqual(len(plan(self.recipe)),4)
        self.assertEqual(job.spec["version"],2)
        self.assertEqual(self.recipe["steps"][0],{"use":"checked"})
        self.assertEqual(self.store.state()["jobs"],[])
        row=self.activate(job)
        self.assertEqual(read_data(row["output"],sheet="By group")[0]["total"],"36")
        with ZipFile(row["output"]) as book:
            self.assertIn(b"conditionalFormatting",book.read("xl/worksheets/sheet2.xml"))
            self.assertIn(b"SUM(Data!",book.read("xl/worksheets/sheet1.xml"))
        with self.store.db() as db:
            record=db.execute("SELECT * FROM named_files WHERE run=?",(row["id"],)).fetchone()
            self.assertEqual(record["name"],"regional")
            self.assertEqual(Path(record["path"]).name,"personal.xlsx")
        self.assertEqual(self.store.job(job.spec["id"]),job.spec)
        self.assertEqual(self.store.queue("regional-summary"),self.store.queue("regional-summary"))

    def test_recipe_rejects_privileges_bad_types_and_recursion(self):
        for values in ({"minimum":True},{"filename":"../a.xlsx"},{"unknown":0},{"minimum":-1}):
            with self.assertRaises(ValueError):
                compile_job(self.recipe,values)
        for fields in ({"grants":[]},{"components":{"checked":[{"use":"checked"}]}},
                       {"steps":[{"use":"unknown"}]},{"outputs":{"total":2}},
                       {"outputs":{"a":4,"b":4}},{"steps":[{"use":"checked"}]*80}):
            with self.assertRaises(ValueError):
                compile_job(dict(self.recipe,**fields))
        self.assertEqual(self.store.state()["jobs"],[])

    def test_dates_and_sql_binding_fail_closed(self):
        text=reports.render_sql("{{month_end}} {{previous_business_day}} {{previous_month_end}} {{param.asof}} {{param.n}}",
                                date(2024,2,5),{"asof":"2024-02-01","n":12},["2024-02-02"])
        self.assertEqual(text,"2024-02-29 2024-02-01 2024-01-31 DATE '2024-02-01' 12")
        for values in ({"n":True},{"n":1.3},{"n":"1 or 2"},{"n":"2024-02-31"},{"n":None},{"other":1},{}):
            with self.assertRaises(ValueError):
                reports.render_sql("SELECT {{param.n}}",date.today(),values)

    def test_date_pair_late_sets_and_tamper(self):
        for k in ("a","b"):
            self.store.save(Job(k).step("sample").step("export",name=k+".csv").spec)
        def produce(k,day):
            return self.run_job(self.store.queue(k,now=datetime(2024,2,day,10).timestamp()))
        produce("a",1)
        produce("b",1)
        task=Job("pair").policies(mode="silent").after_all("a","b",pair_by="date").step("collect").validate(expected=6)
        self.activate(task.step("export",name="joined.csv"))
        monday=produce("a",5)
        produce("b",6)
        self.store.tick()
        self.assertIn("2024-02-05",next(j["error"] for j in self.store.state()["jobs"] if j["id"]=="pair"))
        produce("a",6)
        self.store.tick()
        row=self.run_job(self.store.state()["runs"][0]["id"])
        self.assertEqual(str(self.store.sql_date(row)),"2024-02-06")
        self.assertEqual(len(read_data(row["output"])),6)
        produce("b",5)
        self.store.tick()
        row=self.store.state()["runs"][0]
        self.assertEqual(str(self.store.sql_date(self.store.get(row["id"]))),"2024-02-05")
        Path(monday["output"]).write_text("wrong")
        self.assertEqual(self.store.claim(),row["id"])
        with self.assertRaisesRegex(ValueError,"changed"):
            execute(self.store,row["id"])
        self.store.recover()
        self.assertEqual(self.store.get(row["id"])["status"],"uncertain")
        self.store.tick()
        self.assertIsNone(self.store.claim())

    def test_delta_preserves_ids_and_ignores_failed_and_trial_runs(self):
        src=self.root/"test.csv"
        src.write_text("id,amount\n001,20\n1,15\n")
        task=Job("delta",source=src).policies(mode="silent").step("read").step("delta",key="id",column="amount")
        self.activate(task.step("export",name="new.xlsx"))
        first=self.run_job(self.store.queue("delta"))
        self.assertEqual(len(read_data(first["output"],sheet="Data")),2)
        src.write_text("id,amount\n001,12\n1,15\n")
        with patch("autoweb.jobs.actions.write_workbook",side_effect=OSError):
            self.run_job(self.store.queue("delta"),"failed")
        next_run=self.run_job(self.store.queue("delta"))
        self.assertEqual(read_data(next_run["output"],sheet="Data"),
            [{"id":"001","amount":"12","previous_value":"20","difference":"-8","change":"changed"}])
        unchanged=self.run_job(self.store.queue("delta"))
        self.assertEqual(read_data(unchanged["output"],sheet="Summary"),[{"records":"0"}])
        self.assertIn("delta",self.store.state()["estimates"])

    def test_compare_archive_download_and_tamper(self):
        import base64
        src=self.root/"in.csv"
        src.write_text("id,name\n1,A\n2,B\n")
        task=Job("files",source=src).policies().step("read").step("export",name="export.csv",outputKey="data")
        first=self.activate(task)
        src.write_text("id,name\n3,B\n2,Q\n")
        second=self.run_job(self.store.queue("files"))
        data=dict(id=second["id"],other=first["id"],column="id")
        self.assertEqual(reports.report_action(self.store,"compareReports",data),dict(added=1,changed=1,removed=1))
        archived=Path(reports.report_action(self.store,"archiveReport",data))
        result=reports.report_action(self.store,"downloadReport",dict(data,key="data"))
        self.assertEqual(base64.b64decode(result["body"]),archived.read_bytes())
        with self.assertRaises(FileExistsError):
            reports.report_action(self.store,"archiveReport",data)
        Path(second["output"]).write_text("modified")
        for op in ("archiveReport","downloadReport","compareReports"):
            with self.assertRaisesRegex(ValueError,"changed"):
                reports.report_action(self.store,op,data)

    def test_followup_inherits_day_and_checks_parent_output(self):
        self.store.save(Job("base").step("sample").step("export",name="input.csv").spec)
        self.store.save(Job("child").trigger("after",job="base").step("read").validate(expected=3).spec)
        task=self.run_job(self.store.queue("base",now=datetime(2024,2,1).timestamp()))
        self.store.tick()
        child=self.run_job(self.store.state()["runs"][0]["id"])
        self.assertEqual(self.store.sql_date(child),date(2024,2,1))
        task=self.run_job(self.store.queue("base"))
        Path(task["output"]).write_text("modified")
        self.store.tick()
        self.assertIsNone(self.store.claim())
        self.assertTrue(next(j["error"] for j in self.store.state()["jobs"] if j["id"]=="child"))

    def test_synthetic_sql_progress_limit_and_resolved_date(self):
        from tools.sql_lab import stage_observer
        src=self.root/"fixture.sql"
        src.write_text("SELECT {{param.n}} AS sample")
        task=Job("query",source=src).policies(mode="silent",network=False).sql_lab(
            url="https://example.invalid/sqllab/",bindings={"n":42},limit=10)
        self.store.save(task.spec)
        rid=self.store.queue("query",trial=True)
        self.store.review(rid,"once",self.store.get(rid)["approval"])
        def mock_export(path,limit,output,**opts):
            self.assertIn("SELECT 42",path.read_text())
            stage_observer.get()(1,"SELECT")
            self.assertIn("stage 1 of 1",self.store.get(rid)["message"])
            output.write_text("demo\n"+"42\n"*10)
            return output
        with patch("tools.sql_script.run_script",side_effect=mock_export):
            run=self.run_job(rid)
        self.assertIn("truncation",run["message"])
        self.assertIsNone(stage_observer.get())

    def test_verified_checkpoint_only_for_local_retry(self):
        self.activate(Job.from_recipe(self.recipe))
        def failure():
            with patch("autoweb.jobs.workbook.report",side_effect=OSError):
                return self.run_job(self.store.queue("regional-summary"),"failed")
        first=failure()
        with patch("autoweb.jobs.actions.transform",wraps=transform) as calls:
            retry=self.run_job(self.store.retry(first["id"]))
        self.assertEqual([call.args[1]["op"] for call in calls.call_args_list],["group"])
        self.assertEqual(list(read_data(retry["output"],sheet="Data")[0]),["region","amount"])
        self.assertIn("resumed after step 3",retry["message"])
        bad=failure()
        (self.root/"Processing"/bad["id"]/"progress-3.json").write_text("[]")
        retry=self.store.retry(bad["id"])
        self.assertEqual(self.store.claim(),retry)
        with self.assertRaisesRegex(ValueError,"checkpoint changed"):
            execute(self.store,retry)
        with self.assertRaisesRegex(ValueError,"Checkpoint"):
            validate(Job("external").policies().step("sample").step("checkpoint")
                     .step("monitor",url="https://example.invalid").spec)

    def test_window_sequence_and_read_only_alternatives(self):
        first=dict(op="desktop",app=r"C:\app.exe",title="Sample",action="invoke",control="#Open")
        second=dict(first,title="Dialog",control="#Close")
        result=desktop.sequence([first,second,first])
        self.assertEqual([s["action"] for s in result],["focus","wait","invoke"]*3)
        validate(Job("sequence",steps=result).policies().spec)
        with self.assertRaises(ValueError):
            validate(Job("bad",steps=[dict(first,alternatives=["Other"])]).spec)
        spec=dict(result[1],alternatives=["One","Two"])
        with patch.object(desktop,"control",side_effect=lambda hwnd,k,a:{"found":k=="Two"}):
            self.assertTrue(desktop.wait_control(2,spec))
        with patch.object(desktop,"control",side_effect=lambda hwnd,k,a:{"found":k!="#Open"}):
            with self.assertRaisesRegex(Exception,"alternative"):
                desktop.wait_control(2,spec)

    def test_diagnostics_headers_and_terminology_scope(self):
        with patch("autoweb.jobs.runner.capabilities",return_value={"node":"24.0.0","browsers":["edge"]}):
            r=Runner(self.store)
            app=Studio(r)
        self.assertNotIn(str(self.root),json.dumps(health.checks(r)))
        with patch.object(health,"Browser",side_effect=RuntimeError("Private details")):
            result=health.probe(r,"edge","silent")
        self.assertFalse(result["ok"])
        self.assertNotIn("Private details",json.dumps(result))
        self.assertFalse(r.browser_recording)
        self.assertEqual(app.dispatch("console",dict(op="columns",line='id,"New, amount"')),["id","New, amount"])
        with self.assertRaises(ValueError):
            app.dispatch("console",dict(op="columns",line="id,id"))
        request=designer.begin(self.store,[],terms="region is a sales area",remember=True)
        self.assertIn("region is a sales area",designer.guide(self.store,request))
        self.assertNotIn("region is a sales area",designer.guide(self.store,designer.begin(self.store,[])))
        self.assertEqual(app.dispatch("console",dict(op="terms")),"region is a sales area")
        self.assertEqual(self.store.state()["runs"],[])

    def test_local_studio_and_recipe_round_trip(self):
        runner=Runner(self.store)
        server=studio(runner,"assistant")
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.shutdown)
        url="http://127.0.0.1:"+str(server.server_port)
        browser=os.environ.get("AUTOWEB_BROWSER","edge" if os.name=="nt" else "chromium")
        with Browser(browser,headless=True,profile=None,origins=[url],timeout=9000) as app:
            page=app.new_page()
            page.goto(url+"/#assistant")
            click=lambda css:page.locator(css).click()
            click("[data-cmd=assist-check]")
            page.wait_until({"text":"Workspace disk space"})
            click("dialog [data-cmd=close]")
            self.assertEqual(page.locator("#nav button").count(),6)
            click("#nav [data-id=Create]")
            page.locator("#intent").fill("make a CSV chart every weekday at 10:30")
            click("[data-cmd=assist-suggest]")
            click("[data-cmd=assist-pick][data-id='0']")
            self.assertEqual(page.locator("#guideTime").value(),"10:30")
            self.assertEqual(page.locator("#guideWhen").value(),"weekdays")
            click("dialog [data-cmd=close]")
            click("[data-cmd=assist-recipe]")
            page.locator("#param-0").fill("report.xlsx")
            click("[data-cmd=assist-expand]")
            click(".row [data-cmd=save]")
            click("[data-cmd=commit][data-id=off]")
            page.wait_for("[data-cmd=aw-test]")
            self.assertEqual(self.store.job("regional-summary")["steps"][-1]["name"],"report.xlsx")
            self.assertEqual(self.store.state()["runs"],[])
            click("#nav [data-id=Activity]")
            click("#subnav [data-id=Recovery]")
            page.wait_until({"text":"Scheduled dates"})
            click("[data-cmd=assist-search]")
            page.locator("#findTool").fill("checkpoint")
            page.wait_for("[data-cmd=assist-action][data-id=checkpoint]")
        result=health.probe(runner,browser,"silent")
        self.assertTrue(result["ok"])

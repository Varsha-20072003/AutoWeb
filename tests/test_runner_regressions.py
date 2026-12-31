"""Synthetic queue, review and report cases for the second 4.0 beta."""
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from autoweb import Job, read_data
from autoweb.jobs.actions import execute, transform
from autoweb.jobs.model import validate
from autoweb.jobs.runner import Runner, main
from autoweb.jobs.server import Studio
from autoweb.jobs.store import Store
from tools import sql_lab, sql_script


class RunnerRegressions(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        env = patch.dict(os.environ, AUTOWEB_HOME=temp.name)
        env.start()
        self.addCleanup(env.stop)
        self.store = Store()
        self.inbox = self.root / "Inbox"
        self.source = self.inbox / "report.csv"
        self.source.write_text("id,amount\n01,3\n02,5\n", encoding="utf-8")
        with patch("autoweb.jobs.runner.capabilities", return_value={}):
            self.runner = Runner(self.store)
        self.app = Studio(self.runner)

    def run_job(self, job):
        job.save()
        rid = job.run()
        row = self.store.get(rid)
        if row["status"] == "review":
            self.store.review(rid, "once", row["approval"])
        self.assertEqual(self.store.claim(), rid)
        execute(self.store, rid)
        return self.store.get(rid)

    def test_bad_file_cannot_starve_later_inbox_files(self):
        (self.inbox / "a.txt").write_text("skip")
        (self.inbox / "z.sql").write_text("SELECT 1")
        Job("Watch").watch_folder("Inbox", "*").sql_lab(url="https://example.invalid/sqllab/").save()
        self.store.tick(10)
        self.store.tick(15)
        rows = self.store.state()["runs"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "review")

    def test_removed_files_are_evicted_from_scan_memory(self):
        Job("Watch").watch_folder("Inbox").archive_input().save()
        self.store.tick(10)
        self.source.unlink()
        self.store.tick(15)
        self.assertFalse(self.store.seen)

    def test_replacing_a_definition_does_not_lose_unprocessed_input(self):
        job = Job("Watch").watch_folder("Inbox").archive_input()
        job.save()
        self.store.tick(10)
        self.store.tick(15)
        job.step("read").save()
        self.store.tick(20)
        self.store.tick(25)
        self.assertIsNotNone(self.store.claim())

    def test_import_never_replaces_an_existing_task(self):
        original = Job("Accounts").step("sample")
        original.save()
        replacement = Job("Accounts").step("delay", seconds=3)
        path = self.root / "new.json"
        path.write_text(json.dumps(replacement.spec))
        with self.assertRaises(ValueError):
            main(["jobs", "import", str(path)])
        self.assertEqual(self.store.job("accounts"), original.spec)

    def test_changed_job_object_does_not_queue_other_definition(self):
        current = Job("Reconcile").step("sample")
        current.save()
        current.step("delay", seconds=2)
        with self.assertRaises(ValueError):
            current.run()
        self.assertFalse(self.store.state()["runs"])

    def test_expired_review_does_not_block_next_interval(self):
        script = self.inbox / "test.py"
        script.write_text("pass")
        Job("Timed", source=script, expires=1).trigger("interval", minutes=2).step("python").save()
        now = time.time()
        self.store.tick(now + 121)
        self.store.tick(now + 241)
        self.assertCountEqual([r["status"] for r in self.store.state()["runs"]], ["expired", "review"])

    def test_partial_effect_needs_resolution_even_if_later_failure_is_local(self):
        script = self.inbox / "test.py"
        script.write_text("print('done')")
        job = Job("Mixed", source=script).step("python").step("sample").validate(["missing"])
        row = self.run_job(job)
        self.assertEqual(row["status"], "uncertain")
        with self.assertRaises(ValueError):
            self.store.retry(row["id"])

    def test_sql_preflight_errors_do_not_claim_a_submission(self):
        sql = self.inbox / "test.sql"
        sql.write_text("SELECT 1; DROP TABLE test")
        job = Job("Bad SQL").sql_lab(sql, url="https://example.invalid/sqllab/")
        with patch("tools.sql_lab._browser") as launch:
            row = self.run_job(job)
            launch.assert_not_called()
        self.assertEqual(row["status"], "failed")
        self.assertIn("stage 2", row["message"])

    def test_guard_timeline_counts_only_actions_that_ran(self):
        job = Job("Guard").step("sample").step("guard", minimum=9, skip=1).step("delay", seconds=1)
        row = self.run_job(job)
        self.assertIn("2 steps", row["message"])
        self.assertIn("skipped 1", row["message"])

    def test_duplicate_output_names_rejected_before_run(self):
        with self.assertRaises(ValueError):
            Job("Collision").step("sample").step("export", name="data.csv").step("export", name="Data.csv").preview()

    def test_bad_boolean_strings_do_not_change_execution(self):
        for job in [Job("Sort").step("sort", column="id", descending="false"),
                    Job("Watch").trigger("daily", time="12:00", catchup="false").step("sample"),
                    Job("Script").sql_lab("demo.sql", each="false")]:
            with self.subTest(job=job.spec["name"]), self.assertRaises(ValueError):
                validate(job.spec)

    def test_data_actions_reject_silent_overwrites_and_nonfinite_totals(self):
        with self.assertRaises(ValueError):
            transform([{"amount":"NaN","region":"A"}], {"op":"group","column":"amount","key":"region"})
        with self.assertRaises(ValueError):
            transform([{"id":"01","match.amount":"old"}], {"op":"join","key":"id","file":self.source})

    def test_multifile_export_collision_stops_before_browser(self):
        sql = self.inbox / "report.sql"
        sql.write_text("SELECT 1; SELECT 2")
        target = self.root / "daily.csv"
        (self.root / "daily-2.csv").write_text("existing")
        with patch("tools.sql_lab._browser") as launch:
            with self.assertRaises(FileExistsError):
                sql_script.run_script(sql, output=target, each=True, url="https://example.invalid/sqllab/")
            launch.assert_not_called()

    def test_blank_lines_are_not_rows(self):
        self.source.write_text("id,amount\n\n")
        with self.assertRaises(ValueError):
            sql_lab._check_csv(self.source, 10)

    def test_download_can_feed_a_read_without_unrelated_source(self):
        job = Job("Portal").step("download", url="https://example.invalid/", css="#download", name="data.csv")
        self.assertEqual(len(job.step("read").preview()), 2)

    def test_history_cap_never_hides_approvals_or_undercounts_today(self):
        job = Job("Report").step("sample")
        job.save()
        now = time.time()
        with self.store.db() as db:
            db.executemany("INSERT INTO runs(id,job,status,created,finished) VALUES(?,?,?,?,?)",
                           [(str(n),"report","done", now-310+n, now) for n in range(310)]+
                           [("waiting","report","review",now-600,None),("check","report","uncertain",now-601,now)])
        state = self.store.state()
        self.assertEqual(state["completedToday"],310)
        self.assertEqual(len(state["runs"]),302)
        self.assertEqual({r["id"] for r in state["runs"][:2]}, {"waiting","check"})

    def test_stale_editor_cannot_replace_newer_definition(self):
        job = Job("Shared").step("sample")
        job.save()
        old = self.app.dispatch("state",{})["revisions"]["shared"]
        self.app.dispatch("save", dict(job=dict(job.spec,name="Newer"),replace="shared",revision=old))
        with self.assertRaisesRegex(ValueError,"Another tab"):
            self.app.dispatch("save", dict(job=job.spec,replace="shared",revision=old))
        self.assertEqual(self.store.job("shared")["name"],"Newer")

    def test_upcoming_time_honors_anchor_and_selected_weekday(self):
        from datetime import datetime
        from autoweb.jobs.store import next_time
        friday = datetime(2026,1,2,12).timestamp()
        monday = datetime(2026,1,5,9).timestamp()
        self.assertEqual(next_time(dict(kind="weekdays",time="09:00"),friday,0),monday)
        self.assertEqual(next_time(dict(kind="weekdays",time="09:00",days=[0]),monday,0),
                         datetime(2026,1,12,9).timestamp())
        self.assertEqual(next_time(dict(kind="interval",minutes=2),190,30),270)
        self.assertIsNone(next_time(dict(kind="startup"),190,30))

    def test_recording_blocks_dispatch_until_cancel_or_stop(self):
        config = dict(browser="edge",url="https://example.invalid/")
        job = Job("Local").step("sample")
        job.save()
        rid = job.run()
        with patch("autoweb.jobs.server.Browser") as browser:
            self.app.dispatch("record-open",config)
            self.runner.step()
            self.assertEqual(self.store.get(rid)["status"],"queued")
            with self.assertRaises(ValueError):
                self.app.dispatch("record-open",config)
            self.app.dispatch("record-start",{})
            self.assertTrue(self.app.dispatch("state",{})["recorderStarted"])
            self.runner.command("stop")
            browser.return_value.start.return_value.close.assert_called_once()
            self.assertFalse(self.runner.browser_recording)
            self.assertIsNone(self.app.dispatch("state",{})["recorderBrowser"])
            self.assertTrue(self.store.setting("paused"))
            browser.return_value.start.side_effect=OSError()
            with self.assertRaises(OSError):
                self.app.dispatch("record-open",config)
            self.assertFalse(self.runner.browser_recording)

    def test_multifile_export_rolls_back_only_its_own_files(self):
        job = dict(prepare=False,each=True,limit=10,steps=[dict(kind="select",number=n) for n in (1,2)])
        target = self.root / "out.csv"
        conflict = self.root / "out-2.csv"
        def populate(data):
            for n in (1,2):
                (Path(data["folder"]) / f"stage-{n}.csv").write_text("id\n1\n")
        publish = os.rename if os.name=="nt" else os.link
        def concurrent(src,dest):
            if Path(dest)==conflict:
                conflict.write_text("unrelated")
            return publish(src,dest)
        with patch("tools.sql_lab._browser",populate), patch.object(
                os, "rename" if os.name=="nt" else "link",concurrent):
            with self.assertRaises(FileExistsError):
                sql_lab._run_export(job,target)
        self.assertFalse((self.root / "out-1.csv").exists())
        self.assertEqual(conflict.read_text(),"unrelated")

    def test_stop_remains_available_when_capture_blocks(self):
        import threading
        entered,release=threading.Event(),threading.Event()
        def blocked(*args):
            entered.set()
            release.wait(3)
            return {"action":"invoke"}
        self.runner.recording=({},True)
        with patch("autoweb.jobs.desktop.capture",side_effect=blocked) as capture:
            self.runner.command("capture")
            self.assertTrue(entered.wait(1))
            self.runner.command("capture")
            self.runner.command("stop")
            release.set()
            self.assertTrue(self.runner.capturing.acquire(timeout=1))
            self.runner.capturing.release()
            capture.assert_called_once()
        self.assertFalse(self.runner.captures)
        self.assertIsNone(self.runner.recording)

    def test_retry_date_matches_original_query_across_midnight(self):
        from datetime import date,datetime
        sql = self.inbox / "days.sql"
        sql.write_text("SELECT DATE '{{today}}', DATE '{{yesterday}}'")
        job = Job("Dates").sql_lab(sql, url="https://example.invalid/sqllab/")
        job.save()
        rid = self.store.queue("dates",now=datetime(2026,1,31,23,59).timestamp())
        for _ in range(2):
            self.store.review(rid, "cancel", self.store.get(rid)["approval"])
            rid = self.store.retry(rid)
        inspection=self.app.dispatch("inspect",dict(id=rid))
        self.assertEqual(inspection["run"]["sqlDate"],"2026-01-31")
        self.assertEqual(self.store.sql_date(self.store.get(rid)),date(2026,1,31))
        self.store.review(rid,"once",self.store.get(rid)["approval"])
        self.assertEqual(self.store.claim(),rid)
        with patch("tools.sql_lab._browser",side_effect=sql_lab.SqlDiagnostic("No fresh result.")) as browser:
            execute(self.store,rid)
        query=browser.call_args.args[0]["steps"][0]["sql"]
        self.assertIn("2026-01-31",query)
        self.assertIn("2026-01-30",query)
        row=self.store.get(rid)
        self.assertEqual(row["status"],"uncertain")
        self.assertIn("No fresh result.",row["message"])
        self.assertNotIn("SELECT",row["message"])

    def test_create_disabled_is_preflight_failure(self):
        sql = self.inbox / "stages.sql"
        sql.write_text("CREATE TABLE demo.t AS SELECT 1; SELECT 2;")
        with patch("tools.sql_lab._browser") as browser:
            row=self.run_job(Job("No writes").sql_lab(sql,url="https://example.invalid/sqllab/"))
            browser.assert_not_called()
        self.assertEqual(row["status"],"failed")
        self.assertIn("CREATE permission",row["message"])

    def test_invalid_types_are_rejected_at_preview(self):
        for job in [dict(Job("ID").step("sample").spec,id=123),
                    Job("Timing").trigger("daily",time=[]).step("sample").spec,
                    Job("Bad action").step({}).spec]:
            with self.assertRaises(ValueError):
                validate(job)


class DesktopGuards(unittest.TestCase):
    def setUp(self):
        from autoweb.jobs import desktop
        self.desktop = desktop
        self.item = dict(hwnd=42,title="Example",app=r"C:\apps\example.exe",width=420,height=300,x=0,y=0,dpi=96)
        for name in ("os","user","unlocked","windows","info","control"):
            patcher=patch.object(desktop,name,create=True)
            setattr(self,name,patcher.start())
            self.addCleanup(patcher.stop)
        self.os.name="nt"
        self.unlocked.return_value=True
        self.user.GetForegroundWindow.return_value=42
        self.info.return_value=self.item
        self.windows.return_value=[self.item]

    def test_focus_restores_only_minimized_windows(self):
        self.user.IsIconic.return_value=False
        self.desktop.act(dict(self.item,action="focus"))
        self.user.ShowWindow.assert_not_called()
        self.user.IsIconic.return_value=True
        self.desktop.act(dict(self.item,action="focus"))
        self.user.ShowWindow.assert_called_once()

    def test_wait_retries_missing_control_but_never_ambiguous_windows(self):
        self.control.side_effect=[dict(found=False),dict(found=True)]
        wait=dict(self.item,action="wait",control="#Run")
        self.desktop.act(wait)
        self.assertEqual(self.control.call_count,2)
        self.windows.return_value=[self.item,self.item]
        with self.assertRaisesRegex(ValueError,"exactly one"):
            self.desktop.act(wait)
        self.assertEqual(self.control.call_count,2)

    def test_clipped_cursor_never_clicks(self):
        self.user.WindowFromPoint.return_value=42
        self.user.GetAncestor.return_value=42
        self.user.GetCursorPos.return_value=True  # POINT remains at 0,0.
        with self.assertRaisesRegex(ValueError,"clipped"):
            self.desktop.act(dict(self.item,action="click",x=10,y=15))
        self.user.mouse_event.assert_not_called()

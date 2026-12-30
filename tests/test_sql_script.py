import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import sql_lab, sql_script as script


SITE = "https://lab.example/sqllab/"
SQL = """-- daily stage; comment
CREATE TABLE demo.tmp.a AS
SELECT DATE '2025-03-04', count(*) FROM demo.source GROUP BY 1;
/* Before the next stage; */
CREATE TABLE demo.tmp.b AS WITH c AS (SELECT * FROM demo.tmp.a)
SELECT * FROM c;
SELECT 'semi;colon', "field;name", 'it''s okay' FROM demo.tmp.b -- no terminator"""


class ScriptTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root / "query.sql"
        self.path.write_text(SQL, encoding="utf-8-sig")
        self.out = self.root / "output.csv"

    def run_file(self, **kwargs):
        return script.run_script(self.path, output=self.out, url=SITE, allow_create=True, **kwargs)

    def test_statement_boundaries(self):
        steps = script.parse_script(SQL)
        self.assertEqual([s["kind"] for s in steps], ["create", "create", "select"])
        self.assertIn("semi;colon", steps[-1]["sql"])
        self.assertIn("no terminator", steps[-1]["sql"])
        self.assertEqual(len(script.parse_script("SELECT 1; /* ; */ -- comment")), 1)
        self.assertEqual(len(script.parse_script('CREATE TABLE IF NOT EXISTS "db"."stage" AS SELECT 1;;')), 1)

    def test_preflight_rejects_entire_file(self):
        bad = ("DROP TABLE t", "INSERT INTO t SELECT 1", "CREATE OR REPLACE TABLE t AS SELECT 1",
               "CREATE TABLE t (id int)", "CREATE VIEW x AS SELECT 1", "SELECT 1 /*",
               "WITH x AS (SELECT 1) DELETE FROM t", "SELECT 'bad", "SELECT {{ template }}",
               "CREATE TABLE abc.def.ghi.z AS SELECT 1", "SELECT (1")
        with patch.object(sql_lab, "_browser") as launch:
            for sql in bad:
                self.path.write_text("CREATE TABLE ok AS SELECT 1;\n" + sql)
                with self.subTest(sql=sql), self.assertRaises(ValueError):
                    self.run_file()
            launch.assert_not_called()

    def test_plan_and_permission(self):
        with patch.object(sql_lab, "_browser") as launch:
            script.run_script(self.path, plan=True)
            with self.assertRaisesRegex(ValueError, "allow-create"):
                script.run_script(self.path, url=SITE)
            launch.assert_not_called()

    def test_resume_does_not_replay_confirmed_or_uncertain_creates(self):
        def interrupted(job, save):
            self.assertTrue(job["yes"] and job["reuse"])
            save(1, "pending")
            save(1, "done")
            save(2, "pending")
            raise RuntimeError("connection lost")
        with patch.object(sql_lab, "_browser", side_effect=interrupted):
            with self.assertRaises(RuntimeError):
                self.run_file()
        state = next((self.root / ".autoweb").glob("*.json")).read_text()
        self.assertNotIn("demo", state)
        self.assertNotIn(SITE, state)
        self.assertEqual(json.loads(state)["completed"], [1])
        with patch.object(sql_lab, "_browser") as launch:
            with self.assertRaisesRegex(ValueError, "stage 2"):
                self.run_file()
            with self.assertRaises(ValueError):
                self.run_file(retry=1)
            self.run_file(completed=[2])
            launch.assert_not_called()

        def final(job, _):
            self.assertEqual([s["number"] for s in job["steps"]], [3])
            (Path(job["folder"]) / "result.csv").write_text("demo\n1\n")
        with patch.object(sql_lab, "_browser", side_effect=final):
            self.assertEqual(self.run_file(), self.out)
        self.path.write_text(SQL.replace("tmp.a", "tmp.c"))
        with self.assertRaisesRegex(ValueError, "checkpoint"):
            self.run_file()

    def test_ctas_only_and_explicit_resolution(self):
        self.path.write_text("CREATE TABLE demo.t AS SELECT 1")
        def create(job, save):
            self.assertTrue(job["noExport"])
            save(1, "pending")
            save(1, "done")
        with patch.object(sql_lab, "_browser", side_effect=create) as launch:
            for _ in range(2):
                self.assertIsNone(script.run_script(self.path, url=SITE, allow_create=True))
            self.assertEqual(launch.call_count, 1)
        self.assertFalse(self.out.exists())

    def test_local_configuration_and_command_line(self):
        with patch.object(script, "CONFIG", self.root / "site.json"), patch.object(sql_lab, "_browser") as launch:
            with patch("sys.argv", ["sql_script.py", "--configure", "--url", SITE]):
                script.main()
            with patch("sys.argv", ["sql_script.py", str(self.path), "--plan"]):
                script.main()
            launch.assert_not_called()
            def test_job(job, save):
                self.assertEqual(job["url"], SITE)
                self.assertEqual(job["limit"], 100)
                self.assertTrue(job["yes"])
                save(1, "pending")
                raise RuntimeError("interrupted")
            launch.side_effect = test_job
            with patch("sys.argv", ["sql_script.py", str(self.path), "--allow-create", "--out", str(self.out), "--limit", "100"]):
                with self.assertRaisesRegex(RuntimeError, "interrupted"):
                    script.main()
            with patch("sys.argv", ["sql_script.py", str(self.path), "--retry", "1"]):
                script.main()
            self.assertEqual(launch.call_count, 1)
            record = next((self.root / ".autoweb").glob("*.json"))
            self.assertIsNone(json.loads(record.read_text())["pending"])

    def test_site_and_lock(self):
        for value in ("https://lab.example/login", "https://a:b@lab.example/sqllab/",
                      "http://lab.example/sqllab/", SITE+"?token=x", SITE+"#args"):
            with self.assertRaises(ValueError):
                script.site(value)
        with script._lock(self.root / "run.lock"):
            with self.assertRaises(ValueError), script._lock(self.root / "run.lock"):
                self.fail("Concurrent write was allowed")

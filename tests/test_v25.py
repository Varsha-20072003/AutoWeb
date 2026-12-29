import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from autoweb import (AsyncBrowser, Browser, AutoWebError, iter_data, read_data,
                     recovery, write_data, write_rows, write_workbook)


class DataTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_streaming_and_atomic_replacement(self):
        csv, jsonl = self.root / "data.csv", self.root / "data.jsonl"
        rows = ({"serial": str(i), "note": " =text" if i == 0 else 'a\n"b",字'} for i in range(10000))
        self.assertEqual(write_rows(csv, rows, columns={"serial": "ID", "note": "Note"},
                                    key="serial", required=["note"], expected_rows=10000, safe_csv=True), 10000)
        write_rows(jsonl, iter_data(csv))
        output = read_data(jsonl)
        self.assertEqual(len(output), 10000)
        self.assertEqual(output[0]["Note"], "' =text")
        self.assertEqual(output[-1], {"ID": "9999", "Note": 'a\n"b",字'})
        before = csv.read_bytes()
        for records, opts in [([{"a": 1}, {"a": 1}], {"key": "a"}),
                              ([{"a": 1}, {"b": 2}], {}),
                              ([{"a": 1}], {"expected_rows": 0}),
                              ([{"a": None}], {"required": ["a"]})]:
            with self.assertRaises(ValueError):
                write_rows(csv, records, **opts)
            self.assertEqual(csv.read_bytes(), before)

        def interrupted():
            yield {"a": "ok"}
            raise RuntimeError("stopped")

        with self.assertRaises(RuntimeError):
            write_data(csv, interrupted())
        self.assertEqual(csv.read_bytes(), before)
        self.assertEqual(len(list(self.root.iterdir())), 2)

    def test_worksheets(self):
        path = self.root / "multi.xlsx"
        sheets = {"Item & ID": [{"ID": "0001"}], "詳細": [{"note": "=1+1"}]}
        write_workbook(path, sheets)
        self.assertEqual(read_data(path), sheets["Item & ID"])
        self.assertEqual(read_data(path, sheet="詳細"), sheets["詳細"])
        with self.assertRaises(ValueError):
            read_data(path, sheet="Missing")
        before = path.read_bytes()
        for bad in [{"bad?": [{}]}, {"X": [{"a": 1}], "x": [{"a": 1}]}, {"ok": [{"a": "\x00"}]}]:
            with self.assertRaises(ValueError):
                write_workbook(path, bad)
            self.assertEqual(path.read_bytes(), before)

    def test_csv_schema(self):
        path = self.root / "test.csv"
        for malformed in ("a,a\n1,2", "a,b\n1", "a\n1,2"):
            path.write_text(malformed)
            with self.assertRaises(ValueError):
                read_data(path)


class BrowserTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = subprocess.Popen(["node", "tests/server.mjs"], stdout=subprocess.PIPE, text=True)
        cls.url = cls.server.stdout.readline().strip()
        cls.opts = dict(browser=os.environ.get("AUTOWEB_BROWSER", "edge" if os.name == "nt" else "chromium"),
                        profile=None, headless=True, origins=[cls.url], strict=True,
                        approvals={cls.url: ["submit", "next"]}, timeout=3000)

    @classmethod
    def tearDownClass(cls):
        cls.server.terminate()
        cls.server.wait()
        cls.server.stdout.close()

    def test_sync_approval_and_harvest(self):
        with Browser(**self.opts) as browser:
            page = browser.new_page()
            page.goto(self.url)
            page.wait.until_ready()
            page.wait.until_table_loaded()
            with self.assertRaises(AutoWebError) as exc:
                page.find("Save").click()
            self.assertEqual(exc.exception.outcome, "prevented")
            page.find("Save").click(approval="submit", expect="Saved")
            report = page.harvest(next="#next", columns={"Value": "Number"}, key="Value", expected_rows=2,
                                  validate=True, report=True, approval="next")
            self.assertEqual(report["rows"], [{"Number": "1"}, {"Number": "2"}])
            self.assertTrue(report["summary"]["complete"])

    async def test_async_waits_and_unconfirmed_click(self):
        async with AsyncBrowser(**self.opts) as browser:
            page = await browser.new_page()
            await page.goto(self.url)
            await page.wait.until_enabled("#go")
            await page.wait.until_network_idle(100)
            await page.wait.until_stable(80)
            await page.wait.until_spinner_disappears()
            with self.assertRaises(AutoWebError) as exc:
                await page.find("Save").click(approval="submit", expect="Absent", timeout=600)
            self.assertEqual(exc.exception.outcome, "unknown")
            await page.wait.until_text("Saved")
            self.assertEqual((await page.harvest(report=True))["summary"]["collected"], 1)

    def test_review_prevents_duplicate_work(self):
        with tempfile.TemporaryDirectory() as folder, Browser(**self.opts) as browser:
            opts = dict(checkpoint=folder, key="id")
            rows = [{"id": "A"}]

            def invalid_result(*args):
                return {"unsafe": 2**53 + 1}

            result = browser.batch(rows, invalid_result, **opts)
            self.assertEqual(result[0]["error"], "Precision")
            self.assertEqual(recovery(folder)["counts"]["review"], 1)
            self.assertEqual(recovery(folder, {"id": "A"})["records"][0]["status"], "review")
            with self.assertRaises(AutoWebError):
                recovery(folder, {"id": "B"})
            self.assertEqual(browser.batch(rows, invalid_result, **opts)[0]["error"], "ReviewRequired")
            recovery(folder, {"id": "A", "outcome": "confirmed", "receipt": "check-1", "value": "done"})
            final = browser.batch(rows, invalid_result, **opts)[0]
            self.assertTrue(final["resumed"])
            self.assertEqual(final["value"], "done")

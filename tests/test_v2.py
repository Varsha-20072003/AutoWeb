import unittest.mock
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from autoweb import AsyncBrowser, Browser, AutoWebError, read_data, write_data


class UpgradeTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = subprocess.Popen(["node", "tests/server.mjs"], stdout=subprocess.PIPE, text=True)
        cls.url = cls.server.stdout.readline().strip()
        cls.options = dict(browser=os.environ.get("AUTOWEB_BROWSER", "edge" if os.name == "nt" else "chromium"),
                           profile=None, headless=True, origins=[cls.url], timeout=5000)

    @classmethod
    def tearDownClass(cls):
        cls.server.terminate()
        cls.server.wait()
        cls.server.stdout.close()

    def test_sync_record_extract_and_replay(self):
        with Browser(**self.options) as b:
            p = b.new_page()
            p.goto(self.url)
            recorder = b.record(p)
            p.find("Name").fill("example")
            p.find("Save").click()
            flow = recorder.stop()
            source = p.generate(flow, browser=self.options["browser"])
            self.assertIn("AW_field_1", source)
            self.assertNotIn('"example"', source)
            # Execute the generated actions on another fresh page in the local fixture.
            with unittest.mock.patch.dict(os.environ, AW_field_1="Replay"):
                source = source.replace("with Browser(", "with Browser(headless=True, profile=None, browser=")
                exec(source + '\n    assert page.find("Name").value() == "Replay"\n')
            self.assertEqual(p.extract(label="button"), {"label": "Save"})
            self.assertEqual(len(p.extract_many("tr", cell="td")), 2)
            self.assertEqual([r["Value"] for r in p.harvest(next="#next")], ["1", "2"])

    def test_batch_restarts_and_avoids_duplicate_submissions(self):
        with tempfile.TemporaryDirectory() as checkpoint:
            rows = [{"id": "001"}, {"id": "002"}]
            calls = []
            def submit(page, item, i):
                calls.append(i)
                if i == 1:
                    raise ValueError("simulated ambiguous write")
                return "sent"
            with Browser(**self.options) as b:
                first = b.batch(rows, submit, checkpoint=checkpoint, key="id")
                self.assertEqual(first[1]["error"], "ValueError")
            with Browser(**self.options) as b:
                again = b.batch(rows, submit, checkpoint=checkpoint, key="id")
                self.assertTrue(again[0]["resumed"])
                self.assertEqual(again[1]["error"], "ReviewRequired")
                self.assertEqual(sorted(calls), [0, 1])
                with self.assertRaises(AutoWebError):
                    b.batch(rows, submit, checkpoint=checkpoint, key="id", read_only=True)

    async def test_async_recovery(self):
        async with AsyncBrowser(**self.options) as b:
            async def report(page, item, index):
                await page.goto(self.url)
                await page.find("Name").fill("test")
                return await page.harvest()

            with tempfile.TemporaryDirectory() as folder:
                kwargs = dict(checkpoint=folder, key="id", read_only=True)
                result = await b.batch([{"id": 11}], report, **kwargs)
                self.assertEqual(result[0]["value"], [{"Key": "A", "Value": "1"}])
                self.assertTrue((await b.batch([{"id": 11}], report, **kwargs))[0]["resumed"])

    def test_data_formats(self):
        with tempfile.TemporaryDirectory() as folder:
            row = {f"Col {n}": str(n) for n in range(32)}
            row.update({"Empty": "", "Text": " =X() ", 'Quoted " name': "工場\n🌿"})
            for extension in [".xlsx", ".sqlite", ".csv", ".json"]:
                path = Path(folder) / ("orders" + extension)
                write_data(path, [row])
                self.assertEqual(read_data(path), [row])

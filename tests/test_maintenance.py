import asyncio
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from autoweb import AsyncBrowser, AutoWebError, write_data


class Maintenance(unittest.IsolatedAsyncioTestCase):
    async def test_cancel_and_precision(self):
        server = subprocess.Popen(["node", "tests/server.mjs"], stdout=subprocess.PIPE, text=True)
        self.addCleanup(server.stdout.close)
        self.addCleanup(server.wait)
        self.addCleanup(server.terminate)
        url = server.stdout.readline().strip()
        engine = os.environ.get("AUTOWEB_BROWSER", "edge" if os.name == "nt" else "chromium")
        async with AsyncBrowser(engine, profile=None, headless=True, origins=[url]) as b:
            p = await b.new_page()
            await p.goto(url + "/cancel.html")
            with self.assertRaises(asyncio.TimeoutError):
                await asyncio.wait_for(p.locator("#test").click(), 0.1)
            await p.locator("#enable").click()
            await asyncio.sleep(0.35)
            self.assertEqual(await p.locator("#test").text(), "Waiting")
            with tempfile.TemporaryDirectory() as folder:
                async def job(page, item, index):
                    return item["serial"]

                with self.assertRaises(AutoWebError) as error:
                    await b.batch([dict(id="x", serial=9007199254740993)], job, checkpoint=folder, key="id")
                self.assertEqual(error.exception.code, "Precision")

    def test_failed_export_preserves_previous_data(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.json"
            write_data(path, [{"a": 1}])
            before = path.read_bytes()
            with self.assertRaises(TypeError):
                write_data(path, [{"a": object()}])
            self.assertEqual(before, path.read_bytes())

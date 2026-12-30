"""Fresh Python installation and realistic spreadsheet fixtures."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from autoweb import AsyncBrowser, AutoWebError, Browser, read_data, write_data


class InstallTests(unittest.TestCase):
    def test_launch_timeout_is_independent_from_actions(self):
        for cls in (Browser, AsyncBrowser):
            browser = cls(timeout=2000, launch_timeout=45000)
            self.assertEqual(browser.options["launchTimeout"], 45000)
            self.assertEqual(browser.options["timeout"], 2000)

    def test_cli_explains_missing_node(self):
        result = subprocess.run([sys.executable, "-m", "autoweb", "doctor"],
                                env={**os.environ, "PATH": ""}, text=True, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Node.js 22.4+", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_api_explains_missing_node(self):
        with patch.dict(os.environ, PATH=""):
            with self.assertRaises(AutoWebError) as exc:
                Browser().start()
            self.assertEqual(exc.exception.code, "Runtime")
            self.assertIn("Node.js 22.4+", str(exc.exception))

    def test_data_without_node_or_site_packages(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = """
from autoweb import read_data, write_data
from pathlib import Path
import sys
for ext in ['xlsx','sqlite','csv','json','jsonl']:
    file = Path(sys.argv[1]) / ('report.' + ext)
    data = [{'ID':'000001','Account':'Zoë 東京'}]
    write_data(file,data)
    assert read_data(file)==data
"""
            subprocess.run([sys.executable, "-S", "-c", script, tmp], check=True,
                           env={**os.environ, "PATH": "", "PYTHONPATH": ""})

    def test_project_uses_launching_python_for_spreadsheets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Report Project"
            args = [sys.executable, "-m", "autoweb", "project"]
            subprocess.run([*args, "init", str(root), "https://example.com"], check=True, capture_output=True)
            settings = root / "project.json"
            cfg = read_data(settings)
            write_data(settings, {**cfg, "source": {"file": "source.xlsx"}})
            write_data(root / "data" / "source.xlsx", [{"ID": "01"}])
            env = {**os.environ, "PATH": str(Path(shutil.which("node")).parent)}
            result = subprocess.run([*args, "check", str(root)], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("1 rows", result.stdout)


class ExportTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_format_only_excel_cells_do_not_create_records(self):
        path = self.root / "book.xlsx"
        write_data(path, [{"ID": "001"}])
        with zipfile.ZipFile(path) as archive:
            files = {name: archive.read(name) for name in archive.namelist()}
        name = "xl/worksheets/sheet1.xml"
        files[name] = files[name].replace(b'</row>', b'<c r="B1" s="1"/></row>', 1).replace(
            b'</sheetData>', b'<row r="3"><c r="A3" s="1"/></row></sheetData>')
        with zipfile.ZipFile(path, "w") as archive:
            for name, data in files.items():
                archive.writestr(name, data)
        self.assertEqual(read_data(path), [{"ID": "001"}])

    def test_spreadsheet_exports_reject_nested_values(self):
        for suffix in (".xlsx", ".csv"):
            path = self.root / ("report" + suffix)
            write_data(path, [{"sample": "old"}])
            previous = path.read_bytes()
            with self.subTest(suffix=suffix), self.assertRaises(ValueError):
                write_data(path, [{"sample": {"amount": 20}}])
            self.assertEqual(path.read_bytes(), previous)

    def test_json_rejects_nonfinite_and_duplicate_keys(self):
        for suffix in (".json", ".jsonl"):
            path = self.root / ("report" + suffix)
            for bad in ('{"id":1,"id":2}', '{"amount":NaN}', '{"amount":1e800}'):
                path.write_text(bad)
                with self.subTest(ext=suffix, content=bad), self.assertRaises(ValueError):
                    read_data(path)

    def test_json_integer_key_collision_preserves_existing_report(self):
        for suffix in (".json", ".jsonl"):
            path = self.root / ("report" + suffix)
            path.write_text("prior")
            with self.subTest(ext=suffix), self.assertRaises(ValueError):
                write_data(path, [{"details": {1: "first", "1": "second"}}])
            self.assertEqual(path.read_text(), "prior")

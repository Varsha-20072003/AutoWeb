import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from tools import sql_lab as export


class ExportTest(unittest.TestCase):
    def setUp(self):
        stage = tempfile.TemporaryDirectory()
        self.addCleanup(stage.cleanup)
        self.output = Path(stage.name) / "my output.csv"

    def test_single_query(self):
        sql = "-- daily\r\nWITH c AS (SELECT 'it''s;ok' AS a) SELECT a FROM c; -- done"
        self.assertEqual(export.single_query(sql), sql.replace("\r\n", "\n"))
        self.assertEqual(export.single_query('SELECT "insert" /* ; */'), 'SELECT "insert" /* ; */')
        for value in ("", "-- hello", "DROP TABLE x", "SELECT 1; SELECT 2", "SELECT 1; /* ok */ DELETE",
                      "SELECT 'broken", "SELECT 1 /*", "SELECT {{template}}", "WITH x AS (SELECT 1) DELETE FROM z",
                      "SELECT 1 INTO t", "SELECT 1 /* /* unsafe */", "SELECT 1; ;"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                export.single_query(value)

    def test_validate_before_browser(self):
        with patch.object(export, "_browser") as launch:
            for kwargs in ({"limit": 20}, {"limit": 10.0}, {"timeout": 0}, {"yes": True}, {"browser": "unknown"}):
                with self.assertRaises(ValueError):
                    export.export_csv("SELECT 1", **kwargs)
            self.output.write_text("prior data")
            with self.assertRaises(FileExistsError):
                export.export_csv("SELECT 1", output=self.output)
            self.assertEqual(self.output.read_text(), "prior data")
            launch.assert_not_called()

    def test_validate_then_publish(self):
        raw = b'\xef\xbb\xbfkey,value\r\n1,"hello,\r\nworld"\r\n'
        def write(job):
            self.assertEqual(job["sql"], "SELECT 1")
            self.assertEqual(job["limit"], 2000000)
            self.assertFalse(self.output.exists())
            (Path(job["folder"]) / "result.csv").write_bytes(raw)
        with patch.object(export, "_browser", side_effect=write):
            self.assertEqual(export.export_csv("SELECT 1", 2000000, self.output), self.output)
        self.assertEqual(self.output.read_bytes(), raw)
        self.assertEqual(list(self.output.parent.iterdir()), [self.output])

    def test_reject_login_malformed_and_oversized_result(self):
        for raw in (b"", b"<!DOCTYPE html>\nlogin", b"f\n", b'{"error":true}', b"f\n1,2", b"f\n\xff",
                    b'a\n"bad', b"a\n" + b"1\n"*11):
            def write(job):
                (Path(job["folder"]) / "result.csv").write_bytes(raw)
            with self.subTest(raw=raw), patch.object(export, "_browser", side_effect=write), self.assertRaises(ValueError):
                export.export_csv("SELECT 1", 10, self.output)
            self.assertFalse(self.output.exists())
            self.assertFalse(list(self.output.parent.iterdir()))

    def test_race_with_existing_output(self):
        def write(job):
            (Path(job["folder"]) / "result.csv").write_bytes(b"f\n1\n")
            self.output.write_text("other user's file")
        with patch.object(export, "_browser", side_effect=write), self.assertRaises(FileExistsError):
            export.export_csv("SELECT 1", 10, self.output)
        self.assertEqual(self.output.read_text(), "other user's file")

    def test_prepare_never_publishes(self):
        with patch.object(export, "_browser") as launch:
            self.assertIsNone(export.export_csv("SELECT 1", 10, self.output, prepare=True))
            self.assertTrue(launch.call_args.args[0]["prepare"])
            self.assertFalse(self.output.exists())

import io
import json
import subprocess
import unittest
from unittest.mock import patch

from tools import sql_lab_check as check


def sample():
    return {"base": {"counts": [0] * len(check.SPEC["selectors"]),
                     "labels": ["absent"] * len(check.SPEC["labels"]),
                     "menu": 1, "options": [True] * 7}, "selection": None, "limits": None}


class SQLCheck(unittest.TestCase):
    def test_untrusted_values_never_flow_into_report(self):
        for field, value in (("extra", "private"), ("menu", True), ("options", [1] * 7),
                             ("counts", ["query"] * len(check.SPEC["selectors"])),
                             ("labels", ["private"] * len(check.SPEC["labels"]))):
            data = sample()
            data["base"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                check.report(data, "edge")

    def test_appends_and_reads_only_dedicated_tab(self):
        calls = []
        summary = check.report(sample(), "chrome")
        self.assertIn("2000000", summary)
        def api(note, endpoint, password, data=None):
            self.assertEqual(note, "autoweb1")
            calls.append(endpoint)
            tab = dict(id="t_sql", title=check.TITLE, type="text")
            if endpoint == "tabs":
                return {"tabs": [dict(tab, id="t1", title="Main"), tab]}
            if data:
                self.assertEqual(data["text"].strip(), summary)
                return {"ok": True, "tabId": tab["id"]}
            return dict(tab, data={"text": summary})
        with patch.object(check.setup, "api", api):
            check.upload(summary, "test")
        self.assertEqual(calls, ["tabs", "tabs/t_sql/append", "tabs/t_sql/data"])

    def test_ambiguous_or_missing_destination_does_not_write(self):
        tab = dict(id="t_sql", title=check.TITLE, type="text")
        for tabs in ([], [tab, tab], [dict(tab, id="t1")], [dict(tab, id="t_../x")]):
            with patch.object(check.setup, "api", return_value={"tabs": tabs}) as api:
                with self.assertRaises(ValueError):
                    check.upload("sample", "test")
                api.assert_called_once()

    def test_local_mode_and_declining_upload(self):
        proc = subprocess.CompletedProcess([], 0, stdout=json.dumps(sample()).encode())
        for flags in ([], ["--local"]):
            with patch("sys.argv", ["tool", *flags]), patch("builtins.input", return_value=""), \
                 patch.object(check.subprocess, "run", return_value=proc), patch("sys.stdout", io.StringIO()), \
                 patch.object(check.setup, "api") as api, patch.object(check.getpass, "getpass") as password:
                check.main()
                api.assert_not_called()
                password.assert_not_called()

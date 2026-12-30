import base64
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import warnings
import zlib

import setup
from tools import publish


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.paths = ["VERSION", "autoweb/__init__.py", "autoweb/index.mjs"]
        self.parts, self.pin = publish.build(self.paths)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "AutoWeb"

    def download(self):
        with patch.object(setup, "note_text", lambda name, _: self.parts[name]):
            return setup.download(self.pin, "test")

    def test_install_update_rollback(self):
        files, receipt = self.download()
        setup.install(self.root, files, receipt)
        self.assertEqual(setup.verify(self.root, self.pin), receipt)
        extra = self.root / "workflow.py"
        extra.write_text("custom")
        self.parts, self.pin = publish.build(self.paths + ["README.md"])
        setup.install(self.root, *self.download(), update=True)
        self.assertTrue((self.root / "README.md").exists())
        setup.rollback(self.root)
        self.assertFalse((self.root / "README.md").exists())
        self.assertEqual(extra.read_text(), "custom")
        self.assertEqual(setup.verify(self.root), receipt)
        (self.root / "VERSION").write_text("local changes")
        with self.assertRaises(ValueError):
            setup.install(self.root, files, receipt, update=True)

    def test_windows_paths_without_deprecation_warnings(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error", DeprecationWarning)
            setup.validate_paths(self.paths + ["docs/console.md", "docs/com10.txt", "tests/auxiliary.py"])

    def test_paths(self):
        for name in ["../file", "autoweb/../p.py", "/path", "autoweb/a:b", "autoweb/x\\y",
                     "docs/NUL.txt", "autoweb/.git/config", "autoweb/INDEX.mjs", "tests/.GIT/config",
                     "docs/aux", "docs/Con.md", "tests/lPt9.txt", "autoweb/cOm1/a.py", "docs/PRN.a.b"]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                setup.validate_paths(self.paths + [name])

    def test_bad_digest_stops_before_password_and_network(self):
        with patch("sys.argv", ["setup.py", "install", "--dest", str(self.root)]), \
             patch.object(setup, "doctor"), patch.object(setup.getpass, "getpass") as password, \
             patch.object(setup, "api") as api:
            for value in ["abc", "", "z" * 64, "a" * 63, "b" * 65]:
                with self.subTest(value=value), patch("builtins.input", return_value=value), \
                     self.assertRaisesRegex(ValueError, "64"):
                    setup.main()
            password.assert_not_called()
            api.assert_not_called()
            self.assertFalse(self.root.exists())

    def test_invalid_digest_option_does_not_echo_input(self):
        with patch("sys.argv", ["setup.py", "update", "--sha256", "mistyped-secret"]), \
             patch.object(setup.getpass, "getpass") as password, self.assertRaisesRegex(ValueError, "64") as err:
            setup.main()
        self.assertNotIn("mistyped-secret", str(err.exception))
        password.assert_not_called()

    def test_source_install_and_pinned_update(self):
        with patch.object(setup, "doctor"), patch.object(setup.getpass, "getpass", return_value="test") as password, \
             patch.object(setup, "note_text", lambda name, _: self.parts[name]), \
             patch("builtins.input", return_value="  " + self.pin.upper() + "  ") as prompt:
            with patch("sys.argv", ["setup.py", "install", "--dest", str(self.root)]):
                setup.main()
                with self.assertRaisesRegex(ValueError, "setup.py update"):
                    setup.main()
            self.assertEqual(setup.verify(self.root)["release"], self.pin)
            self.parts, self.pin = publish.build(self.paths + ["README.md"])
            with patch("sys.argv", ["setup.py", "update", "--dest", str(self.root)]), \
                 patch.object(setup, "PIN", self.pin):
                setup.main()
            self.assertEqual(setup.verify(self.root)["release"], self.pin)
            prompt.assert_called_once()
            self.assertIn("64", prompt.call_args.args[0])
            self.assertEqual(password.call_count, 2)
            self.assertIn("notepad", password.call_args.args[0].lower())

    def test_tamper(self):
        note = setup.NOTES[0]
        self.parts, self.pin = publish.build(self.paths, compressed=False)
        self.parts[note] = self.parts[note].replace(":", ":AAAA", 1)
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.download()
        self.parts, self.pin = publish.build(self.paths)
        self.parts[note] = self.parts[note].replace(":", ":AAAA", 1)
        with self.assertRaisesRegex(ValueError, "compressed release"):
            self.download()
        self.assertFalse(self.root.exists())

    def test_missing_or_duplicate(self):
        original = self.parts["autoweb3"]
        for content in ["", original * 2]:
            self.parts["autoweb3"] = content
            with self.assertRaisesRegex(ValueError, "Missing or duplicated"):
                self.download()

    def test_file_checksum(self):
        parts, pin = publish.build(self.paths, compressed=False)
        body = "".join(setup.part_text(n, pin, t) for n, t in parts.items())
        raw = base64.b64decode(body)
        with self.assertRaisesRegex(ValueError, "integrity"):
            setup.unpack(raw.replace(b"export", b"tamper", 1))

    def test_no_redirect(self):
        with self.assertRaises(ValueError):
            setup.NoRedirect().redirect_request(None)

    def test_publish_retries_idempotently(self):
        content = dict.fromkeys(setup.NOTES, "")
        def api(note, endpoint, password, data=None):
            if endpoint == "tabs/t1/data":
                return {"id": "t1", "data": {"text": content[note]}}
            self.assertEqual(endpoint, "tabs/t1/append")
            content[note] += data["text"]
            return {"ok": True}

        with patch.object(setup, "api", api):
            publish.publish(self.parts, self.pin, "test")
            publish.publish(self.parts, self.pin, "test")
            self.assertEqual(content, self.parts)

    def test_all_notes_checked_before_first_write(self):
        with patch.object(setup, "note_text", side_effect=["", "", "unrelated material"]), \
             patch.object(setup, "api") as api:
            with self.assertRaisesRegex(ValueError, "Unexpected content"):
                publish.publish(self.parts, self.pin, "test")
            api.assert_not_called()

    def test_note_text_default_tab(self):
        with patch.object(setup, "api", return_value={"id": "t1", "data": {"text": "main"}}) as api:
            self.assertEqual(setup.note_text("autoweb1", "pw"), "main")
            api.assert_called_once_with("autoweb1", "tabs/t1/data", "pw")
        with patch.object(setup, "api", return_value={"id": "other", "data": {"text": "private"}}):
            with self.assertRaisesRegex(ValueError, "default tab t1"):
                setup.note_text("autoweb1", "pw")

    def test_old_and_compressed_releases_share_digest_but_never_mix(self):
        expected = self.download()
        packed = self.parts
        self.parts, pin = publish.build(self.paths, compressed=False)
        self.assertEqual(pin, self.pin)
        self.assertEqual(self.download(), expected)
        self.parts["autoweb1"] = packed["autoweb1"]
        with self.assertRaisesRegex(ValueError, "Mixed release"):
            self.download()

    def test_bounded_compression_and_trailing_input(self):
        raw = zlib.compress(b"A" * (setup.LIMIT + 1))
        for blob in (raw, raw[:-1], zlib.compress(b"small") + b"extra", b"invalid"):
            text = base64.b64encode(blob).decode()
            width = (len(text) + 2) // 3
            self.parts = {n: f"AW2-{n}-{self.pin}:{text[i*width:(i+1)*width]}:END-AW2"
                          for i, n in enumerate(setup.NOTES)}
            with self.assertRaisesRegex(ValueError, "compressed release"):
                self.download()

    def test_sql_check_only_runs_when_requested_and_verified(self):
        script = "tools/sql_lab_check.py"
        self.parts, self.pin = publish.build(self.paths + [script])
        args = ["setup.py", "install", "--dest", str(self.root), "--sha256", self.pin]
        with patch.object(setup, "doctor"), patch.object(setup.getpass, "getpass", return_value="test"), \
             patch.object(setup, "note_text", lambda name, _: self.parts[name]), \
             patch.object(setup.subprocess, "run") as run:
            with patch("sys.argv", args):
                setup.main()
            run.assert_not_called()
            run.return_value.returncode = 0
            args[1] = "update"
            with patch("sys.argv", [*args, "--sql-check", "edge"]):
                setup.main()
            run.assert_called_once_with([setup.sys.executable, "-I", str(self.root / script), "edge"])
            run.reset_mock()
            with patch("sys.argv", [*args, "--sql-check", "edge"]), patch.object(setup, "install"), \
                 patch.object(setup, "verify", side_effect=ValueError("Modified file")), self.assertRaises(ValueError):
                setup.main()
            run.assert_not_called()

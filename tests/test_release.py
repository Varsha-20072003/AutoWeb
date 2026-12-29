import base64
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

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

    def test_paths(self):
        for name in ["../file", "autoweb/../p.py", "/path", "autoweb/a:b", "autoweb/x\\y",
                     "docs/NUL.txt", "autoweb/.git/config", "autoweb/INDEX.mjs"]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                setup.validate_paths(self.paths + [name])

    def test_tamper(self):
        note = setup.NOTES[0]
        self.parts[note] = self.parts[note].replace(":", ":AAAA", 1)
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.download()
        self.assertFalse(self.root.exists())

    def test_missing_or_duplicate(self):
        original = self.parts["autoweb3"]
        for content in ["", original * 2]:
            self.parts["autoweb3"] = content
            with self.assertRaisesRegex(ValueError, "Missing or duplicated"):
                self.download()

    def test_file_checksum(self):
        body = "".join(setup.part_text(n, self.pin, t) for n, t in self.parts.items())
        raw = base64.b64decode(body)
        with self.assertRaisesRegex(ValueError, "integrity"):
            setup.unpack(raw.replace(b"export", b"tamper", 1))

    def test_no_redirect(self):
        with self.assertRaises(ValueError):
            setup.NoRedirect().redirect_request(None)

    def test_publish_retries_idempotently(self):
        content = dict.fromkeys(setup.NOTES, "")
        def api(note, endpoint, password, data=None):
            if endpoint == "data":
                return {"tabs": {"t1": {"data": {"text": content[note]}}}}
            self.assertEqual(endpoint, "append")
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

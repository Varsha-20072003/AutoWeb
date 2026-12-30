"""Build a deterministic three-note release. Explicit --publish uploads it."""
import argparse
import base64
import getpass
from pathlib import Path
import subprocess
import sys
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import setup  # noqa: E402


def build(paths, commit=None, *, compressed=True):
    # Repository instructions stay at the Git root. The installed copy lives in
    # docs so the 3.1 standalone installer can keep its original allowlist.
    paths = [path for path in paths if path != "AGENTS.md"]
    setup.validate_paths(paths)
    files = {}
    for name in sorted(paths):
        path = ROOT / name
        setup.require(path.is_file() and not setup.linked(path), "Only regular source files are allowed")
        raw = path.read_bytes() if not commit else subprocess.check_output(
            ["git", "show", f"{commit}:{name}"], cwd=ROOT)
        files[name] = raw.decode("utf-8")
    hashes = {name: setup.digest(value.encode()) for name, value in files.items()}
    raw = setup.canonical(dict(format=1, version=files["VERSION"].strip(), files=files, sha256=hashes))
    setup.require(len(raw) <= setup.LIMIT, "Release too large")
    setup.unpack(raw)
    pin = setup.digest(raw)
    marker = "AW2" if compressed else "AW1"
    text = base64.b64encode(zlib.compress(raw, 9) if compressed else raw).decode()
    n = (len(text) + 2) // 3
    parts = {note: f"{marker}-{note}-{pin}:{text[i*n:(i+1)*n]}:END-{marker}"
             for i, note in enumerate(setup.NOTES)}
    return parts, pin


def publish(parts, pin, password):
    pending = {}
    for note, part in parts.items():
        key = setup.release_tab(note, password)
        setup.require(key, f"Create one text tab named {setup.RELEASE_TAB} in {note}")
        existing = setup.tab_text(note, password, key)
        if part in existing:
            setup.release_part(note, pin, existing)
            continue
        setup.require(not existing.strip() or existing.startswith(f"AW2-{note}-"),
                      f"Unexpected content in {note}, refusing to modify")
        setup.require(pin not in existing, f"Partial release already present in {note}")
        setup.require(len(existing.encode()) + len(part) < setup.LIMIT // 2,
                      f"Review {note} size before adding another release")
        pending[note] = (key, part)
    for note, (key, part) in pending.items():
        result = setup.api(note, f"tabs/{key}/append", password, {"text": part})
        setup.require(result["ok"] and result["tabId"] == key, "Note append failed")
        setup.part_text(note, pin, setup.tab_text(note, password, key))
        print("Read back", note)
    files, _ = setup.download(pin, password)
    print("Verified", len(files), "files from three notes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    paths = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().strip("\0").split("\0")
    commit = None
    if args.publish:
        setup.require(not subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT),
                      "Publish from a clean commit")
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        paths = subprocess.check_output(["git", "ls-tree", "-rz", "--name-only", commit], cwd=ROOT).decode().strip("\0").split("\0")
    parts, pin = build(paths, commit)
    out = ROOT / "dist"
    out.mkdir(exist_ok=True)
    source = (subprocess.check_output(["git", "show", f"{commit}:setup.py"], cwd=ROOT).decode()
              if commit else (ROOT / "setup.py").read_text(encoding="utf-8"))
    installer = source.replace('PIN = ""', f'PIN = "{pin}"', 1)
    (out / "setup.py").write_text(installer, encoding="utf-8")
    for note, text in parts.items():
        (out / (note + ".txt")).write_text(text, encoding="ascii")
    print("Release SHA-256:", pin)
    print("Note lengths:", [len(p) for p in parts.values()])
    if args.publish:
        publish(parts, pin, getpass.getpass())


if __name__ == "__main__":
    main()

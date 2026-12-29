"""AutoWeb standalone installer. Only Python's standard library is required."""
import argparse
import base64
import getpass
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

PIN = ""  # Filled in the independently distributed release installer.
NOTES = ("autoweb1", "autoweb2", "autoweb3")
LIMIT = 4 * 1024 * 1024
RECEIPT = ".autoweb-release.json"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("ascii")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("Redirect blocked. Note credentials may only go to aiaska.me")


def api(note, endpoint, password, data=None):
    require(note in NOTES, "Unexpected note")
    url = f"https://aiaska.me/api/note/{note}/{endpoint}"
    req = urllib.request.Request(url, headers={
        "X-Note-Password": password, "Accept": "application/json",
        "User-Agent": "AutoWeb/2.5.0 (Python urllib)", "Content-Type": "application/json"
    }, data=canonical(data) if data is not None else None)
    with urllib.request.build_opener(NoRedirect).open(req, timeout=30) as response:
        raw = response.read(LIMIT + 1)
        require(len(raw) <= LIMIT, f"{note} response too large")
        return json.loads(raw)


def note_text(note, password):
    tabs = api(note, "data", password)["tabs"]
    require(len(tabs) == 1, f"Expected one dedicated tab in {note}")
    return next(iter(tabs.values()))["data"]["text"]


def part_text(note, pin, contents):
    pattern = r"AW1-" + note + "-" + pin + r":([A-Za-z0-9+/=\s]+?):END-AW1"
    matches = re.findall(pattern, contents)
    require(len(matches) == 1, f"Missing or duplicated release part in {note}")
    return "".join(matches[0].split())


def download(pin, password):
    require(re.fullmatch("[0-9a-f]{64}", pin), "Supply a trusted release SHA-256 digest")
    body = "".join(part_text(note, pin, note_text(note, password)) for note in NOTES)
    raw = base64.b64decode(body, validate=True)
    require(len(raw) <= LIMIT and digest(raw) == pin, "Release checksum mismatch")
    return unpack(raw)


def validate_paths(paths):
    seen = set()
    for name in paths:
        parts = name.split("/")
        require(name in ("VERSION", "README.md", "setup.py", ".gitignore") or
                (len(parts) > 1 and parts[0] in ("autoweb", "examples", "tests", "docs", "tools")),
                "Unexpected release file")
        require(all(re.fullmatch(r"[A-Za-z0-9_.-]+", p) and not p.endswith(".")
                    and not PureWindowsPath(p).is_reserved() and p not in (".git", "__pycache__")
                    for p in parts), "Unsafe release path")
        require(name.lower() not in seen, "Duplicate release path")
        seen.add(name.lower())
    require({"version", "autoweb/index.mjs", "autoweb/__init__.py"} <= seen, "Incomplete release")


def unpack(raw):
    obj = json.loads(raw)
    require(obj["format"] == 1, "Unknown release format")
    files = {path: value.encode("utf-8") for path, value in obj["files"].items()}
    validate_paths(files)
    hashes = {path: digest(value) for path, value in files.items()}
    require(hashes == obj["sha256"], "File integrity failure")
    require(files["VERSION"].decode().strip() == obj["version"], "Version mismatch")
    return files, {"version": obj["version"], "sha256": hashes, "release": digest(raw)}


def linked(path):
    return path.is_symlink() or bool(getattr(path.lstat(), "st_file_attributes", 0) & 0x400)


def verify(root, expected=None):
    require(root.is_dir() and not linked(root), "Missing or linked installation")
    receipt = json.loads((root / RECEIPT).read_bytes())
    hashes = receipt["sha256"]
    validate_paths(hashes)
    files = {}
    for name, checksum in hashes.items():
        path = root
        for part in name.split("/"):
            path = path / part
            require(not linked(path), "Linked release file")
        raw = path.read_bytes()
        require(digest(raw) == checksum, f"Modified file: {name}")
        files[name] = raw.decode()
    raw = canonical(dict(format=1, version=receipt["version"], files=files, sha256=hashes))
    require(digest(raw) == receipt["release"], "Invalid installation receipt")
    require(not expected or expected == receipt["release"], "Installed release differs from trusted digest")
    return receipt


def preserve(root, dest, receipt):
    for parent, dirs, names in os.walk(root):
        for item in dirs + names:
            require(not linked(Path(parent) / item), "Move links out of install folder before updating")
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in names:
            path = Path(parent) / name
            rel = path.relative_to(root)
            if rel.as_posix() in receipt["sha256"] or rel.as_posix() == RECEIPT:
                continue
            target = dest / rel
            require(not target.exists(), f"User file collision: {rel}")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)


def install(root, files, receipt, update=False):
    require(root.exists() == update, "Use update for an existing AutoWeb install or choose an unused folder")
    validate_paths(files)
    previous = verify(root) if update else None
    backup = root.with_name(root.name + ".previous")
    root.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root.parent) as temp:
        stage = Path(temp) / "release"
        stage.mkdir()
        for name, raw in files.items():
            file = stage / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(raw)
        (stage / RECEIPT).write_bytes(canonical(receipt))
        verify(stage, receipt["release"])
        if previous:
            preserve(root, stage, previous)
            if backup.exists():
                verify(backup)
                archive = root.with_name(root.name + ".previous." + os.urandom(4).hex())
                backup.rename(archive)
            root.rename(backup)
        try:
            stage.rename(root)
        except BaseException:
            if previous:
                backup.rename(root)
            raise


def rollback(root):
    backup = root.with_name(root.name + ".previous")
    prev = verify(backup)
    files = {path: (backup / path).read_bytes() for path in prev["sha256"]}
    install(root, files, prev, update=True)


def doctor():
    require(sys.version_info >= (3, 10), "Use Python 3.10+")
    node = shutil.which("node")
    require(node, "Node.js 22.4+ is required")
    version = subprocess.check_output([node, "-p", "process.versions.node"], text=True).strip()
    require(tuple(map(int, version.split(".")[:2])) >= (22, 4), "Use Node.js 22.4+")
    print("Python", sys.version.split()[0], "Node", version)
    if os.name == "nt":
        candidates = [Path(os.environ[key]) / suffix
                      for key in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA") if key in os.environ
                      for suffix in ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe")]
        found = [str(path) for path in candidates if path.is_file()]
    else:
        found = [p for name in ("chromium", "google-chrome", "microsoft-edge") if (p := shutil.which(name))]
    print("Browsers:", ", ".join(found) or "No standard installation found. Supply executable in your script.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["install", "update", "verify", "doctor", "rollback"])
    parser.add_argument("--dest", type=Path, default=Path("AutoWeb"))
    parser.add_argument("--sha256", help="Trusted digest obtained independently of the notes")
    args = parser.parse_args()
    root = args.dest.absolute()
    if args.command == "doctor":
        return doctor()
    if args.command == "verify":
        print("Verified", verify(root, args.sha256 or PIN)["release"])
        return
    if args.command == "rollback":
        rollback(root)
        print("Restored", verify(root)["version"])
        return
    doctor()
    pin = args.sha256 or PIN or input("Trusted release SHA-256: ").strip()
    files, receipt = download(pin, getpass.getpass())
    print("Verified", len(files), "files for AutoWeb", receipt["version"])
    install(root, files, receipt, update=args.command == "update")
    print("Installed in", root, "No downloaded code was executed.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
        sys.exit(f"AutoWeb: {error}")

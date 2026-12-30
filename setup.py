"""AutoWeb standalone installer. Only Python's standard library is required."""
import argparse
import base64
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zlib

try:
    # Validate Windows names even when building the release on another OS.
    from ntpath import isreserved
except ImportError:  # Python 3.10–3.12, limited to the ASCII path alphabet below
    def isreserved(name):
        return re.fullmatch(r"CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]", name.partition(".")[0].upper()) is not None

PIN = ""  # Filled in the independently distributed release installer.
RELEASE_TAB = "AutoWeb Releases 3.1"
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
        "User-Agent": "AutoWeb/3.1.1 (Python urllib)", "Content-Type": "application/json"
    }, data=canonical(data) if data is not None else None)
    with urllib.request.build_opener(NoRedirect).open(req, timeout=30) as response:
        raw = response.read(LIMIT + 1)
        require(len(raw) <= LIMIT, f"{note} response too large")
        return json.loads(raw)


def release_tab(note, password):
    tabs = api(note, "tabs", password)["tabs"]
    found = [t for t in tabs if t["title"] == RELEASE_TAB]
    if not found:
        return None
    require(len(found) == 1 and found[0]["type"] == "text", f"Ambiguous release tab in {note}")
    key = found[0]["id"]
    require(re.fullmatch("t_[a-zA-Z0-9_-]{1,64}", key), "Invalid release tab ID")
    return key


def tab_text(note, password, key):
    tab = api(note, f"tabs/{key}/data", password)
    require(tab["id"] == key and (key == "t1" or tab["title"] == RELEASE_TAB),
            f"Unexpected release tab in {note}")
    return tab["data"]["text"]


def note_text(note, password, pin):
    # 3.0.x and earlier stay in the original t1. Never concatenate release tabs.
    key = release_tab(note, password)
    if key:
        current = tab_text(note, password, key)
        if pin in current:
            return current
    return tab_text(note, password, "t1")


def release_part(note, pin, contents):
    pattern = r"(AW[12])-" + note + "-" + pin + r":([A-Za-z0-9+/=\s]+?):END-\1"
    matches = re.findall(pattern, contents)
    require(len(matches) == 1, f"Missing or duplicated release part in {note}")
    version, text = matches[0]
    return version, "".join(text.split())


def part_text(note, pin, contents):
    return release_part(note, pin, contents)[1]


def release_digest(value):
    pin = value.strip().lower()
    require(re.fullmatch("[0-9a-f]{64}", pin),
            "The release SHA-256 must contain 64 hexadecimal characters. "
            "Copy it from the trusted release or use its pinned installer. The notepad password comes next.")
    return pin


def download(pin, password):
    pin = release_digest(pin)
    parts = [release_part(note, pin, note_text(note, password, pin)) for note in NOTES]
    require(len({version for version, _ in parts}) == 1, "Mixed release formats")
    body = "".join(text for _, text in parts)
    raw = base64.b64decode(body, validate=True)
    if parts[0][0] == "AW2":
        # Bound expansion before trusting any downloaded content.
        stream = zlib.decompressobj()
        try:
            raw = stream.decompress(raw, LIMIT + 1)
        except zlib.error as error:
            raise ValueError("Invalid compressed release") from error
        require(stream.eof and not stream.unused_data and len(raw) <= LIMIT,
                "Truncated, oversized or trailing compressed release data")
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
                    and not isreserved(p) and p.lower() not in (".git", "__pycache__")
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


def check_destination(root, update):
    if update:
        require(root.exists(), f"No installation at {root}. Check the folder or run python setup.py install.")
    else:
        require(not root.exists(), f"{root} already exists. For an existing installation, run python setup.py update.")


def install(root, files, receipt, update=False):
    check_destination(root, update)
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
    parser.add_argument("--sql-check", choices=["edge", "chrome", "chromium"],
                        help="After a verified install/update, start the interactive SQL Lab control check")
    args = parser.parse_args()
    if args.sql_check and args.command not in ("install", "update"):
        parser.error("--sql-check requires install or update")
    root = args.dest.absolute()
    if args.command == "doctor":
        return doctor()
    pin = release_digest(args.sha256) if args.sha256 is not None else PIN
    if args.command == "verify":
        receipt = verify(root, pin)
        print("Verified", len(receipt["sha256"]), "files for AutoWeb", receipt["version"])
        print("Release SHA-256:", receipt["release"])
        return
    if args.command == "rollback":
        rollback(root)
        print("Restored", verify(root)["version"])
        return
    update = args.command == "update"
    check_destination(root, update)
    doctor()
    if not pin:
        pin = release_digest(input("Trusted release SHA-256 (64 hex characters, password comes next): "))
    files, receipt = download(pin, getpass.getpass("Notepad password (hidden): "))
    diagnostic = "tools/sql_lab_check.py"
    if args.sql_check:
        require(diagnostic in files, "This release has no SQL Lab check")
    print("Verified", len(files), "files for AutoWeb", receipt["version"])
    install(root, files, receipt, update=update)
    print("Updated" if update else "Installed", "AutoWeb", receipt["version"], "in", root)
    print("Success. Run python setup.py verify to check the installed files.")
    if args.sql_check:
        verify(root, pin)
        print("Starting the verified SQL Lab check.", flush=True)
        status = subprocess.run([sys.executable, "-I", str(root / diagnostic), args.sql_check]).returncode
        if status:
            sys.exit("AutoWeb is installed. The SQL Lab check did not finish. You can rerun it separately.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
        sys.exit(f"AutoWeb: {error}")

"""Shared locator descriptions and local data utilities."""
from typing import Generic, TypeVar
import csv
import json
from pathlib import Path


def read_data(path):
    path = Path(path)
    if path.suffix.lower() in (".xlsx", ".sqlite", ".sqlite3"):
        from .tools.sheets import read_sheet
        return read_sheet(path)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        if path.suffix.lower() == ".csv":
            return list(csv.DictReader(stream))
        return json.load(stream)


def write_data(path, data):
    path = Path(path)
    if path.suffix.lower() in (".xlsx", ".sqlite", ".sqlite3"):
        from .tools.sheets import write_sheet
        return write_sheet(path, data)
    with path.open("w", encoding="utf-8", newline="") as stream:
        if path.suffix.lower() == ".csv":
            keys = dict.fromkeys(k for row in data for k in row)
            writer = csv.DictWriter(stream, fieldnames=list(keys))
            writer.writeheader()
            writer.writerows(data)
        else:
            json.dump(data, stream, ensure_ascii=False, indent=2)


def options(browser, profile, headless, executable, timeout, origins, approvals,
            upload_dir, download_dir, artifact_dir, dry_run, log):
    return dict(browser=browser, profile=profile, headless=headless,
                executable=str(executable) if executable else None,
                timeout=timeout, origins=origins, approvals=approvals, dryRun=dry_run, log=bool(log),
                uploadDir=str(upload_dir) if upload_dir else None,
                downloadDir=str(download_dir) if download_dir else None,
                artifactDir=str(artifact_dir) if artifact_dir else None)


class Remote:
    def __init__(self, bridge, page_id, spec=None):
        self._bridge = bridge
        self.id = page_id
        self._spec = spec

    def _send(self, method, *args):
        return self._bridge.send(method, args, self.id, self._spec)


_Locator = TypeVar("_Locator")


class Scope(Remote, Generic[_Locator]):
    def __init__(self, bridge, page_id, scopes=()):
        super().__init__(bridge, page_id)
        self._scopes = scopes

    def _scope(self, kind, selector):
        return type(self)(self._bridge, self.id, (*self._scopes, dict(kind=kind, selector=selector)))

    def frame(self, selector: str):
        return self._scope("frame", selector)

    def shadow(self, selector: str):
        return self._scope("shadow", selector)

    def _find(self, kind, value, extra=None) -> _Locator:
        return self._locator(self._bridge, self.id, dict(scopes=self._scopes, kind=kind, value=value, extra=extra))

    def find(self, description: str) -> _Locator:
        """Match a uniquely named visible control. Fuzzy matches require review."""
        return self._find("smart", description)

    def locator(self, css: str) -> _Locator:
        return self._find("css", css)

    def table(self, css: str) -> _Locator:
        return self.locator(css)

    def label(self, value: str) -> _Locator:
        return self._find("label", value)

    def role(self, role: str, name: str | None = None) -> _Locator:
        return self._find("role", role, name)

    def text(self, value: str) -> _Locator:
        return self._find("text", value)

    def xpath(self, value: str) -> _Locator:
        return self._find("xpath", value)

    def placeholder(self, value: str) -> _Locator:
        return self._find("placeholder", value)

    def test_id(self, value: str) -> _Locator:
        return self._find("testId", value)

    def attr(self, name: str, value: str) -> _Locator:
        return self._find("attr", name, value)


def window_control(action="probe", *, title=None, name=None, approved=False):
    """Windows only. Find a named visible web control or explicitly invoke it."""
    import subprocess
    from .bridge import AutoWebError

    if action not in ("probe", "find", "invoke") or (action != "probe" and not (title and name)):
        raise ValueError("Supply exact window and control names")
    if action == "invoke" and approved is not True:
        raise AutoWebError("Approval", "Explicit approval required")
    script = Path(__file__).parent / "tools" / "window.ps1"
    request = json.dumps(dict(title=title, name=name, action=action, approved=approved))
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-File", str(script)],
                            input=request + "\n", capture_output=True, timeout=10, encoding="utf-8")
    if result.returncode:
        raise AutoWebError("Accessibility", "Check Windows policy and unique visible control names")
    return json.loads(result.stdout)

"""Shared locator descriptions and local data utilities."""
from typing import Generic, TypeVar
import tempfile
import os
import json
from pathlib import Path

from .tools.rows import iter_data, parse_json, validate_json_keys, write_rows


def write_workbook(path, sheets):
    from .tools.sheets import write_workbook as write
    return write(path, sheets)


def read_data(path, *, sheet=None):
    path = Path(path)
    ext = path.suffix.lower()
    if sheet is not None and ext != ".xlsx":
        raise ValueError("Only workbooks support named sheets")
    if ext in (".xlsx", ".sqlite", ".sqlite3"):
        from .tools.sheets import read_sheet
        return read_sheet(path, sheet)
    if ext in (".csv", ".jsonl"):
        return list(iter_data(path))
    with path.open(encoding="utf-8-sig") as stream:
        return parse_json(stream.read())


def _local(method, *args):
    from .bridge import Bridge
    engine = Bridge()
    try:
        return engine.send(method, args).result()
    finally:
        engine.stop()


def recovery(checkpoint, decision=None):
    """Inspect or reconcile an inactive batch without launching a browser."""
    return _local("recovery", str(checkpoint), decision)


def migrate(flow):
    return _local("migrate", flow)


def render_report(stats):
    return _local("renderReport", stats)


def prepare_rows(rows, *, join=None, where=None, transform=None, columns=None,
                 required=(), key=None, expected_rows=None):
    return _local("prepareRows", list(rows), dict(join=join, where=where, transform=transform or {},
                  columns=columns, required=required, key=key, expectedRows=expected_rows))


def write_data(path, data, *, safe_csv=False):
    path = Path(path)
    if path.suffix.lower() in (".xlsx", ".sqlite", ".sqlite3"):
        from .tools.sheets import write_sheet
        return write_sheet(path, data)
    if path.suffix.lower() == ".jsonl":
        return write_rows(path, data)
    if path.suffix.lower() == ".csv":
        rows = list(data)
        keys = list(dict.fromkeys(k for row in rows for k in row))
        expanded = ({key: row.get(key) for key in keys} for row in rows)
        write_rows(path, expanded, safe_csv=safe_csv)
        return
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False,
                                         encoding="utf-8", newline="") as stream:
            temp = Path(stream.name)
            validate_json_keys(data)
            json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if temp:
            temp.unlink(missing_ok=True)


def options(browser, profile, headless, executable, timeout, origins, approvals,
            upload_dir, download_dir, artifact_dir, dry_run, log, strict, launch_timeout):
    return dict(browser=browser, profile=profile, headless=headless,
                executable=str(executable) if executable else None, launchTimeout=launch_timeout,
                timeout=timeout, origins=origins, approvals=approvals, dryRun=dry_run, log=bool(log), strict=bool(strict),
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


class Waits:
    """Use the same helpers in synchronous and asynchronous scripts."""
    def __init__(self, page):
        self.page = page

    def until_ready(self, timeout=None):
        return self.page.wait_until({"ready": True}, timeout)

    def until_text(self, text, timeout=None):
        return self.page.wait_until({"text": text}, timeout)

    def until_stable(self, ms=300, timeout=None):
        return self.page.wait_until({"stable": ms}, timeout)

    def until_network_idle(self, ms=500, timeout=None):
        return self.page.wait_until({"idle": ms}, timeout)

    def until_visible(self, css, timeout=None):
        return self.page.wait_until({"visible": css}, timeout)

    def until_enabled(self, css, timeout=None):
        return self.page.wait_until({"enabled": css}, timeout)

    def until_spinner_disappears(self, css=".spinner,[aria-busy=true]", timeout=None):
        return self.page.wait_until({"hidden": css}, timeout)

    def until_table_loaded(self, css="table", rows=1, timeout=None):
        return self.page.wait_until({"table": {"css": css, "rows": rows}}, timeout)

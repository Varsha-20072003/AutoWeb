"""Synchronous Python interface."""
import concurrent.futures
import time
from .bridge import Bridge, AutoWebError
from .common import Remote, Scope, options


class _Calls(Remote):
    def _call(self, method, *args):
        return self._send(method, *args).result()


class Locator(_Calls):

    def click(self, *, approval: str | None = None, timeout: int | None = None, expect=None) -> None:
        return self._call("click", dict(approval=approval, timeout=timeout, expect=expect))

    def double_click(self, *, approval: str | None = None, timeout: int | None = None) -> None:
        return self._call("doubleClick", dict(approval=approval, timeout=timeout))

    def right_click(self, *, approval: str | None = None, timeout: int | None = None) -> None:
        return self._call("rightClick", dict(approval=approval, timeout=timeout))

    def hover(self, *, approval: str | None = None, timeout: int | None = None) -> None:
        return self._call("hover", dict(approval=approval, timeout=timeout))

    def scroll(self, *, approval: str | None = None, timeout: int | None = None) -> None:
        return self._call("scroll", dict(approval=approval, timeout=timeout))

    def clear(self, *, approval: str | None = None, timeout: int | None = None, expect=None, verify=True) -> None:
        return self._call("clear", dict(approval=approval, timeout=timeout, expect=expect, verify=verify))

    def check(self, *, approval: str | None = None, timeout: int | None = None, expect=None, verify=True) -> None:
        return self._call("check", dict(approval=approval, timeout=timeout, expect=expect, verify=verify))

    def uncheck(self, *, approval: str | None = None, timeout: int | None = None, expect=None, verify=True) -> None:
        return self._call("uncheck", dict(approval=approval, timeout=timeout, expect=expect, verify=verify))

    def fill(self, value: str, *, approval: str | None = None, timeout: int | None = None, expect=None, verify=True) -> None:
        return self._call("fill", value, dict(approval=approval, timeout=timeout, expect=expect, verify=verify))

    def type(self, value: str, *, approval: str | None = None, timeout: int | None = None) -> None:
        return self._call("type", value, dict(approval=approval, timeout=timeout))

    def select(self, value: str, *, approval: str | None = None, timeout: int | None = None, expect=None, verify=True) -> None:
        return self._call("select", value, dict(approval=approval, timeout=timeout, expect=expect, verify=verify))

    def press(self, value: str, *, approval: str | None = None, timeout: int | None = None) -> None:
        return self._call("press", value, dict(approval=approval, timeout=timeout))

    def upload(self, value: str, *, approval: str | None = None, timeout: int | None = None) -> None:
        return self._call("upload", value, dict(approval=approval, timeout=timeout))

    def drag_to(self, target, *, approval: str | None = None, timeout: int | None = None) -> None:
        return self._call("dragTo", target._spec, dict(approval=approval, timeout=timeout))

    def wait(self, timeout=None) -> None:
        return self._call("wait", dict(timeout=timeout))

    def text(self) -> str:
        return self._call("text")

    def html(self) -> str:
        return self._call("html")

    def value(self) -> str:
        return self._call("value")

    def checked(self) -> bool:
        return self._call("checked")

    def count(self) -> int:
        return self._call("count")

    def rows(self) -> list[dict]:
        return self._call("rows")

    def attribute(self, name: str) -> str | None:
        return self._call("attribute", name)

    def screenshot(self, name: str, *, approval=None) -> str | None:
        return self._call("screenshot", name, dict(approval=approval))

    def collect(self, next_button=None, limit=20, checkpoint=None, approval=None) -> list[dict]:
        return self._call("collect", dict(next=next_button._spec if next_button else None, limit=limit, checkpoint=checkpoint, approval=approval))


class Page(Scope[Locator], _Calls):
    _locator = Locator

    def extract(self, **fields) -> dict:
        return self._call("extract", fields)

    def extract_many(self, root: str, **fields) -> list[dict]:
        return self._call("extract", fields, dict(root=root))

    def harvest(self, *, table=None, root=None, fields=None, next=None, scroll=None,
                  limit=20, key=None, settle=350, columns=None, required=(), expected_rows=None,
                  report=False, validate=False, approval=None) -> list[dict] | dict:
        return self._call("harvest", dict(table=table, root=root, fields=fields, next=next,
                                            scroll=scroll, limit=limit, key=key, settle=settle,
                                            columns=columns, required=required, expectedRows=expected_rows,
                                            report=report, validate=validate, approval=approval))

    def inspect_network(self, limit=200):
        return self._call("inspectNetwork", limit)

    def network_history(self):
        return self._call("networkHistory")

    def record(self, *, extended=False):
        """Start a visible recording on this tab. Field values are always placeholders."""
        self._call("record", dict(extended=extended))
        return self

    def switch_recording(self, page):
        if self._bridge is not page._bridge:
            raise ValueError("Choose a tab in this browser")
        self._call("switchRecording", page.id)
        return page

    def pause(self):
        self._call("pause")

    def resume(self):
        self._call("resume")

    def stop(self) -> dict:
        return self._call("stop")

    def generate(self, flow, language="python", browser="edge") -> str:
        return self._call("generate", flow, language, browser)

    def goto(self, url: str) -> None:
        return self._call("goto", url)

    def title(self) -> str:
        return self._call("title")

    def url(self) -> str:
        return self._call("url")

    def reload(self) -> None:
        return self._call("reload")

    def back(self) -> None:
        return self._call("back")

    def forward(self) -> None:
        return self._call("forward")

    def activate(self) -> None:
        return self._call("activate")

    def close(self) -> None:
        return self._call("close")

    def pick(self, timeout=60000) -> list | None:
        return self._call("pick", timeout)

    def screenshot(self, name: str, *, approval=None) -> str | None:
        return self._call("screenshot", name, dict(approval=approval))

    def dialog(self, accept=False, prompt_text='', *, approval=None) -> None:
        return self._call("dialog", accept, prompt_text, dict(approval=approval))

    def scroll_by(self, pixels: int) -> None:
        return self._call("scrollBy", pixels)

    def suggest(self, text: str) -> list:
        return self._call("suggest", text)

    def wait_until(self, condition, timeout=None):
        """Wait for every specified condition within one deadline."""
        return self._call("waitUntil", condition, dict(timeout=timeout))

    @property
    def wait(self):
        from .common import Waits
        return Waits(self)

    def wait_for(self, selector: str, timeout=None) -> None:
        return self._call("waitFor", selector, dict(timeout=timeout))

    def wait_for_url(self, part: str, timeout=None) -> None:
        return self._call("waitForUrl", part, dict(timeout=timeout))

    def download(self, trigger, name, timeout=None, approval=None) -> str | None:
        return self._call("download", trigger._spec, name, dict(timeout=timeout, approval=approval))

    def wait_for_request(self, part: str, *, method=None, status=None, timeout=None, trigger=None, approval=None) -> dict:
        return self._call("waitForRequest", part, dict(method=method, status=status, timeout=timeout, approval=approval, trigger=trigger._spec if trigger else None))

    def wait_for_response(self, part: str, *, method=None, status=None, timeout=None, trigger=None, approval=None) -> dict:
        return self._call("waitForResponse", part, dict(method=method, status=status, timeout=timeout, approval=approval, trigger=trigger._spec if trigger else None))


class Browser:
    """Use with to open and clean up an owned browser. Timeouts are in milliseconds."""
    def __init__(self, browser="edge", *, profile="default", headless=False,
                 executable=None, timeout=10000, launch_timeout=30000, origins=None, approvals=None,
                 upload_dir=None, download_dir=None, artifact_dir=None, dry_run=False, log=False, strict=False):
        self.options = options(browser, profile, headless, executable, timeout, origins,
                               approvals, upload_dir, download_dir, artifact_dir, dry_run, log, strict, launch_timeout)
        self._bridge = None

    def _call(self, method, *args):
        if self._bridge is None:
            raise AutoWebError("Disconnected", "Call start or use a context manager")
        return self._bridge.send(method, args).result()

    def start(self):
        if self._bridge is not None:
            raise AutoWebError("Session", "Browser already started")
        self._bridge = Bridge()
        try:
            self._call("launch", self.options)
        except BaseException:
            self._bridge.stop()
            self._bridge = None
            raise
        return self

    __enter__ = start

    def __exit__(self, *_):
        self.close()

    def close(self):
        if self._bridge is not None:
            try:
                self._call("closeBrowser")
            finally:
                self._bridge.stop()
                self._bridge = None

    def disconnect(self):
        self._call("disconnect")
        self.close()

    def restart(self):
        self.close()
        return self.start()

    def new_page(self, *, new_window=False) -> Page:
        return Page(self._bridge, self._call("newPage", dict(newWindow=new_window)))

    def pages(self) -> list[Page]:
        return [Page(self._bridge, i) for i in self._call("pages")]

    def cancel(self) -> None:
        return self._call("cancel")

    def preview(self) -> list:
        return self._call("preview")

    def run(self, items, job, *, workers=2, interval=0):
        """Run job(page, item, index) in bounded tabs. Use AsyncBrowser for job deadlines."""
        if not 1 <= workers <= 32 or interval < 0:
            raise ValueError("Invalid worker count or interval")

        def task(index, item):
            page = self.new_page()
            try:
                return dict(ok=True, value=job(page, item, index))
            except Exception as exc:
                return dict(ok=False, error=getattr(exc, "code", type(exc).__name__))
            finally:
                page.close()

        with concurrent.futures.ThreadPoolExecutor(workers) as pool:
            results = []
            for index, item in enumerate(items):
                if index and interval:
                    time.sleep(interval / 1000)
                results.append(pool.submit(task, index, item))
            return [r.result() for r in results]

    def run_workflow(self, flow, *, inputs=None, rows=None, max_steps=10000, max_tabs=5,
                           network=False, timeout=300000):
        """Run a validated workflow in dedicated tabs. Only emitted data is returned."""
        return self._call("runWorkflow", flow, dict(inputs=inputs or {}, rows=rows or [],
                           maxSteps=max_steps, maxTabs=max_tabs, network=network, timeout=timeout))

    def record(self, page=None, *, extended=False):
        """Pass the page to record explicitly when multiple tabs are open."""
        if page is None:
            pages = self.pages()
            if len(pages) != 1:
                raise AutoWebError("Recording", "Specify which page to record")
            page = pages[0]
        return page.record(extended=extended)

    def batch(self, items, job, *, checkpoint, key, revision="1", read_only=False, **options):
        """Resume an ordered, JSON-serializable batch. Ambiguous writes need review."""
        items = list(items)
        state = self._call("journalOpen", items, dict(checkpoint=str(checkpoint), key=key,
                                                     revision=revision, readOnly=read_only))

        def run_one(page, index, _):
            self._call("journalBegin", index)
            try:
                value = job(page, items[index], index)
                result = dict(ok=True, value=value)
            except Exception as exc:
                result = dict(ok=False, error=getattr(exc, "code", type(exc).__name__))
            self._call("journalFinish", index, result)
            return result

        try:
            outcomes = self.run(state["pending"], run_one, **options)
            for index, outcome in zip(state["pending"], outcomes):
                state["results"][index] = outcome["value"] if outcome["ok"] else outcome
            return state["results"]
        finally:
            self._call("journalClose")

"""Async Python interface."""
import asyncio
from .bridge import Bridge, AutoWebError
from .common import Remote, Scope, options


class _Calls(Remote):
    async def _call(self, method, *args):
        return await self._bridge.wait(self._send(method, *args))


class AsyncLocator(_Calls):

    async def click(self, *, approval: str | None = None, timeout: int | None = None, expect=None) -> None:
        return await self._call("click", dict(approval=approval, timeout=timeout, expect=expect))

    async def double_click(self, *, approval: str | None = None, timeout: int | None = None) -> None:
        return await self._call("doubleClick", dict(approval=approval, timeout=timeout))

    async def right_click(self, *, approval: str | None = None, timeout: int | None = None) -> None:
        return await self._call("rightClick", dict(approval=approval, timeout=timeout))

    async def hover(self, *, approval: str | None = None, timeout: int | None = None) -> None:
        return await self._call("hover", dict(approval=approval, timeout=timeout))

    async def scroll(self, *, approval: str | None = None, timeout: int | None = None) -> None:
        return await self._call("scroll", dict(approval=approval, timeout=timeout))

    async def clear(self, *, approval: str | None = None, timeout: int | None = None, expect=None, verify=True) -> None:
        return await self._call("clear", dict(approval=approval, timeout=timeout, expect=expect, verify=verify))

    async def check(self, *, approval: str | None = None, timeout: int | None = None, expect=None, verify=True) -> None:
        return await self._call("check", dict(approval=approval, timeout=timeout, expect=expect, verify=verify))

    async def uncheck(self, *, approval: str | None = None, timeout: int | None = None, expect=None, verify=True) -> None:
        return await self._call("uncheck", dict(approval=approval, timeout=timeout, expect=expect, verify=verify))

    async def fill(self, value: str, *, approval: str | None = None, timeout: int | None = None, expect=None, verify=True) -> None:
        return await self._call("fill", value, dict(approval=approval, timeout=timeout, expect=expect, verify=verify))

    async def type(self, value: str, *, approval: str | None = None, timeout: int | None = None) -> None:
        return await self._call("type", value, dict(approval=approval, timeout=timeout))

    async def select(self, value: str, *, approval: str | None = None, timeout: int | None = None, expect=None, verify=True) -> None:
        return await self._call("select", value, dict(approval=approval, timeout=timeout, expect=expect, verify=verify))

    async def press(self, value: str, *, approval: str | None = None, timeout: int | None = None) -> None:
        return await self._call("press", value, dict(approval=approval, timeout=timeout))

    async def upload(self, value: str, *, approval: str | None = None, timeout: int | None = None) -> None:
        return await self._call("upload", value, dict(approval=approval, timeout=timeout))

    async def drag_to(self, target, *, approval: str | None = None, timeout: int | None = None) -> None:
        return await self._call("dragTo", target._spec, dict(approval=approval, timeout=timeout))

    async def wait(self, timeout=None) -> None:
        return await self._call("wait", dict(timeout=timeout))

    async def text(self) -> str:
        return await self._call("text")

    async def html(self) -> str:
        return await self._call("html")

    async def value(self) -> str:
        return await self._call("value")

    async def checked(self) -> bool:
        return await self._call("checked")

    async def count(self) -> int:
        return await self._call("count")

    async def rows(self) -> list[dict]:
        return await self._call("rows")

    async def attribute(self, name: str) -> str | None:
        return await self._call("attribute", name)

    async def screenshot(self, name: str, *, approval=None) -> str | None:
        return await self._call("screenshot", name, dict(approval=approval))

    async def collect(self, next_button=None, limit=20, checkpoint=None, approval=None) -> list[dict]:
        return await self._call("collect", dict(next=next_button._spec if next_button else None, limit=limit, checkpoint=checkpoint, approval=approval))


class AsyncPage(Scope[AsyncLocator], _Calls):
    _locator = AsyncLocator

    async def extract(self, **fields) -> dict:
        return await self._call("extract", fields)

    async def extract_many(self, root: str, **fields) -> list[dict]:
        return await self._call("extract", fields, dict(root=root))

    async def harvest(self, *, table=None, root=None, fields=None, next=None, scroll=None,
                  limit=20, key=None, settle=350, columns=None, required=(), expected_rows=None,
                  report=False, validate=False, approval=None) -> list[dict] | dict:
        return await self._call("harvest", dict(table=table, root=root, fields=fields, next=next,
                                            scroll=scroll, limit=limit, key=key, settle=settle,
                                            columns=columns, required=required, expectedRows=expected_rows,
                                            report=report, validate=validate, approval=approval))

    async def inspect_network(self, limit=200):
        return await self._call("inspectNetwork", limit)

    async def network_history(self):
        return await self._call("networkHistory")

    async def record(self, *, extended=False):
        """Start a visible recording on this tab. Field values are always placeholders."""
        await self._call("record", dict(extended=extended))
        return self

    async def switch_recording(self, page):
        if self._bridge is not page._bridge:
            raise ValueError("Choose a tab in this browser")
        await self._call("switchRecording", page.id)
        return page

    async def pause(self):
        await self._call("pause")

    async def resume(self):
        await self._call("resume")

    async def stop(self) -> dict:
        return await self._call("stop")

    async def generate(self, flow, language="python", browser="edge") -> str:
        return await self._call("generate", flow, language, browser)

    async def goto(self, url: str) -> None:
        return await self._call("goto", url)

    async def title(self) -> str:
        return await self._call("title")

    async def url(self) -> str:
        return await self._call("url")

    async def reload(self) -> None:
        return await self._call("reload")

    async def back(self) -> None:
        return await self._call("back")

    async def forward(self) -> None:
        return await self._call("forward")

    async def activate(self) -> None:
        return await self._call("activate")

    async def close(self) -> None:
        return await self._call("close")

    async def pick(self, timeout=60000) -> list | None:
        return await self._call("pick", timeout)

    async def screenshot(self, name: str, *, approval=None) -> str | None:
        return await self._call("screenshot", name, dict(approval=approval))

    async def dialog(self, accept=False, prompt_text='', *, approval=None) -> None:
        return await self._call("dialog", accept, prompt_text, dict(approval=approval))

    async def scroll_by(self, pixels: int) -> None:
        return await self._call("scrollBy", pixels)

    async def suggest(self, text: str) -> list:
        return await self._call("suggest", text)

    async def wait_until(self, condition, timeout=None):
        """Wait for every specified condition within one deadline."""
        return await self._call("waitUntil", condition, dict(timeout=timeout))

    @property
    def wait(self):
        from .common import Waits
        return Waits(self)

    async def wait_for(self, selector: str, timeout=None) -> None:
        return await self._call("waitFor", selector, dict(timeout=timeout))

    async def wait_for_url(self, part: str, timeout=None) -> None:
        return await self._call("waitForUrl", part, dict(timeout=timeout))

    async def download(self, trigger, name, timeout=None, approval=None) -> str | None:
        return await self._call("download", trigger._spec, name, dict(timeout=timeout, approval=approval))

    async def wait_for_request(self, part: str, *, method=None, status=None, timeout=None, trigger=None, approval=None) -> dict:
        return await self._call("waitForRequest", part, dict(method=method, status=status, timeout=timeout, approval=approval, trigger=trigger._spec if trigger else None))

    async def wait_for_response(self, part: str, *, method=None, status=None, timeout=None, trigger=None, approval=None) -> dict:
        return await self._call("waitForResponse", part, dict(method=method, status=status, timeout=timeout, approval=approval, trigger=trigger._spec if trigger else None))


class AsyncBrowser:
    """Use async with to open and clean up an owned browser. Timeouts are in milliseconds."""
    def __init__(self, browser="edge", *, profile="default", headless=False,
                 executable=None, timeout=10000, launch_timeout=30000, origins=None, approvals=None,
                 upload_dir=None, download_dir=None, artifact_dir=None, dry_run=False, log=False, strict=False):
        self.options = options(browser, profile, headless, executable, timeout, origins,
                               approvals, upload_dir, download_dir, artifact_dir, dry_run, log, strict, launch_timeout)
        self._bridge = None

    async def _call(self, method, *args):
        if self._bridge is None:
            raise AutoWebError("Disconnected", "Call start or use a context manager")
        return await self._bridge.wait(self._bridge.send(method, args))

    async def start(self):
        if self._bridge is not None:
            raise AutoWebError("Session", "Browser already started")
        self._bridge = Bridge()
        try:
            await self._call("launch", self.options)
        except BaseException:
            await asyncio.to_thread(self._bridge.stop)
            self._bridge = None
            raise
        return self

    __aenter__ = start

    async def __aexit__(self, *_):
        await self.close()

    async def close(self):
        if self._bridge is not None:
            try:
                await self._call("closeBrowser")
            finally:
                await asyncio.to_thread(self._bridge.stop)
                self._bridge = None

    async def disconnect(self):
        await self._call("disconnect")
        await self.close()

    async def restart(self):
        await self.close()
        return await self.start()

    async def new_page(self, *, new_window=False) -> AsyncPage:
        return AsyncPage(self._bridge, await self._call("newPage", dict(newWindow=new_window)))

    async def pages(self) -> list[AsyncPage]:
        return [AsyncPage(self._bridge, i) for i in await self._call("pages")]

    async def cancel(self) -> None:
        return await self._call("cancel")

    async def preview(self) -> list:
        return await self._call("preview")

    async def run(self, items, job, *, workers=2, interval=0, timeout=60000):
        """Run async job(page, item, index) in bounded tabs and return ordered results."""
        if not 1 <= workers <= 32 or timeout <= 0 or interval < 0:
            raise ValueError("Invalid worker count, interval or timeout")
        slots = asyncio.Semaphore(workers)
        pace = asyncio.Lock()

        async def task(index, item):
            async with slots:
                async with pace:
                    if index and interval:
                        await asyncio.sleep(interval / 1000)
                page = await self.new_page()
                try:
                    value = await asyncio.wait_for(job(page, item, index), timeout / 1000)
                    return dict(ok=True, value=value)
                except Exception as exc:
                    return dict(ok=False, error=getattr(exc, "code", type(exc).__name__))
                finally:
                    await page.close()

        tasks = [asyncio.create_task(task(i, item)) for i, item in enumerate(items)]
        try:
            return await asyncio.gather(*tasks)
        finally:
            for running in tasks:
                if not running.done():
                    running.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    async def run_workflow(self, flow, *, inputs=None, rows=None, max_steps=10000, max_tabs=5,
                           network=False, timeout=300000):
        """Run a validated workflow in dedicated tabs. Only emitted data is returned."""
        return await self._call("runWorkflow", flow, dict(inputs=inputs or {}, rows=rows or [],
                           maxSteps=max_steps, maxTabs=max_tabs, network=network, timeout=timeout))

    async def record(self, page=None, *, extended=False):
        """Pass the page to record explicitly when multiple tabs are open."""
        if page is None:
            pages = await self.pages()
            if len(pages) != 1:
                raise AutoWebError("Recording", "Specify which page to record")
            page = pages[0]
        return await page.record(extended=extended)

    async def batch(self, items, job, *, checkpoint, key, revision="1", read_only=False, **options):
        """Resume an ordered, JSON-serializable batch. Ambiguous writes need review."""
        items = list(items)
        state = await self._call("journalOpen", items, dict(checkpoint=str(checkpoint), key=key,
                                                     revision=revision, readOnly=read_only))

        async def run_one(page, index, _):
            await self._call("journalBegin", index)
            try:
                value = await job(page, items[index], index)
                result = dict(ok=True, value=value)
            except Exception as exc:
                result = dict(ok=False, error=getattr(exc, "code", type(exc).__name__))
            await self._call("journalFinish", index, result)
            return result

        try:
            outcomes = await self.run(state["pending"], run_one, **options)
            for index, outcome in zip(state["pending"], outcomes):
                state["results"][index] = outcome["value"] if outcome["ok"] else outcome
            return state["results"]
        finally:
            await self._call("journalClose")

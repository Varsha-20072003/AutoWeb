"""Async Python interface."""
import asyncio
from .bridge import Bridge, AutoWebError
from .common import Remote, Scope, options


class _Calls(Remote):
    async def _call(self, method, *args):
        return await asyncio.wrap_future(self._send(method, *args))


class AsyncLocator(_Calls):

    async def click(self, *, approval: str | None = None, timeout: int | None = None) -> None:
        return await self._call("click", dict(approval=approval, timeout=timeout))

    async def double_click(self, *, approval: str | None = None, timeout: int | None = None) -> None:
        return await self._call("doubleClick", dict(approval=approval, timeout=timeout))

    async def right_click(self, *, approval: str | None = None, timeout: int | None = None) -> None:
        return await self._call("rightClick", dict(approval=approval, timeout=timeout))

    async def hover(self, *, approval: str | None = None, timeout: int | None = None) -> None:
        return await self._call("hover", dict(approval=approval, timeout=timeout))

    async def scroll(self, *, approval: str | None = None, timeout: int | None = None) -> None:
        return await self._call("scroll", dict(approval=approval, timeout=timeout))

    async def clear(self, *, approval: str | None = None, timeout: int | None = None) -> None:
        return await self._call("clear", dict(approval=approval, timeout=timeout))

    async def check(self, *, approval: str | None = None, timeout: int | None = None) -> None:
        return await self._call("check", dict(approval=approval, timeout=timeout))

    async def uncheck(self, *, approval: str | None = None, timeout: int | None = None) -> None:
        return await self._call("uncheck", dict(approval=approval, timeout=timeout))

    async def fill(self, value: str, *, approval: str | None = None, timeout: int | None = None) -> None:
        return await self._call("fill", value, dict(approval=approval, timeout=timeout))

    async def type(self, value: str, *, approval: str | None = None, timeout: int | None = None) -> None:
        return await self._call("type", value, dict(approval=approval, timeout=timeout))

    async def select(self, value: str, *, approval: str | None = None, timeout: int | None = None) -> None:
        return await self._call("select", value, dict(approval=approval, timeout=timeout))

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

    async def screenshot(self, name: str) -> str | None:
        return await self._call("screenshot", name)

    async def collect(self, next_button=None, limit=20, checkpoint=None) -> list[dict]:
        return await self._call("collect", dict(next=next_button._spec if next_button else None, limit=limit, checkpoint=checkpoint))


class AsyncPage(Scope[AsyncLocator], _Calls):
    _locator = AsyncLocator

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

    async def screenshot(self, name: str) -> str | None:
        return await self._call("screenshot", name)

    async def dialog(self, accept=False, prompt_text='') -> None:
        return await self._call("dialog", accept, prompt_text)

    async def scroll_by(self, pixels: int) -> None:
        return await self._call("scrollBy", pixels)

    async def suggest(self, text: str) -> list:
        return await self._call("suggest", text)

    async def wait_for(self, selector: str, timeout=None) -> None:
        return await self._call("waitFor", selector, dict(timeout=timeout))

    async def wait_for_url(self, part: str, timeout=None) -> None:
        return await self._call("waitForUrl", part, dict(timeout=timeout))

    async def download(self, trigger, name, timeout=None, approval=None) -> str | None:
        return await self._call("download", trigger._spec, name, dict(timeout=timeout, approval=approval))

    async def wait_for_request(self, part: str, *, method=None, status=None, timeout=None, trigger=None) -> dict:
        return await self._call("waitForRequest", part, dict(method=method, status=status, timeout=timeout, trigger=trigger._spec if trigger else None))

    async def wait_for_response(self, part: str, *, method=None, status=None, timeout=None, trigger=None) -> dict:
        return await self._call("waitForResponse", part, dict(method=method, status=status, timeout=timeout, trigger=trigger._spec if trigger else None))


class AsyncBrowser:
    """Use async with to open and clean up an owned browser. Timeouts are in milliseconds."""
    def __init__(self, browser="edge", *, profile="default", headless=False,
                 executable=None, timeout=10000, origins=None, approvals=None,
                 upload_dir=None, download_dir=None, artifact_dir=None, dry_run=False, log=False):
        self.options = options(browser, profile, headless, executable, timeout, origins,
                               approvals, upload_dir, download_dir, artifact_dir, dry_run, log)
        self._bridge = None

    async def _call(self, method, *args):
        if self._bridge is None:
            raise AutoWebError("Disconnected", "Call start or use a context manager")
        return await asyncio.wrap_future(self._bridge.send(method, args))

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

        return await asyncio.gather(*(task(i, item) for i, item in enumerate(items)))

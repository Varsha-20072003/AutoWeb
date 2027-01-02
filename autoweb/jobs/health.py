"""Local capability checks. Only the operator can request a temporary browser launch."""
import os
import shutil
import sys
from time import monotonic

from ..sync_api import Browser
from . import desktop
from .model import BROWSERS, require


def checks(runner):
    rows=[]
    def check(label,ok,advice):
        rows.append(dict(label=label,ok=bool(ok),advice="" if ok else advice))
    info=runner.info
    check("Python 3.10+",sys.version_info >= (3,10),"Use an approved Python 3.10 or later installation.")
    node=info.get("node","").split(".")
    check("Node.js 22.4+",len(node)>=2 and all(x.isdigit() for x in node[:2]) and
          tuple(map(int,node[:2]))>=(22,4),"Check the Node version and PATH in this session.")
    check("Installed browser",set(info.get("browsers",[])) & set(BROWSERS),"Check that an approved browser is installed.")
    check("Workspace disk space",shutil.disk_usage(runner.store.root).free>=128*1024**2,
          "Free at least 128 MiB on the workspace drive before starting jobs.")
    check("Unlocked session",runner.interactive,"Unlock Windows before testing.")
    check("Desktop emergency stop",runner.hotkey,"On Windows, check for another app using Ctrl+Alt+F10.")
    available=False
    if os.name=="nt" and runner.interactive:
        try:
            available=desktop.legacy()["available"]
        except Exception:
            pass
    check("Windows UI Automation",available,"Named desktop controls need an approved Windows desktop session.")
    return rows


def probe(runner,browser,mode):
    require(browser in BROWSERS and browser in runner.info.get("browsers",[]) and mode in ("silent","visible"),
            "Choose an installed browser and test mode.")
    with runner.lock:
        require(not runner.worker and not runner.recording and not runner.browser_recording
                and not (runner.copilot and runner.copilot.live) and runner.interactive,
                "Finish active work and unlock the computer before a browser check.")
        runner.browser_recording=True
    start=monotonic()
    try:
        try:
            with Browser(browser,headless=mode=="silent",profile=None,launch_timeout=60000) as app:
                require(app.new_page().url()=="about:blank","Blank page unavailable.")
            ok=True
        except Exception:
            ok=False
        return dict(label=browser+" · "+mode,ok=ok,seconds=round(monotonic()-start,2),
                    advice="" if ok else "Check local DevTools access and managed browser prompts with IT. This mode has not passed.")
    finally:
        with runner.lock:
            runner.browser_recording=False
            runner.wake.set()

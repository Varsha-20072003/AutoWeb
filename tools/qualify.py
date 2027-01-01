"""Measure the real coordinator and synthetic child jobs in a disposable workspace."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from autoweb.jobs.model import VERSION, Job, require
from autoweb.jobs.runner import Runner
from autoweb.jobs.server import studio
from autoweb.jobs.store import Store


def memory_mib():
    if os.name=="nt":
        import ctypes as c
        from ctypes import wintypes as w
        class Counters(c.Structure):
            _fields_ = [("size",w.DWORD),("faults",w.DWORD),("peak",c.c_size_t),("rss",c.c_size_t),
                        ("extra",c.c_size_t*6)]
        counters = Counters()
        counters.size = c.sizeof(counters)
        kernel = c.WinDLL("kernel32")
        kernel.GetCurrentProcess.restype = w.HANDLE
        ok = c.WinDLL("psapi").GetProcessMemoryInfo(
            w.HANDLE(kernel.GetCurrentProcess()),c.byref(counters),c.sizeof(counters))
        require(ok,"Windows could not measure memory.")
        return counters.rss/1024**2
    if Path("/proc/self/statm").exists():
        return int(Path("/proc/self/statm").read_text().split()[1])*os.sysconf("SC_PAGE_SIZE")/1024**2
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/(1024**2 if sys.platform=="darwin" else 1024)


def measure(seconds):
    require(type(seconds) is int and 10<=seconds<=7*86400,"Choose between ten seconds and one week.")
    with tempfile.TemporaryDirectory(prefix="autoweb-check-") as folder:
        boot = time.monotonic()
        store = Store(folder)
        runner = Runner(store)
        # Build and poll Studio locally. No browser, chat or work task is opened.
        server = studio(runner,os.urandom(24).hex())
        store.recover()
        thread = threading.Thread(target=runner.loop,kwargs={"recover":False},daemon=True)
        thread.start()
        try:
            server.app.dispatch("state",{})
            startup = time.monotonic()-boot
            store.save(Job("Probe").step("sample").step("validate",expected=3).export_excel("test.xlsx").spec)
            start = time.monotonic()
            cpu = time.process_time()
            due = last = start
            peak = gap = 0
            samples = completed = 0
            rid = None
            while True:
                now = time.monotonic()
                gap = max(gap,now-last)
                last = now
                elapsed = now-start
                require(thread.is_alive() and not runner.alert, "Coordinator stopped or reported a scan error.")
                if rid:
                    record = store.get(rid)
                    if record["status"]=="done":
                        require(Path(record["output"]).is_file(),"Missing synthetic report.")
                        rid = None
                        completed += 1
                    else:
                        require(record["status"] in ("queued","running") and now-submitted<60,
                                "Synthetic run failed or stalled.")
                if elapsed>=seconds and not rid:
                    break
                if not rid and now>=due:
                    rid = store.queue("probe")
                    require(rid,"Synthetic task did not queue.")
                    runner.wake.set()
                    submitted = now
                    due = now+300
                peak = max(peak,memory_mib())
                samples += 1
                server.app.dispatch("state",{})
                time.sleep(max(.1,min(2.5,seconds-elapsed)))
            load = 100*(time.process_time()-cpu)/elapsed
            ok = startup<3 and load<1 and peak<100 and gap<30 and completed>0
            return dict(version=VERSION,platform=sys.platform,seconds=round(elapsed,2),reports=completed,
                        samples=samples,startupSeconds=round(startup,3),coordinatorCpuPercent=round(load,3),
                        peakSampledMiB=round(peak,2),longestGap=round(gap,2),targetsMet=ok,
                        windowsSoakPassed=bool(os.name=="nt" and elapsed>=86400 and ok))
        finally:
            runner.command("exit")
            thread.join(10)
            server.server_close()
            require(not thread.is_alive(),"Coordinator did not stop.")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    duration = cli.add_mutually_exclusive_group()
    duration.add_argument("--hours",type=int)
    duration.add_argument("--seconds",type=int,default=60)
    cli.add_argument("--report",type=Path)
    opt = cli.parse_args()
    if opt.report and os.path.lexists(opt.report):
        cli.error("Choose a new report name.")
    seconds = opt.hours*3600 if opt.hours is not None else opt.seconds
    print(f"Testing {VERSION} for {seconds} seconds in an isolated workspace.",flush=True)
    data = measure(seconds)
    result = json.dumps(data,indent=2)
    print(result)
    if opt.report:
        with opt.report.open("x",encoding="utf-8") as f:
            f.write(result+"\n")
    return 0 if data["targetsMet"] else 1


if __name__=="__main__":
    try:
        sys.exit(main())
    except (OSError,ValueError) as exc:
        sys.exit(str(exc))
    except KeyboardInterrupt:
        sys.exit(130)

"""Reservations are computed inside Store.claim's SQLite write transaction."""
from .model import integer, require

DEFAULTS = dict(workers=4, files=2, websites=2, python=1)
MAXIMUM = dict(workers=8, files=4, websites=4, python=2)
WEB = {"monitor", "download", "web", "deliver"}


def capacity(values=None):
    if values is None:
        return DEFAULTS.copy()
    require(isinstance(values, dict) and set(values) <= DEFAULTS.keys()
            and all(integer(v, 1, MAXIMUM[k]) for k, v in values.items()),
            "Check worker limits. Use 1–8 total, 1–4 file or website jobs and 1–2 Python jobs.")
    return {**DEFAULTS, **values}


def resources(job):
    ops = {s["op"] for s in job["steps"]}
    keys = {"job/" + job["id"]}
    if ops & WEB:
        keys.add("websites")
        for s in job["steps"]:
            if s["op"] in WEB:
                keys.add("profile/" + s.get("browser", "edge") + "/" + s.get("profile", "jobs").casefold())
    if ops & {"sql", "lookup"}:
        keys.add("sql")
    if "desktop" in ops:
        keys.add("desktop")
    if "python" in ops:
        keys.add("python")
    if len(keys) == 1:
        keys.add("files")
    return keys


def available(job, active, limits):
    keys = resources(job)
    if "desktop" in keys and active or any("desktop" in held for held in active):
        return False
    return all(sum(key in held for held in active) < limits.get(key, 1) for key in keys)

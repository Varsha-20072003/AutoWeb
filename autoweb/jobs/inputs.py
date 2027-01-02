"""Freeze secondary tables and folder membership at queue time."""
from pathlib import Path

from .model import DATA, require

TABLES = {"join", "merge", "compare", "match"}


def files(step):
    if step["op"] in TABLES:
        return [Path(step["file"])]
    if step["op"]=="combine":
        matches = sorted(p for p in Path(step["folder"]).glob(step["pattern"])
                         if p.is_file() and not p.name.startswith((".", "~")) and p.suffix.lower() in DATA)
        require(0<len(matches)<=1000, "Choose a folder containing 1 to 1,000 matching tables.")
        return matches
    return []


def snapshot(job):
    from .store import digest
    result = {}
    for step in job["steps"]:
        for path in files(step):
            if str(path) not in result:
                result[str(path)] = digest(path)
    return result


def stage(job, manifest, directory):
    from .store import digest
    if not manifest:
        require(not any(s["op"] in TABLES | {"combine"} for s in job["steps"]),
                "Secondary inputs need a fresh run after upgrading.")
        return {}
    directory.mkdir(mode=0o700,exist_ok=True)
    sources = [[Path(k) for k in manifest] if s["op"]=="collect" else files(s) for s in job["steps"]]
    require({str(p) for group in sources for p in group}==set(manifest),
            "The input list changed. Submit a fresh run.")
    copies = {}
    for index,(name,expected) in enumerate(manifest.items()):
        dest = directory / ("table-"+str(index)+Path(name).suffix.lower())
        with dest.open("xb") as stream:
            require(digest(name,stream)==expected, "A secondary input changed. Submit a fresh run.")
        copies[name] = dest
    return {i:[copies[str(p)] for p in group] for i,group in enumerate(sources,1) if group}

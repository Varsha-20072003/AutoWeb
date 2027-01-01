"""Local wall-clock schedules and task graph checks."""
from calendar import monthrange
from datetime import datetime, timedelta

from .model import require


def parents(trigger):
    if trigger["kind"]=="after":
        return [trigger["job"]]
    if trigger["kind"]=="after_all":
        return trigger["jobs"]
    return []


def check_graph(job,known):
    """Iterative walk permits shared transitive prerequisites without recursion."""
    graph = {**known,job["id"]:job}
    visited, active = set(),set()
    stack = [(job["id"],False)]
    while stack:
        key,leaving = stack.pop()
        if leaving:
            visited.add(key)
            active.remove(key)
        elif key not in visited:
            require(key in graph and key not in active, "Missing prerequisite or circular job dependency.")
            active.add(key)
            stack.append((key,True))
            stack.extend((k,False) for k in parents(graph[key]["trigger"]))


def monthly_slot(trigger, now, offset=0):
    local = datetime.fromtimestamp(now)
    year, month = divmod(local.year*12 + local.month-1 + offset,12)
    last = monthrange(year,month+1)[1]
    day = trigger["day"]
    hour, minute = map(int,trigger["time"].split(":"))
    date = min(day,last) if type(day) is int else (1 if day=="first-weekday" else last)
    slot = datetime(year,month+1,date,hour,minute)
    excluded = set(trigger.get("holidays",[]))
    if day in ("first-weekday","last-weekday"):
        while slot.weekday()>4 or slot.date().isoformat() in excluded:
            slot += timedelta(days=1 if date==1 else -1)
            if slot.month!=month+1:
                return None
    return None if slot.date().isoformat() in excluded else slot.timestamp()


def occurrence(trigger, now, future):
    """Find either the previous inclusive or the next strictly future slot."""
    step = 1 if future else -1
    excluded = set(trigger.get("holidays",[]))
    if trigger["kind"]=="monthly":
        for n in range(len(excluded)+3):
            slot = monthly_slot(trigger,now,step*n)
            if slot is not None and (slot>now)==future:
                return slot
    else:
        hour,minute = map(int,trigger["time"].split(":"))
        slot = datetime.fromtimestamp(now).replace(hour=hour,minute=minute,second=0,microsecond=0,fold=0)
        days = trigger.get("days") or (range(5) if trigger["kind"]=="weekdays" else range(7))
        for _ in range((len(excluded)+2)*7):
            if slot.weekday() in days and slot.date().isoformat() not in excluded and (slot.timestamp()>now)==future:
                return slot.timestamp()
            slot += timedelta(days=step)
    raise ValueError("No usable date in schedule.")


def due_time(trigger, now, anchor):
    if trigger["kind"] == "interval":
        seconds = trigger["minutes"] * 60
        return anchor + int((now-anchor)//seconds)*seconds
    return occurrence(trigger,now,False)


def next_time(trigger, now, anchor):
    if trigger["kind"]=="interval":
        return due_time(trigger,now,anchor)+trigger["minutes"]*60
    if trigger["kind"] in ("daily","weekdays","monthly"):
        return occurrence(trigger,now,True)
    return None

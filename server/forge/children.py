"""Engine processes ForgeHorde starts (tool scripts, the colibri server), so none outlives it.

Each one runs in its own session (start_new_session=True), so it and everything it
starts (sandbox-exec, sd-cli, mflux, coli) share one process group that can be
stopped as a whole. Every group is recorded in data/children.json with its
leader's start time:

- stop(pid) stops a group when its work is done or abandoned;
- stop_all() runs when ForgeHorde shuts down normally (lifespan end, atexit);
- sweep() runs at startup and stops groups a hard kill left behind (a killed
  server runs no shutdown code: a 3 GB coli serve and a 9 GB sd-cli were found
  still running on 2026-11-14 and 2026-11-15). A process is only touched if its
  start time matches the record, so a reused process id is never hit.
"""
import atexit
import json
import os
import signal
import time

import psutil

from .config import DATA

FILE = DATA / "children.json"


def _read():
    try:
        return json.loads(FILE.read_text())
    except (OSError, ValueError):
        return {}


def _write(entries):
    FILE.write_text(json.dumps(entries, indent=1))


def track(pid, what):
    """Record a process group leader started with start_new_session=True."""
    entries = _read()
    try:
        started = psutil.Process(pid).create_time()
    except psutil.Error:
        return
    entries[str(pid)] = {"what": what, "started": started, "recorded": time.time()}
    _write(entries)


def untrack(pid):
    entries = _read()
    if entries.pop(str(pid), None) is not None:
        _write(entries)


def _members(pgid, started):
    """Live processes of a recorded group that are not newer impostors."""
    found = []
    for proc in psutil.process_iter(["pid", "create_time"]):
        try:
            if os.getpgid(proc.info["pid"]) == pgid and proc.info["create_time"] >= started - 1:
                found.append(proc)
        except (ProcessLookupError, PermissionError, psutil.Error):
            continue
    return found


def _end(pgid, entry, grace=3.0):
    members = _members(pgid, entry["started"])
    if not members:
        return False
    for proc in members:
        try:
            proc.terminate()
        except psutil.Error:
            pass
    _, alive = psutil.wait_procs(members, timeout=grace)
    for proc in alive:
        try:
            proc.kill()
        except psutil.Error:
            pass
    return True


def stop(pid, grace=3.0):
    """Stop a recorded group now and forget it."""
    entry = _read().get(str(pid))
    if entry:
        _end(int(pid), entry, grace)
    else:   # not recorded (already swept): still stop the group if it is ours to stop
        try:
            os.killpg(pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass
    untrack(pid)


def stop_all():
    for pid, entry in _read().items():
        _end(int(pid), entry, grace=2.0)
    _write({})


def sweep():
    """At startup: stop what a hard kill of the last server left running. Returns their names."""
    left = []
    for pid, entry in _read().items():
        if _end(int(pid), entry):
            left.append(entry["what"])
    _write({})
    return left


atexit.register(stop_all)

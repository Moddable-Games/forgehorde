"""What happened, in one place: jobs starting, finishing and failing, chat and
MCP errors, server errors. One JSON line per event in data/events.jsonl, shown
on the Logs page. (Who called what is the audit log, audit.py.)

Levels: info, warn, error. An event can point at a job (`job`) so the Logs page
links to its full log.
"""
import json
import threading
import time

from .config import DATA

LOG = DATA / "events.jsonl"
_lock = threading.Lock()


def record(level, source, message, detail=None, job=None):
    entry = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "level": level, "source": source, "message": message}
    if detail:
        entry["detail"] = str(detail)[-6000:]
    if job:
        entry["job"] = job
    with _lock, LOG.open("a") as f:
        f.write(json.dumps(entry) + "\n")


def tail(limit=300, level=None):
    if not LOG.exists():
        return []
    out = []
    for line in reversed(LOG.read_text().splitlines()):
        e = json.loads(line)
        if level and e["level"] != level:
            continue
        out.append(e)
        if len(out) >= limit:
            break
    return out

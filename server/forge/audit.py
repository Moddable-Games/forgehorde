"""Every call to ForgeHorde, from the UI, the REST API or MCP, is logged here.

One JSON line per call in data/audit.jsonl: when, who (key name), through
what (rest, mcp, ui), what (path or tool), the outcome and how long it took.
Request bodies are not logged (prompts can be private); their size is.
"""
import json
import threading
import time

from .config import DATA

LOG = DATA / "audit.jsonl"
_lock = threading.Lock()


def record(who, via, action, status, ms, size=0, detail=None):
    entry = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "who": who,
        "via": via,
        "action": action,
        "status": status,
        "ms": round(ms),
        "bytes": size,
    }
    if detail:
        entry["detail"] = detail
    with _lock, LOG.open("a") as f:
        f.write(json.dumps(entry) + "\n")


def tail(limit=200):
    if not LOG.exists():
        return []
    lines = LOG.read_text().splitlines()[-limit:]
    return [json.loads(line) for line in reversed(lines)]

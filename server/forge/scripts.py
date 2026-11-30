"""Scripts (Define section): the stories in words, as Markdown documents. A comic issue's
script, a scene, the world's history: the narrative the People and Places serve, and
where it is changed. One JSON file per script in data/scripts/<id>.json:

    {"id", "name", "kind", "text" (Markdown), "source" (where it was imported from, if
     anywhere), "updated", "by", "rev"}

Saving takes the rev the change started from; an older one than stored is refused
(Conflict), so two editors (a person and an agent) never overwrite each other unseen.
"""
import json
import re
import time
import uuid

from .config import DATA

STORE = DATA / "scripts"
ID = re.compile(r"^[a-z0-9-]{4,60}$")
KINDS = ("comic issue", "scene", "episode", "lore", "notes")
MAX_TEXT = 400_000


class Conflict(Exception):
    def __init__(self, stored):
        super().__init__("changed since you opened it")
        self.stored = stored


def _path(sid):
    if not ID.match(sid or ""):
        raise ValueError("bad script id")
    return STORE / f"{sid}.json"


def _slug(name):
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:50]
    return s if len(s) >= 4 else uuid.uuid4().hex[:12]


def listing():
    """Every script, newest change first, without its text (a word count instead)."""
    out = []
    STORE.mkdir(parents=True, exist_ok=True)
    for p in STORE.glob("*.json"):
        d = json.loads(p.read_text())
        out.append({k: d.get(k) for k in ("id", "name", "kind", "source", "updated", "by", "rev")}
                   | {"words": len(d.get("text", "").split())})
    return sorted(out, key=lambda d: -(d["updated"] or 0))


def get(sid):
    p = _path(sid)
    return json.loads(p.read_text()) if p.exists() else None


def save(doc, who, base_rev=None):
    """Create (no id: one is made from the name) or replace a script."""
    name = str(doc.get("name") or "").strip()[:120]
    if not name:
        raise ValueError("a script needs a name")
    kind = doc.get("kind") or "notes"
    if kind not in KINDS:
        raise ValueError(f"kind is one of {', '.join(KINDS)}")
    text = str(doc.get("text") or "")
    if len(text) > MAX_TEXT:
        raise ValueError(f"{MAX_TEXT} characters at most")
    sid = doc.get("id") or _slug(name)
    stored = get(sid)
    if stored and not doc.get("id"):
        sid = f"{sid[:47]}-{uuid.uuid4().hex[:6]}"
        stored = None
    if stored and base_rev is not None and int(base_rev) != stored.get("rev", 0):
        raise Conflict(stored)
    out = {"id": sid, "name": name, "kind": kind, "text": text,
           "source": str(doc.get("source") or (stored or {}).get("source") or "")[:300],
           "updated": round(time.time(), 3), "by": who, "rev": (stored or {}).get("rev", 0) + 1}
    STORE.mkdir(parents=True, exist_ok=True)
    tmp = _path(sid).with_suffix(".tmp")
    tmp.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    tmp.replace(_path(sid))
    return out


def delete(sid):
    p = _path(sid)
    if p.exists():
        p.unlink()
        return True
    return False

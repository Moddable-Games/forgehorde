"""Curate: the Gallery as an inbox. Everything a tool makes arrives waiting for the owner,
who gives it a title, a description and tags, keeps it, files it with a person or a place
(Define) or archives it. Only an archived file can be deleted, and deleting is for good.

One record per output file in data/curation.json, keyed "<job id>/<file>":
    {"title", "description", "tags": [...], "status", "placed": [{"book", "id", "kind"}], "updated", "by"}
Status is one of STATUSES; a file without a record is in the inbox. Filing with a person
or place keeps the file and notes where it went. delete() removes archived files (and
their thumbnails) for good: the one step that cannot be undone, refused for any file not
archived first. Job records are never changed, so a file's provenance stays whole.
"""
import json
import threading
import time

from .config import DATA
from .jobs import output_path

PATH = DATA / "curation.json"
STATUSES = ("inbox", "kept", "archived")
_LOCK = threading.Lock()


def _load():
    return json.loads(PATH.read_text()) if PATH.exists() else {}


def _save(d):
    tmp = PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=1, ensure_ascii=False))
    tmp.replace(PATH)


def key(job, file):
    return f"{job}/{file}"


def records():
    return _load()


def record(job, file, d=None):
    r = (d if d is not None else _load()).get(key(job, file)) or {}
    return {"title": r.get("title", ""), "description": r.get("description", ""), "tags": r.get("tags", []),
            "status": {"trash": "archived"}.get(r.get("status"), r.get("status", "inbox")), "placed": r.get("placed", []),
            "chosen": "status" in r}   # moved by someone in Curate: that choice wins over People and Places


def _tag(t):
    t = " ".join(str(t).strip().lower().split())[:40]
    if not t:
        raise ValueError("a tag needs some letters")
    return t


def update(items, who, title=None, description=None, tags=None, add_tags=(), remove_tags=(), status=None, placed=None):
    """Change one or more files ({job, file} each). Title and description are for one file
    at a time; tags can be set, added or removed on many; status moves them all."""
    if not items:
        raise ValueError("pick at least one file")
    if status is not None and status not in STATUSES:
        raise ValueError(f"status is one of {', '.join(STATUSES)}")
    if (title is not None or description is not None) and len(items) > 1:
        raise ValueError("a title and description belong to one file at a time")
    add = [_tag(t) for t in add_tags]
    drop = {_tag(t) for t in remove_tags}
    with _LOCK:
        d = _load()
        out = []
        for i in items:
            job, file = i.get("job", ""), i.get("file", "")
            if not output_path(job, file):
                raise ValueError(f"no such file: {job}/{file}")
            r = d.setdefault(key(job, file), {})
            if title is not None:
                r["title"] = str(title).strip()[:200]
            if description is not None:
                r["description"] = str(description).strip()[:4000]
            have = [_tag(t) for t in tags] if tags is not None else list(r.get("tags", []))
            have = [t for t in dict.fromkeys(have + add) if t not in drop]
            r["tags"] = have
            if placed:
                r["placed"] = r.get("placed", []) + [placed]
                r.setdefault("status", "kept")
                if r["status"] == "inbox":
                    r["status"] = "kept"
            if status is not None:
                r["status"] = status   # details alone leave the status unchosen (inbox, or kept if approved)
            r.update(updated=time.time(), by=who)
            out.append({"job": job, "file": file, **record(job, file, d)})
        _save(d)
    return out


def tags():
    """Every tag with how many files carry it, most used first."""
    count = {}
    for r in _load().values():
        if r.get("status") == "deleted":
            continue
        for t in r.get("tags", []):
            count[t] = count.get(t, 0) + 1
    return [{"tag": t, "count": n} for t, n in sorted(count.items(), key=lambda x: (-x[1], x[0]))]


def delete(items, who, parts=()):
    """Delete archived files and their thumbnails for good. Every file must be archived
    first (nothing is deleted if one is not); `parts` (their run's other files, from
    gallery.delete_plan) go with them. Returns the keys that went."""
    from .gallery import THUMBS
    if not items:
        raise ValueError("pick at least one file")
    gone = []
    with _LOCK:
        d = _load()
        keys = [key(i.get("job", ""), i.get("file", "")) for i in items]
        waiting = [k for k in keys if (d.get(k) or {}).get("status") not in ("archived", "trash")]
        if waiting:
            raise ValueError(f"only archived files can be deleted ({len(waiting)} not archived)")
        for k in keys:
            r = d[k]
            job, file = k.split("/", 1)
            path = output_path(job, file)
            if path:
                path.unlink()
            thumb = THUMBS / job / f"{file}.jpg"
            if thumb.exists():
                thumb.unlink()
            r.update(status="deleted", updated=time.time(), by=who)
            gone.append(k)
        for k in parts:
            job, file = k.split("/", 1)
            path = output_path(job, file)
            if path:
                path.unlink()
            thumb = THUMBS / job / f"{file}.jpg"
            if thumb.exists():
                thumb.unlink()
            d[k] = {**d.get(k, {}), "status": "deleted", "updated": time.time(), "by": who, "part": True}
            gone.append(k)
        _save(d)
    return gone

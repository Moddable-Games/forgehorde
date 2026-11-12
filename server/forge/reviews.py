"""Things waiting on Mark: reviews and decisions an agent cannot make.

Each review is one record in data/reviews.json: what to look at (links into
ForgeHorde: jobs, pages, trials), the question, and once decided, the answer
(approved, or changes wanted, with a note) and when. Agents add reviews and
read decisions with run-tools and read-outputs keys; deciding needs the admin
scope, which only the owner's browser session holds, so no agent can approve
its own work. The Overview shows open reviews first.
"""
import json
import time
import uuid

from .config import DATA

PATH = DATA / "reviews.json"
DECISIONS = ("approved", "changes")


def _load():
    return json.loads(PATH.read_text()) if PATH.exists() else []


def _save(items):
    PATH.write_text(json.dumps(items, indent=1, ensure_ascii=False))


def listing(open_only=False):
    items = sorted(_load(), key=lambda r: (r["status"] != "waiting", -r["created"]))
    return [r for r in items if r["status"] == "waiting"] if open_only else items


def add(title, question, links, who, kind="review"):
    if not title.strip() or not question.strip():
        raise ValueError("a review needs a title and a question")
    for link in links:
        if not isinstance(link, dict) or not link.get("label") or not link.get("href"):
            raise ValueError("each link is {label, href}")
        if not (link["href"].startswith("#") or link["href"].startswith("/")):
            raise ValueError("links point inside ForgeHorde (#page or /path)")
    item = {"id": uuid.uuid4().hex[:8], "kind": kind, "title": title.strip(), "question": question.strip(),
            "links": links, "who": who, "created": time.time(), "status": "waiting",
            "note": "", "decided": None, "decided_by": None}
    items = _load()
    items.append(item)
    _save(items)
    return item


def decide(review_id, status, note, who):
    if status not in DECISIONS:
        raise ValueError(f"status is one of {', '.join(DECISIONS)}")
    items = _load()
    for r in items:
        if r["id"] == review_id:
            r.update(status=status, note=note.strip()[:4000], decided=time.time(), decided_by=who)
            _save(items)
            return r
    raise ValueError("no such review")

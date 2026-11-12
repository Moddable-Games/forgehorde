"""Read access to the text corpora built by bin/corpus-build.py.

A corpus is data/corpus/<name>/docs.jsonl (one document per line) plus
manifest.json; its source list is catalog/corpus/<name>.json. Search is a
plain word search (every word must appear), ranked by how often the words
occur, with a snippet round the first hit: enough to look things up and to
check what a model would be given. Retrieval for models comes later.
"""
import json
import re
from functools import lru_cache

from .config import CATALOG, DATA

CORPORA = DATA / "corpus"


def names():
    return sorted(p.stem for p in (CATALOG / "corpus").glob("*.json"))


def summary(name):
    """Source list, and the manifest of the last build (None if never built)."""
    source = json.loads((CATALOG / "corpus" / f"{name}.json").read_text())
    path = CORPORA / name / "manifest.json"
    built = json.loads(path.read_text()) if path.exists() else None
    if built:
        built["built_at"] = path.stat().st_mtime
    return {"name": name, "about": source.get("about", ""), "sources": source["sources"], "manifest": built}


@lru_cache(maxsize=4)
def _docs(name, stamp):
    """Documents of a corpus, cached until the file changes (stamp = mtime)."""
    with (CORPORA / name / "docs.jsonl").open() as f:
        return [json.loads(line) for line in f]


def docs(name):
    path = CORPORA / name / "docs.jsonl"
    if name not in names() or not path.exists():
        raise ValueError(f"no built corpus named {name}")
    return _docs(name, path.stat().st_mtime)


def _snippet(text, word, width=220):
    i = text.lower().find(word)
    start = max(0, i - width // 3)
    piece = " ".join(text[start:start + width].split())
    return ("..." if start else "") + piece + "..."


def search(name, q="", repo=None, kind=None, flagged=False, limit=40):
    words = [w for w in re.findall(r"\w+", q.lower()) if len(w) > 1]
    hits = []
    for d in docs(name):
        if (repo and d["repo"] != repo) or (kind and d["kind"] != kind) or (flagged and not d.get("flags")):
            continue
        low = d["text"].lower()
        if words and not all(w in low for w in words):
            continue
        score = sum(low.count(w) for w in words) + (5 * sum(w in d["path"].lower() for w in words))
        hits.append((score, d))
    hits.sort(key=lambda h: (-h[0], h[1]["id"]))
    return {"total": len(hits), "results": [
        {k: d.get(k) for k in ("id", "repo", "path", "kind", "licence", "visibility", "chars", "flags")}
        | {"snippet": _snippet(d["text"], words[0]) if words else " ".join(d["text"][:200].split()) + "..."}
        for _, d in hits[:limit]]}


def document(name, doc_id):
    for d in docs(name):
        if d["id"] == doc_id:
            return d
    raise ValueError("no such document")

"""One search across ForgeHorde: research cards and their trial records, roadmap
steps, tools, bench tasks and runs, eval sets and questions, jobs, reviews,
saved conversations and the docs. Every hit links to the page that shows it.

Plain word matching, no index: everything here is small (a few hundred
records). A hit needs every word of the query somewhere in its text; titles
count more than bodies, and newer things win ties.
"""
import json
import re

from . import bench, conversations, evals, jobs, reviews, tools
from .config import CATALOG, ROOT

LIMIT = 60


def _words(q):
    return [w for w in re.findall(r"[a-z0-9.+#-]+", q.lower()) if len(w) > 1]


def _snippet(text, words, width=180, start_at_top=False):
    """The stretch of text around the first word found (or its opening, when the
    title already matched), on one line, without markdown marks."""
    flat = " ".join(re.sub(r"[#*`]+", "", text).split())
    if start_at_top:
        return flat[:width] + ("..." if len(flat) > width else "")
    low = flat.lower()
    at = min((i for i in (low.find(w) for w in words) if i >= 0), default=0)
    start = max(0, at - 60)
    out = flat[start:start + width]
    return ("..." if start else "") + out + ("..." if start + width < len(flat) else "")


def _records():
    """(kind, title, body, href, when) for everything searchable."""
    for p in sorted((CATALOG / "research").glob("*.json")):
        card = json.loads(p.read_text())
        body = " ".join(str(card.get(k, "")) for k in ("what", "fit_why", "next", "effort_why", "needs", "area", "checked", "licence", "status"))
        yield "Research", card["name"], body, f"#research/{card['id']}", 0
        for trial in card.get("trials", []):
            path = ROOT / "docs" / "trials" / trial
            if path.suffix == ".md" and path.exists():
                text = path.read_text()
                title = next((l.lstrip("# ").strip() for l in text.splitlines() if l.startswith("#")), trial)
                yield "Trial record", f"{card['name']}: {title}", text, f"#research/{card['id']}", 0
    roadmap = json.loads((CATALOG / "roadmap.json").read_text())
    for section in roadmap["sections"]:
        for step in section["steps"]:
            yield "Roadmap", step["text"], f"{section['title']} {step.get('status', '')} {step.get('result', '')}", "#roadmap", 0
    for t in tools.listing():
        yield "Tool", t["name"], " ".join(str(t.get(k, "")) for k in ("summary", "category", "model", "licence")), f"#tools/{t['id']}", 0
    for t in bench.public():
        yield "Bench task", t["title"], f"{t['id']} {t.get('language', '')} {t.get('notes', '')} {t.get('prompt', '')}", "#bench", 0
    for s in bench.suites():
        board = ", ".join(f"{b['model']} {b['passed']} of {b['total']}" for b in s["board"])
        yield "Bench run", f"Coding bench, every task ({s['when']})", board, "#bench", 0
    for spec in evals.sets():
        yield "Eval set", spec["title"], spec["about"], f"#evals/{spec['name']}", 0
        for item in evals.load(spec["name"])["items"]:
            yield "Eval question", item["question"].split("\n")[0], f"{item.get('answer', '')} {' '.join(item.get('files', []))}", f"#evals/{spec['name']}", 0
    for j in jobs.listing(500):
        p = j.get("params", {})
        what = p.get("tool") or p.get("set") or p.get("task") or p.get("name") or p.get("repo") or ""
        yield "Job", f"{j['kind']}: {what}", f"{j['id']} {j['status']} {json.dumps(p)} {' '.join(j.get('log') or [])[-2000:]}", f"#jobs/{j['id']}", j.get("queued") or 0
    for r in reviews.listing():
        yield "Waiting on you" if r["status"] == "waiting" else "Review", r["title"], f"{r['question']} {r.get('note', '')}", "#overview", r["created"]
    for c in conversations.listing():
        yield "Conversation", c["title"] or "(untitled)", c["model"], f"#chat/{c['id']}", c.get("updated") or 0
    for path in sorted((ROOT / "docs").glob("*.md")):
        text = path.read_text()
        for part in re.split(r"\n(?=## )", text):
            head = part.splitlines()[0].lstrip("# ").strip() if part.strip() else path.stem
            yield "Docs", f"{path.stem}: {head}", part, f"#docs/{path.stem}", 0


def search(q):
    words = _words(q)
    if not words:
        return {"q": q, "hits": [], "total": 0}
    hits = []
    for kind, title, body, href, when in _records():
        low_title, low_body = title.lower(), body.lower()
        if not all(w in low_title or w in low_body for w in words):
            continue
        score = sum(3 if w in low_title else 1 for w in words)
        in_title = any(w in low_title for w in words)
        hits.append({"kind": kind, "title": title, "snippet": _snippet(body, words, start_at_top=in_title) if body.strip() else "",
                     "href": href, "score": score, "when": when})
    hits.sort(key=lambda h: (-h["score"], -h["when"]))
    return {"q": q, "hits": hits[:LIMIT], "total": len(hits)}

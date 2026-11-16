"""The Overview page's data: every project ForgeHorde serves, in one answer.

Per project (catalog/projects.json): its tools, the research cards and trial
results behind it, its roadmap steps (done and still open), its corpus and
evaluation scores, and for a GitHub repository with `issues: true` the open
issue count. Also the ladder towards a Moddable model, the latest bench
scoreboard, and what is running.
"""
import json
import subprocess
import time

from . import bench, corpus, evals, jobs, tools
from .config import CATALOG, ROOT

_issue_cache = {}   # repo -> (fetched at, result)


def _issues(repo):
    """Open issue count for a GitHub repository (gh, cached 10 minutes)."""
    hit = _issue_cache.get(repo)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    try:
        run = subprocess.run(["gh", "issue", "list", "-R", repo, "--state", "open", "--limit", "1000",
                              "--json", "number,title,labels"], capture_output=True, text=True, timeout=15)
        issues = json.loads(run.stdout) if run.returncode == 0 else None
        result = {"open": len(issues), "url": f"https://github.com/{repo}/issues",
                  "newest": [{"number": i["number"], "title": i["title"]} for i in issues[:5]]} if issues is not None \
            else {"error": (run.stderr or "gh failed").strip()[:200]}
    except (OSError, subprocess.TimeoutExpired, ValueError) as e:
        result = {"error": str(e)[:200]}
    _issue_cache[repo] = (time.time(), result)
    return result


def _cards():
    return {p.stem: json.loads(p.read_text()) for p in (CATALOG / "research").glob("*.json")}


def _trial_images():
    folder = ROOT / "docs" / "trials"
    return sorted(p.name for p in folder.glob("*.png")) if folder.exists() else []


def ladder():
    """Steps towards a model on Moddable's own data, each done or not, with evidence."""
    built = corpus.summary("moddable")["manifest"] if "moddable" in corpus.names() else None
    spec_ok = None
    try:
        spec_ok = not evals.check(evals.load("moddable"))
    except ValueError:
        pass
    scores = evals.latest_by_model("moddable")
    closed = [s for s in scores if not s.get("retrieval")]
    retrieval = [s for s in scores if s.get("retrieval")]
    best = lambda runs: max(runs, key=lambda r: r["right"]) if runs else None
    show = lambda r: f"best {r['right']} of {r['of']} ({r['model']})" if r else ""
    return [
        {"step": "Corpus gathered", "done": bool(built),
         "evidence": f"{built['documents']:,} documents, {built['chars'] / 1e6:.1f}\u00a0M characters" if built else "not built"},
        {"step": "Evaluation set checked", "done": bool(spec_ok),
         "evidence": f"{len(evals.load('moddable')['items'])} questions, every answer quoted from the corpus" if spec_ok else "set missing or failing its check"},
        {"step": "Closed-book baseline", "done": bool(closed), "evidence": show(best(closed)) or "no runs yet"},
        {"step": "Retrieval baseline", "done": bool(retrieval), "evidence": show(best(retrieval)) or "not built yet"},
        {"step": "Fine-tune (only if retrieval falls short)", "done": False, "evidence": "not started"},
        {"step": "Served from ForgeHorde", "done": False, "evidence": "not started"},
    ]


def build():
    spec = json.loads((CATALOG / "projects.json").read_text())
    road = json.loads((CATALOG / "roadmap.json").read_text())["sections"]
    cards, known_tools = _cards(), {t["id"]: t for t in tools.listing()}
    eval_sets = {s["name"]: s for s in evals.sets()}
    projects = []
    for p in spec["projects"]:
        steps = [st | {"section": road[i]["title"]} for i in p.get("sections", []) for st in road[i]["steps"]]
        projects.append({
            "id": p["id"], "name": p["name"], "why": p["why"], "repo": p.get("repo"),
            "tools": [{"id": t, "name": known_tools[t]["name"] if t in known_tools else t,
                       "ready": t in known_tools} for t in p.get("tools", [])],
            "planned": p.get("planned", []),
            "research": [{"id": c, "name": cards[c]["name"], "status": cards[c]["status"],
                          "fit": cards[c].get("fit"), "verdict": cards[c].get("fit_why", "")}
                         for c in p.get("research", []) if c in cards],
            "steps": {"done": [s for s in steps if s["status"] == "done"],
                      "open": [s for s in steps if s["status"] in ("now", "next", "todo")]},
            "eval": eval_sets.get(p.get("eval")),
            "ladder": ladder() if p.get("ladder") else None,
            "builds_on": p.get("builds_on"),
            "later": sum(1 for st in steps if st["status"] in ("later", "idea", "parked")),
            "issues": _issues(p["repo"]) if p.get("issues") and p.get("repo") else None,
        })
    suites = bench.suites()
    running = [j for j in jobs.listing(100) if j["status"] in ("queued", "running")]
    return {"intro": spec.get("intro", ""), "projects": projects,
            "bench": suites[0] if suites else None, "trial_images": _trial_images(),
            "running": [{"id": j["id"], "kind": j["kind"], "status": j["status"],
                         "last": (j["log"] or [""])[-1]} for j in running]}

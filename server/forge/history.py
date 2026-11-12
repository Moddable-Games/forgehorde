"""Score history: every eval and bench score by date, and corpus size per build.

Read from what is already kept (eval runs in data/eval, bench runs in
data/bench-runs) plus data/corpus/<name>/history.jsonl, a line per build
appended by bin/corpus-build.py. Eval scores are re-scored with today's rules
(evals.runs), so a scoring fix redraws the whole history consistently.
"""
import json
import time
from collections import defaultdict

from . import bench, corpus, evals


def _eval_series():
    groups = defaultdict(lambda: defaultdict(list))
    for r in evals.runs():
        mode = "with retrieval" if r.get("retrieval") else "closed book"
        groups[f"Eval {r['set']}, {mode}"][r["model"]].append({"at": r["at"], "value": r["right"], "of": r["of"]})
    return groups


def _bench_series():
    """One point per model per suite: tasks whose tests passed."""
    by_suite = defaultdict(lambda: defaultdict(lambda: {"passed": 0, "total": 0, "at": 0}))
    for path in sorted(bench.RUNS.glob("*.json")) if bench.RUNS.exists() else []:
        run = json.loads(path.read_text())
        suite = run.get("suite")
        if not suite:
            continue   # single-task runs from before suites: not comparable
        at = time.mktime(time.strptime(run["when"], "%Y-%m-%d %H:%M"))
        for res in run["results"]:
            s = by_suite[suite][res["model"]]
            s["total"] += 1
            s["passed"] += bool((res.get("tests") or {}).get("passed"))
            s["at"] = max(s["at"], at)
    groups = defaultdict(lambda: defaultdict(list))
    for suite, models in by_suite.items():
        for model, s in models.items():
            groups["Coding bench"][model].append({"at": s["at"], "value": s["passed"], "of": s["total"]})
    return groups


def _corpus_series():
    out = []
    for name in corpus.names():
        path = corpus.CORPORA / name / "history.jsonl"
        points = [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []
        if not points:   # built before history was kept: the current build is the first point
            built = corpus.summary(name)["manifest"]
            if built:
                points = [{"at": built["built_at"], "documents": built["documents"], "chars": built["chars"]}]
        out.append({"name": name, "points": sorted(points, key=lambda p: p["at"])})
    return out


def build():
    groups = []
    for source in (_eval_series(), _bench_series()):
        for title, models in source.items():
            groups.append({"title": title, "series": [
                {"model": m, "points": sorted(pts, key=lambda p: p["at"])} for m, pts in sorted(models.items())]})
    groups.sort(key=lambda g: (not g["title"].startswith("Eval"), g["title"]))
    models = sorted({s["model"] for g in groups for s in g["series"]})
    return {"groups": groups, "models": models, "corpus": _corpus_series()}

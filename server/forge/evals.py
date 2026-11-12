"""Evaluation sets: questions with answers backed by quotes from a corpus.

A set is catalog/eval/<name>.json ({name, about, items: [{id, question,
answer, accept, source, quote}]}); `name` is the corpus it is checked
against. check() proves every quote is word for word in its source document
and every answer is in its quote, so no answer rests on memory. A run (job
kind "eval") asks each model every question closed book and scores the
replies; runs are kept in data/eval/<set>-<model>-<time>.json.

Scoring is strict: a reply counts as right only when it contains the answer
or an accepted wording. Read the misses before drawing conclusions.
"""
import json
import time

from . import backends, corpus, jobs
from .config import CATALOG, DATA

SETS = CATALOG / "eval"
RUNS = DATA / "eval"
SYSTEM = ("Answer the question about a Moddable Games rulebook or Moddable's own software "
          "in one short sentence. If you do not know, say you do not know.")
SAME = str.maketrans({"×": "x", "−": "-", "–": "-", "—": "-", "’": "'", "‘": "'", "“": '"', "”": '"'})


def plain(text: str) -> str:
    """Lower case, one kind of dash, quote and times sign, no markdown stars."""
    return " ".join(text.translate(SAME).replace("*", "").replace("`", "").lower().split())


def is_right(reply: str, item) -> bool:
    return any(plain(a) in plain(reply) for a in [item["answer"], *item.get("accept", [])])


def load(name):
    path = SETS / f"{name}.json"
    if not path.exists():
        raise ValueError(f"no evaluation set named {name}")
    return json.loads(path.read_text())


def check(spec):
    """{item id: problem} for every item that fails; empty when all pass."""
    try:
        docs = {d["id"]: d["text"] for d in corpus.docs(spec["name"])}
    except ValueError as e:
        return {"*": str(e)}
    problems = {}
    for item in spec["items"]:
        if item["source"] not in docs:
            problems[item["id"]] = "source not in the corpus"
        elif item["quote"] not in docs[item["source"]]:
            problems[item["id"]] = "quote not found word for word in the source"
        elif not is_right(item["quote"], item):
            problems[item["id"]] = "neither the answer nor an accepted wording is in the quote"
    return problems


def runs(set_name=None):
    out = []
    for p in sorted(RUNS.glob("*.json")):
        r = json.loads(p.read_text())
        if set_name in (None, r["set"]):
            out.append(r | {"file": p.name})
    return out


def latest_by_model(set_name):
    """The newest run of each model on a set."""
    best = {}
    for r in runs(set_name):
        if r["model"] not in best or r["at"] > best[r["model"]]["at"]:
            best[r["model"]] = r
    return sorted(best.values(), key=lambda r: (-r["right"], r["model"]))


def sets():
    out = []
    for p in sorted(SETS.glob("*.json")):
        spec = json.loads(p.read_text())
        out.append({"name": p.stem, "corpus": spec["name"], "about": spec.get("about", ""),
                    "items": len(spec["items"]), "problems": check(spec),
                    "scores": [{k: r[k] for k in ("model", "right", "of", "at", "retrieval")}
                               for r in latest_by_model(p.stem)]})
    return out


def detail(name):
    spec = load(name)
    latest = latest_by_model(name)
    replies = {r["model"]: {x["id"]: x for x in r["results"]} for r in latest}
    return {"name": name, "about": spec.get("about", ""), "problems": check(spec),
            "models": [r["model"] for r in latest],
            "items": [item | {"replies": {m: replies[m].get(item["id"]) for m in replies}} for item in spec["items"]]}


def submit(name, models, who):
    spec = load(name)
    if problems := check(spec):
        raise ValueError(f"the set fails its check ({len(problems)} items); fix it before running")
    if not models:
        raise ValueError("choose at least one model")
    for m in models:
        backends.split(m)
    return jobs.submit("eval", {"set": name, "models": models}, who)


async def _ask(model, question):
    started, answer = time.time(), {"content": "", "thinking": "", "stats": {}}
    async for piece in backends.chat(model, [{"role": "system", "content": SYSTEM},
                                             {"role": "user", "content": question}],
                                     {"temperature": 0, "num_predict": 400}, think=False):
        backends.absorb(answer, piece)
    return answer["content"].strip(), round(time.time() - started, 1)


async def _run(job, outdir):
    p = job["params"]
    spec = load(p["set"])
    RUNS.mkdir(parents=True, exist_ok=True)
    board = []
    for model in p["models"]:
        results = []
        for n, item in enumerate(spec["items"], 1):
            try:
                reply, seconds = await _ask(model, item["question"])
                results.append({"id": item["id"], "right": is_right(reply, item), "reply": reply,
                                "expected": item["answer"], "seconds": seconds})
            except Exception as e:
                results.append({"id": item["id"], "right": False, "reply": "", "error": str(e),
                                "expected": item["answer"], "seconds": 0})
            if n % 10 == 0 or n == len(spec["items"]):
                jobs.log(job, f"{model}: {n} of {len(spec['items'])} asked, "
                              f"{sum(r['right'] for r in results)} right so far")
        run = {"model": model, "set": p["set"], "retrieval": False, "at": time.time(), "job": job["id"],
               "right": sum(r["right"] for r in results), "of": len(results), "results": results}
        name = f"{p['set']}-{model.replace(':', '_').replace('/', '_')}-{time.strftime('%Y%m%d-%H%M%S')}.json"
        (RUNS / name).write_text(json.dumps(run, indent=1, ensure_ascii=False))
        board.append({"model": model, "right": run["right"], "of": run["of"]})
        jobs.log(job, f"{model}: {run['right']} of {run['of']} right (closed book)")
        await backends.release(model)
    return {"set": p["set"], "scores": board}


jobs.register("eval", _run)

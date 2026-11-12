"""Evaluation sets: questions with answers backed by quotes from a corpus.

A set is catalog/eval/<name>.json ({name, about, items: [{id, question,
answer, accept, source, quote}]}); `name` is the corpus it is checked
against. check() proves every quote is word for word in its source document
and every answer is in its quote, so no answer rests on memory. A run (job
kind "eval") asks each model every question and scores the replies; runs are
kept in data/eval/<set>-<model>[-retrieval]-<time>.json.

Two modes, run on the same questions so they compare directly:
- closed book: the model answers from what it learned in training alone;
- with retrieval: it is first given the corpus passages a word search
  (retrieve.py) ranks top for the question. Each reply records whether the
  answer was in those passages, so a miss reads as "search failed" or
  "the model had it and still missed".
A fine-tuned model is a third column later: the same set, its own model id.

Scoring is strict: a reply counts as right only when it contains the answer
or an accepted wording as whole words ("no" is not found inside "know"), and
it is wrong whatever it contains when it says it does not know (an
abstention) or is not an answer at all (a model that thinks regardless of the
switch can run out of room mid-reasoning: its reasoning is not its answer).
Every saved run is re-scored with these rules when it is read, so a scoring
fix reaches old runs too. A closed-book run has no sources: a right answer may
be knowledge (public games are in every model's training) or a lucky guess
(yes/no questions are a coin toss), so the board shows yes/no questions apart.
Read the misses before drawing conclusions.
"""
import json
import re
import time

from . import backends, corpus, jobs, retrieve
from .config import CATALOG, DATA

SETS = CATALOG / "eval"
RUNS = DATA / "eval"
SYSTEM = ("Answer the question about a Moddable Games rulebook or Moddable's own software "
          "in one short sentence. If you do not know, say you do not know.")
OPEN_BOOK = ("Answer the question about a Moddable Games rulebook or Moddable's own software "
             "in one short sentence, using the passages below. If they do not say, say you do not know.")
PASSAGES = 4
LIMIT = 1500       # answer tokens: room for a model that thinks whatever the switch says
RAMBLE = 800       # characters: a one-sentence answer is far shorter; longer is reasoning
ABSTAIN = re.compile(r"\b(do not|don't|don’t|cannot|can't) (know|say|determine|find)\b|\bnot sure\b|\bno information\b")
SAME = str.maketrans({"×": "x", "−": "-", "–": "-", "—": "-", "’": "'", "‘": "'", "“": '"', "”": '"'})


def plain(text: str) -> str:
    """Lower case, one kind of dash, quote and times sign, no markdown stars."""
    return " ".join(text.translate(SAME).replace("*", "").replace("`", "").lower().split())


def contains(text: str, phrase: str) -> bool:
    """phrase in text as whole words (edges that are letters or digits must not run on)."""
    p = plain(phrase)
    return re.search(r"(?<![a-z0-9])" + re.escape(p) + r"(?![a-z0-9])", plain(text)) is not None


def verdict(reply: str, item, tokens=None) -> str:
    """right, wrong, abstained or no answer."""
    if not reply.strip():
        return "no answer"
    if (tokens is not None and tokens >= LIMIT) or len(reply) > RAMBLE:
        return "no answer"
    if ABSTAIN.search(plain(reply)):
        return "abstained"
    return "right" if is_right(reply, item) else "wrong"


def is_right(text: str, item) -> bool:
    return any(contains(text, a) for a in [item["answer"], *item.get("accept", [])])


def yes_no(item) -> bool:
    return plain(item["answer"]).split(",")[0] in ("yes", "no")


def rescore(run, items):
    """Apply today's rules to a saved run (replies are kept, so this is exact)."""
    for x in run["results"]:
        item = items.get(x["id"])
        if item:
            x["verdict"] = "no answer" if x.get("error") else verdict(x["reply"], item, x.get("tokens"))
            x["right"] = x["verdict"] == "right"
            x["yes_no"] = yes_no(item)
    run["right"] = sum(x["right"] for x in run["results"])
    return run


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
    out, items = [], {}
    for p in sorted(RUNS.glob("*.json")):
        r = json.loads(p.read_text())
        if set_name in (None, r["set"]):
            if r["set"] not in items:
                try:
                    items[r["set"]] = {i["id"]: i for i in load(r["set"])["items"]}
                except ValueError:
                    items[r["set"]] = {}
            out.append(rescore(r, items[r["set"]]) | {"file": p.name})
    return out


def latest_by_model(set_name):
    """The newest run of each model in each mode on a set."""
    best = {}
    for r in runs(set_name):
        key = (r["model"], bool(r.get("retrieval")))
        if key not in best or r["at"] > best[key]["at"]:
            best[key] = r
    return sorted(best.values(), key=lambda r: (-r["right"], r["model"], bool(r.get("retrieval"))))


def compare(set_name):
    """One row per model: closed-book and retrieval scores side by side."""
    rows = {}
    for r in latest_by_model(set_name):
        mode = "retrieval" if r.get("retrieval") else "closed"
        row = rows.setdefault(r["model"], {"model": r["model"], "closed": None, "retrieval": None})
        took = [x.get("seconds", 0) for x in r["results"] if not x.get("error")]
        res = r["results"]
        row[mode] = {"right": r["right"], "of": r["of"], "at": r["at"], "seconds": round(sum(took), 1),
                     "median": sorted(took)[len(took) // 2] if took else None,
                     "abstained": sum(x["verdict"] == "abstained" for x in res),
                     "no_answer": sum(x["verdict"] == "no answer" for x in res),
                     "yes_no_right": sum(x["right"] and x["yes_no"] for x in res),
                     "yes_no_of": sum(x["yes_no"] for x in res)}
        if mode == "retrieval":
            got = [x for x in r["results"] if "found" in x]
            row["retrieval"]["found"] = sum(x["found"] for x in got)
            row["retrieval"]["missed_with_answer"] = sum(x["found"] and not x["right"] for x in got)
    out = list(rows.values())
    for row in out:
        c, o = row["closed"], row["retrieval"]
        row["gain"] = o["right"] - c["right"] if c and o else None
    return sorted(out, key=lambda r: -max((r[m] or {"right": -1})["right"] for m in ("closed", "retrieval")))


def sets():
    out = []
    for p in sorted(SETS.glob("*.json")):
        spec = json.loads(p.read_text())
        out.append({"name": p.stem, "corpus": spec["name"], "about": spec.get("about", ""),
                    "items": len(spec["items"]), "problems": check(spec),
                    "scores": [{k: r.get(k) for k in ("model", "right", "of", "at", "retrieval")}
                               for r in latest_by_model(p.stem)],
                    "compare": compare(p.stem)})
    return out


def detail(name):
    spec = load(name)
    latest = latest_by_model(name)
    label = lambda r: r["model"] + (" (retrieval)" if r.get("retrieval") else "")
    replies = {label(r): {x["id"]: x for x in r["results"]} for r in latest}
    return {"name": name, "about": spec.get("about", ""), "problems": check(spec),
            "models": [label(r) for r in latest],
            "items": [item | {"replies": {m: replies[m].get(item["id"]) for m in replies}} for item in spec["items"]]}


def submit(name, models, who, retrieval=False):
    spec = load(name)
    if problems := check(spec):
        raise ValueError(f"the set fails its check ({len(problems)} items); fix it before running")
    if not models:
        raise ValueError("choose at least one model")
    for m in models:
        backends.split(m)
    if retrieval:
        retrieve.index(spec["name"])   # fails now, not mid-job, if the corpus is not built
    return jobs.submit("eval", {"set": name, "models": models, "retrieval": bool(retrieval)}, who)


def open_book(corpus_name, question):
    """The user message for a retrieval run, and the passages it holds."""
    hits = retrieve.search(corpus_name, question, PASSAGES)
    text = "\n\n".join(f"[{n}] {h['doc']}\n{h['text']}" for n, h in enumerate(hits, 1))
    return f"Passages:\n\n{text}\n\nQuestion: {question}", hits


async def _ask(model, question, system=SYSTEM):
    started, answer = time.time(), {"content": "", "thinking": "", "stats": {}}
    async for piece in backends.chat(model, [{"role": "system", "content": system},
                                             {"role": "user", "content": question}],
                                     {"temperature": 0, "num_predict": LIMIT}, think=False):
        backends.absorb(answer, piece)
    return answer["content"].strip(), round(time.time() - started, 1), answer["stats"].get("tokens")


async def _run(job, outdir):
    p = job["params"]
    spec = load(p["set"])
    RUNS.mkdir(parents=True, exist_ok=True)
    book = bool(p.get("retrieval"))
    mode = "with retrieval" if book else "closed book"
    board = []
    for model in p["models"]:
        results = []
        for n, item in enumerate(spec["items"], 1):
            extra = {}
            try:
                if book:
                    message, hits = open_book(spec["name"], item["question"])
                    extra = {"found": any(is_right(h["text"], item) for h in hits),
                             "passages": [f"{h['doc']}#{h['n']}" for h in hits]}
                    reply, seconds, tokens = await _ask(model, message, OPEN_BOOK)
                else:
                    reply, seconds, tokens = await _ask(model, item["question"])
                v = verdict(reply, item, tokens)
                results.append({"id": item["id"], "right": v == "right", "verdict": v, "reply": reply,
                                "tokens": tokens, "expected": item["answer"], "seconds": seconds} | extra)
            except Exception as e:
                results.append({"id": item["id"], "right": False, "verdict": "no answer", "reply": "", "error": str(e),
                                "expected": item["answer"], "seconds": 0} | extra)
            if n % 10 == 0 or n == len(spec["items"]):
                jobs.log(job, f"{model}: {n} of {len(spec['items'])} asked, "
                              f"{sum(r['right'] for r in results)} right so far")
        run = {"model": model, "set": p["set"], "retrieval": book, "at": time.time(), "job": job["id"],
               "right": sum(r["right"] for r in results), "of": len(results), "results": results}
        tag = "-retrieval" if book else ""
        name = f"{p['set']}-{model.replace(':', '_').replace('/', '_')}{tag}-{time.strftime('%Y%m%d-%H%M%S')}.json"
        (RUNS / name).write_text(json.dumps(run, indent=1, ensure_ascii=False))
        board.append({"model": model, "mode": mode, "right": run["right"], "of": run["of"]})
        if book:
            run["found"] = sum(r.get("found", False) for r in results)
        jobs.log(job, f"{model}: {run['right']} of {run['of']} right ({mode})")
        await backends.release(model)
    return {"set": p["set"], "retrieval": book, "scores": board}


jobs.register("eval", _run)

"""Evaluation sets: questions with answers backed by quotes from a corpus.

A set is catalog/eval/<name>.json ({name, about, items: [{id, question,
answer, accept, source, quote}]}); `name` is the corpus it is checked
against. check() proves every quote is word for word in its source document
and every answer is in its quote, so no answer rests on memory. A run (job
kind "eval") asks each model every question and scores the replies; runs are
kept in data/eval/<set>-<model>[-retrieval]-<time>.json.

Two modes, run on the same questions so they compare directly:
- closed book: the model answers from what it learned in training alone;
- with retrieval: it is first given the corpus passages a search
  (retrieve.py: words alone, or words and meaning, "hybrid") ranks top. Each reply records whether the
  answer was in those passages, so a miss reads as "search failed" or
  "the model had it and still missed".
A fine-tuned model is a third column later: the same set, its own model id.

Credit: a reply earns the share of the answer it gets right (both parts of a
two-part answer, every file of an engine fix: 1 point; one of two: 0.5), and
a run's points are the sum; "right" counts replies with full credit.
Scoring is strict: a reply counts as right only when it contains the answer
or an accepted wording as whole words ("no" is not found inside "know"), or
every key term of one in any order (numbers, names, no/not; filler words
such as "with" and "the" may differ), and
it is wrong whatever it contains when it says it does not know (an
abstention) or is not an answer at all (a model that thinks regardless of the
switch can run out of room mid-reasoning: its reasoning is not its answer).
Every saved run is re-scored with these rules when it is read, so a scoring
fix reaches old runs too. A closed-book run has no sources: a right answer may
be knowledge (public games are in every model's training) or a lucky guess
(yes/no questions are a coin toss), so the board shows yes/no questions apart.
Read the misses before drawing conclusions.
"""
import asyncio
import json
import re
import time
from pathlib import Path

from . import backends, corpus, jobs, retrieve
from .config import CATALOG, DATA

SETS = CATALOG / "eval"
RUNS = DATA / "eval"
SYSTEM = ("Answer the question about a Moddable Games rulebook or Moddable's own software "
          "in one short sentence. If you do not know, say you do not know.")
FILES_SYSTEM = ("You are given an issue from the Moddable Games engine repository (a JavaScript monorepo: "
                "packages/, js/, scripts/). Name the source files that would need to change to fix it, as repository "
                "paths, one per line. Name at most six. If you cannot tell, say you do not know.")
FILES_OPEN_BOOK = FILES_SYSTEM.replace("If you cannot tell", "Use the passages below; if they do not help")
OPEN_BOOK = ("Answer the question about a Moddable Games rulebook or Moddable's own software "
             "in one short sentence, using the passages below. If they do not say, say you do not know.")
PASSAGES = 4
LIMIT = 1500       # answer tokens: room for a model that thinks whatever the switch says
FILES_LIMIT = 4000  # engine issues: a reasoning model reads the issue and the code before naming files


def limit_for(item):
    return FILES_LIMIT if "files" in item else LIMIT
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


def files_named(reply: str, item) -> int:
    """How many of the item's files the reply names (full path, or a file name unique in the answer)."""
    text = reply.replace("\\", "/")
    names = [Path(f).name for f in item["files"]]
    return sum(f in text or (names.count(Path(f).name) == 1 and re.search(
        r"(?<![\w.-])" + re.escape(Path(f).name) + r"(?![\w.-])", text) is not None) for f in item["files"])


# A reply that thinks aloud: reasoning in think tags, or prose that opens by
# talking about the task. Only where it lands is the answer; paths and numbers
# mentioned on the way there earn nothing.
ALOUD = re.compile(r"^(the user'?s?|we are given|we need|okay|ok,|let me|let's|hmm|first,|i need|i will|i'll|alright|so,)\b", re.I)


def final_answer(reply: str) -> str:
    """The part of a reply that is its answer: after the last </think>, or the last
    paragraph of a reply that thinks aloud; otherwise the whole reply."""
    text = reply.strip()
    if "</think>" in text:
        return text.rsplit("</think>", 1)[1].strip()
    if ALOUD.match(text):
        return re.split(r"\n\s*\n", text)[-1].strip()
    return text


def credit(reply: str, item) -> float:
    """Share of the answer the reply gets: files named of the fix's files, parts met of a
    several-part answer (each part from the quote), else 1 or 0."""
    if "files" in item:
        return files_named(final_answer(reply), item) / len(item["files"])
    if item.get("parts"):   # the accepted wordings of a several-part answer are single parts: never full credit alone
        if contains(reply, item["answer"]) or has_terms(reply, item["answer"]):
            return 1.0
        met = sum(any(contains(reply, a) or has_terms(reply, a) for a in part) for part in item["parts"])
        return met / len(item["parts"])
    return 1.0 if is_right(reply, item) else 0.0


def verdict(reply: str, item, tokens=None, limit=None) -> str:
    """right (all of it), partly right, wrong, abstained or no answer. limit is the token
    limit the reply ran under (runs before 2026-11-13 all had LIMIT)."""
    if not reply.strip():
        return "no answer"
    long_ok = "files" in item
    if long_ok and not final_answer(reply):   # reasoning with nothing after it
        return "no answer"   # a list of paths is long by nature: only the token limit means cut off
    if (tokens is not None and tokens >= (limit or LIMIT)) or (not long_ok and len(reply) > RAMBLE):
        return "no answer"
    share = credit(reply, item)
    if share == 0 and ABSTAIN.search(plain(reply)):
        return "abstained"
    return "right" if share >= 1 else "partly right" if share > 0 else "wrong"


FILLER = set("a an the in on at of to with and or is are be by for its their it as".split())


def key_terms(phrase: str):
    """The words that carry an answer: numbers (+2, 8x8), names, no/not; filler dropped."""
    return [w for w in re.findall(r"[+-]?[a-z0-9]+(?:x[0-9]+)?", plain(phrase)) if w not in FILLER]


NUMBER = re.compile(r"[+-]?\d+(?:x\d+)?$")


def has_terms(text: str, phrase: str) -> bool:
    """Every key term of the phrase in the text as a whole word, in any order; a number
    must stand by the word it counts ("12 suits" is not met by "4 suits of 12 each")."""
    terms = key_terms(phrase)
    if not terms or not all(contains(text, w) for w in terms):
        return False
    body = plain(text)
    for n, w in enumerate(terms[:-1]):
        nxt = terms[n + 1]
        if NUMBER.match(w) and not NUMBER.match(nxt):
            near = r"(?<![a-z0-9])" + re.escape(w) + r"(?:\W+\w+)?\W+" + re.escape(nxt) + r"(?![a-z0-9])"
            if not re.search(near, body):
                return False
    return True


def is_right(text: str, item) -> bool:
    """The answer or an accepted wording, as a phrase or as all its key terms in any order
    ("an 8x8 area with a 4x4 water block in the middle" answers "8x8 with 4x4 water in the middle")."""
    return any(contains(text, a) or has_terms(text, a) for a in [item["answer"], *item.get("accept", [])])


def yes_no(item) -> bool:
    return "files" not in item and plain(item["answer"]).split(",")[0] in ("yes", "no")


def rescore(run, items):
    """Apply today's rules to a saved run (replies are kept, so this is exact)."""
    for x in run["results"]:
        item = items.get(x["id"])
        if item:
            x["verdict"] = "no answer" if x.get("error") else verdict(x["reply"], item, x.get("tokens"), x.get("limit"))
            x["right"] = x["verdict"] == "right"
            x["score"] = round(credit(x["reply"], item), 3) if x["verdict"] in ("right", "partly right") else 0.0
            if "files" in item:
                x["named"] = files_named(final_answer(x["reply"]), item)
            x["yes_no"] = yes_no(item)
    run["right"] = sum(x["right"] for x in run["results"])
    run["points"] = round(sum(x.get("score", 0) for x in run["results"]), 1)
    return run


def load(name):
    path = SETS / f"{name}.json"
    if not path.exists():
        raise ValueError(f"no evaluation set named {name}")
    spec = json.loads(path.read_text())
    if spec.get("kind") == "files":   # answers shown like a quoted set's: the files, and the commits as the source
        for item in spec["items"]:
            item.setdefault("answer", ", ".join(item["files"]))
            item.setdefault("quote", "Changed by " + ", ".join(item["commits"]))
            item.setdefault("source", f"{spec.get('repo', '')}#{item['issue']}")
    return spec


def check(spec):
    """{item id: problem} for every item that fails; empty when all pass."""
    try:
        docs = {d["id"]: d["text"] for d in corpus.docs(spec["name"])}
    except ValueError as e:
        return {"*": str(e)}
    problems = {}
    if spec.get("kind") == "files":
        paths = {d["path"] for d in corpus.docs(spec["name"]) if d["repo"] == "moddable-engine"}
        for item in spec["items"]:
            missing = [f for f in item["files"] if f not in paths]
            if missing:
                problems[item["id"]] = f"not in the corpus: {', '.join(missing)}"
        return problems
    for item in spec["items"]:
        if item["source"] not in docs:
            problems[item["id"]] = "source not in the corpus"
        elif item["quote"] not in docs[item["source"]]:
            problems[item["id"]] = "quote not found word for word in the source"
        elif not is_right(item["quote"], item):
            problems[item["id"]] = "neither the answer nor an accepted wording is in the quote"
        elif item.get("parts") and credit(item["quote"], item) < 1:
            problems[item["id"]] = "a part of the answer is not in the quote"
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


MODES = {"closed": "closed book", "words": "word search", "hybrid": "word and meaning search"}


def mode_of(r):
    """closed, words or hybrid (retrieval runs before hybrid existed were word search)."""
    return r.get("search", "words") if r.get("retrieval") else "closed"


def latest_by_model(set_name):
    """The newest run of each model in each mode on a set."""
    best = {}
    for r in runs(set_name):
        key = (r["model"], mode_of(r))
        if key not in best or r["at"] > best[key]["at"]:
            best[key] = r
    return sorted(best.values(), key=lambda r: (-r["points"], r["model"], mode_of(r)))


def compare(set_name):
    """One row per model: closed-book, word-search and hybrid scores side by side."""
    rows = {}
    for r in latest_by_model(set_name):
        mode = mode_of(r)
        row = rows.setdefault(r["model"], {"model": r["model"], "closed": None, "words": None, "hybrid": None})
        took = [x.get("seconds", 0) for x in r["results"] if not x.get("error")]
        res = r["results"]
        row[mode] = {"right": r["right"], "points": r["points"], "of": r["of"], "at": r["at"], "seconds": round(sum(took), 1),
                     "partly": sum(x["verdict"] == "partly right" for x in res),
                     "median": sorted(took)[len(took) // 2] if took else None,
                     "abstained": sum(x["verdict"] == "abstained" for x in res),
                     "no_answer": sum(x["verdict"] == "no answer" for x in res),
                     "yes_no_right": sum(x["right"] and x["yes_no"] for x in res),
                     "yes_no_of": sum(x["yes_no"] for x in res),
                     "tokens_out": sum(x.get("tokens") or 0 for x in res) if any(x.get("tokens") is not None for x in res) else None,
                     "tokens_in": sum(x.get("prompt_tokens") or 0 for x in res) if any(x.get("prompt_tokens") is not None for x in res) else None,
                     "seconds_per_point": round(sum(took) / r["points"], 1) if r["points"] else None}
        if mode != "closed":
            got = [x for x in r["results"] if "found" in x]
            row[mode]["found"] = sum(x["found"] for x in got)
            row[mode]["missed_with_answer"] = sum(x["found"] and not x["right"] for x in got)
    out = list(rows.values())
    for row in out:
        c = row["closed"]
        best = max((row[m] for m in ("words", "hybrid") if row[m]), key=lambda s: s["points"], default=None)
        row["gain"] = round(best["points"] - c["points"], 1) if c and best else None
    return sorted(out, key=lambda r: -max((r[m] or {"points": -1})["points"] for m in MODES))


def sets():
    out = []
    for p in sorted(SETS.glob("*.json")):
        spec = json.loads(p.read_text())
        out.append({"name": p.stem, "title": spec.get("title", p.stem), "corpus": spec["name"], "about": spec.get("about", ""),
                    "items": len(spec["items"]), "problems": check(spec),
                    "scores": [{k: r.get(k) for k in ("model", "right", "points", "of", "at", "retrieval")} | {"mode": mode_of(r)}
                               for r in latest_by_model(p.stem)],
                    "modes": MODES, "embeddings": retrieve.status(spec["name"]),
                    "compare": compare(p.stem)})
    return out


def detail(name):
    """Every question with each model's latest reply, grouped by mode (closed, words, hybrid)."""
    spec = load(name)
    by_mode = {}
    for r in latest_by_model(name):
        by_mode.setdefault(mode_of(r), {})[r["model"]] = {x["id"]: x for x in r["results"]}
    modes = [m for m in MODES if m in by_mode]
    return {"name": name, "title": spec.get("title", name), "about": spec.get("about", ""),
            "kind": spec.get("kind", "answer"), "problems": check(spec),
            "modes": [{"id": m, "label": MODES[m]} for m in modes],
            "models": sorted({model for runs in by_mode.values() for model in runs}),
            "items": [item | {"replies": {m: {model: res.get(item["id"]) for model, res in by_mode[m].items()}
                                          for m in modes}} for item in spec["items"]]}


def submit(name, models, who, retrieval=False, search="words"):
    spec = load(name)
    if problems := check(spec):
        raise ValueError(f"the set fails its check ({len(problems)} items); fix it before running")
    if not models:
        raise ValueError("choose at least one model")
    for m in models:
        backends.split(m)
    if search not in ("words", "hybrid"):
        raise ValueError("search is words or hybrid")
    if retrieval:
        retrieve.index(spec["name"])   # fails now, not mid-job, if the corpus is not built
        if search == "hybrid" and not retrieve.status(spec["name"])["current"]:
            raise ValueError("hybrid search needs the embedding index: build it on the Corpus page first")
    params = {"set": name, "models": models, "retrieval": bool(retrieval)}
    if retrieval:
        params["search"] = search
    return jobs.submit("eval", params, who)


def open_book(corpus_name, question, search="words", k=PASSAGES):
    """The user message for a retrieval run, and the passages it holds."""
    hits = retrieve.search(corpus_name, question, k, search)
    text = "\n\n".join(f"[{n}] {h['doc']}\n{h['text']}" for n, h in enumerate(hits, 1))
    return f"Passages:\n\n{text}\n\nQuestion: {question}", hits


def doc_path(doc_id):
    """moddable-engine/packages/x.js -> packages/x.js (corpus ids are repo/path)."""
    return doc_id.split("/", 1)[1] if "/" in doc_id else doc_id


async def _ask(model, question, system=SYSTEM, limit=LIMIT):
    started, answer = time.time(), {"content": "", "thinking": "", "stats": {}}
    async for piece in backends.chat(model, [{"role": "system", "content": system},
                                             {"role": "user", "content": question}],
                                     {"temperature": 0, "num_predict": limit}, think=False):
        backends.absorb(answer, piece)
    stats = dict(answer["stats"])
    if answer["thinking"].strip():   # reasoning the backend kept apart from the answer
        stats["thinking"] = answer["thinking"].strip()
    return answer["content"].strip(), round(time.time() - started, 1), stats


async def _run(job, outdir):
    p = job["params"]
    spec = load(p["set"])
    RUNS.mkdir(parents=True, exist_ok=True)
    book = bool(p.get("retrieval"))
    search = p.get("search", "words")
    mode = MODES[search] if book else MODES["closed"]
    board = []
    for model in p["models"]:
        results = []
        for n, item in enumerate(spec["items"], 1):
            extra = {}
            try:
                files = spec.get("kind") == "files"
                if book:
                    message, hits = await asyncio.to_thread(open_book, spec["name"], item["question"], search,
                                                            8 if files else PASSAGES)
                    found = (any(doc_path(h["doc"]) in item["files"] for h in hits) if files
                             else any(is_right(h["text"], item) for h in hits))
                    extra = {"found": found, "passages": [f"{h['doc']}#{h['n']}" for h in hits]}
                    reply, seconds, stats = await _ask(model, message, FILES_OPEN_BOOK if files else OPEN_BOOK, limit_for(item))
                else:
                    reply, seconds, stats = await _ask(model, item["question"], FILES_SYSTEM if files else SYSTEM, limit_for(item))
                v = verdict(reply, item, stats.get("tokens"), limit_for(item))
                results.append({"id": item["id"], "right": v == "right", "verdict": v, "reply": reply,
                                "tokens": stats.get("tokens"), "limit": limit_for(item), "prompt_tokens": stats.get("prompt_tokens"),
                                **({"thinking": stats["thinking"]} if stats.get("thinking") else {}),
                                "expected": item["answer"], "seconds": seconds} | extra)
            except Exception as e:
                results.append({"id": item["id"], "right": False, "verdict": "no answer", "reply": "", "error": str(e),
                                "expected": item["answer"], "seconds": 0} | extra)
            if n % 10 == 0 or n == len(spec["items"]):
                jobs.log(job, f"{model}: {n} of {len(spec['items'])} asked, "
                              f"{sum(r['right'] for r in results)} right so far")
        run = {"model": model, "set": p["set"], "retrieval": book, "at": time.time(), "job": job["id"],
               **({"search": search} if book else {}),
               "right": sum(r["right"] for r in results), "of": len(results), "results": results}
        tag = ("-retrieval" if search == "words" else "-hybrid") if book else ""
        name = f"{p['set']}-{model.replace(':', '_').replace('/', '_')}{tag}-{time.strftime('%Y%m%d-%H%M%S')}.json"
        (RUNS / name).write_text(json.dumps(run, indent=1, ensure_ascii=False))
        board.append({"model": model, "mode": mode, "right": run["right"], "of": run["of"]})
        if book:
            run["found"] = sum(r.get("found", False) for r in results)
        jobs.log(job, f"{model}: {run['right']} of {run['of']} right ({mode})")
        await backends.release(model)
    return {"set": p["set"], "retrieval": book, "scores": board}


jobs.register("eval", _run)

"""Recipes: saved chains of tools run on a batch (Generate, Cut out, Vectorise), with an
approval step where wanted.

A tool stays a tool when its models work on one thing together and nobody would stop half way
(Faceset draws every expression from the same neutral portrait; Turn an object needs its own
turned view). A recipe is for steps that are each useful alone, may be judged one by one, and
are run on many things: it only queues ordinary tool runs, so each step is a normal job with
its own provenance, on the Jobs page and in the Gallery.

Shipped recipes are in catalog/recipes.json, saved ones in data/recipes/<id>.json:
    {"id", "name", "description", "steps": [step, ...], "updated", "by"}
A step:
    {"tool", "name",
     "inputs": {input: value},      settings; {text} in a text is the item's text, {words} the
                                    person's description from their page
     "takes": {input: source},      files: "item" (the item's own file), "step.1" (what step 1
                                    made, or what was picked of it), "step.1:other.wav" (that
                                    file of it, * allowed), "person.picture", "person.voice"
     "result": "01-neutral.png",    which of its files count as its result (* allowed; default:
                                    the tool's own results)
     "approve": true,               the owner looks and picks before the next step
     "person_media": kind,          the result goes on the person's page (kept when approved)
     "hidden_face": "skip" or {input: value}}   for people whose face is never shown
A batch's items: {"label", "file", "text", "person"}; needs() says which of them a recipe uses.

Runs are in data/recipe-runs/<id>.json, with a cell per item and step:
    {"state": waiting | running | approve | done | skipped | failed | rejected | stopped,
     "job", "files" (its results), "pick", "error", "seed" (of another try)}
Every item's step joins the queue when the one before it is settled. Queues run in order, so a
batch goes stage by stage: all the pictures, then all the cut-outs.
"""
import fnmatch
import json
import re
import threading
import time
import uuid

from . import cast, events, gallery, jobs, tools
from .config import DATA, ROOT

SHIPPED = ROOT / "catalog" / "recipes.json"
STORE = DATA / "recipes"
RUNS = DATA / "recipe-runs"
MAX_STEPS, MAX_ITEMS = 8, 200
MEDIA = ("image", "audio", "video", "model")
SOURCE = re.compile(r"item|person\.(picture|voice)|step\.([1-9])(:[\w.*/ -]+)?")
SETTLED = ("done", "skipped")
_lock = threading.RLock()   # a finished job and a click may both move a run on


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False))
    tmp.replace(path)


def _id(value):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,60}", str(value)):
        raise ValueError("bad id")
    return str(value)


# ---- recipes -----------------------------------------------------------------------------

def _shipped():
    return [r | {"shipped": True} for r in json.loads(SHIPPED.read_text())]


def listing():
    """Every recipe, saved ones first, each with what its items need."""
    own = [json.loads(p.read_text()) for p in sorted(STORE.glob("*.json"))] if STORE.exists() else []
    return [r | {"needs": needs(r)} for r in own + _shipped()]


def get(rid):
    path = STORE / f"{_id(rid)}.json"
    if path.exists():
        return json.loads(path.read_text())
    return next((r for r in _shipped() if r["id"] == rid), None)


def needs(recipe):
    """What each item of a batch must have: {"file": "image" or None, "text": bool, "person": bool}."""
    file, text, person = None, False, False
    for step in recipe["steps"]:
        spec = (tools.get(step["tool"]) or {}).get("inputs") or {}
        for name, source in (step.get("takes") or {}).items():
            if source == "item":
                file = spec.get(name, {}).get("type")
            person = person or source.startswith("person.")
        words = " ".join(str(v) for v in (step.get("inputs") or {}).values())
        text = text or "{text}" in words
        person = person or "{words}" in words or bool(step.get("person_media"))
    return {"file": file, "text": text, "person": person}


def _check_step(n, step):
    what = f"step {n}"
    tool = tools.get(str(step.get("tool", "")))
    if not tool:
        raise ValueError(f"{what}: no tool {step.get('tool')!r}")
    what += f" ({tool['name']})"
    spec, inputs, takes = tool.get("inputs") or {}, step.get("inputs") or {}, step.get("takes") or {}
    unknown = sorted((set(inputs) | set(takes)) - set(spec))
    if unknown:
        raise ValueError(f"{what} has no input {', '.join(unknown)}")
    for name, source in takes.items():
        m = SOURCE.fullmatch(str(source))
        if spec[name]["type"] not in MEDIA:
            raise ValueError(f"{what}: {name} is not a file input")
        if not m:
            raise ValueError(f"{what}: {name} comes from item, step.1, step.1:<file>, person.picture or person.voice")
        if m.group(2) and int(m.group(2)) >= n:
            raise ValueError(f"{what}: {name} must come from an earlier step")
    missing = [i for i, s in spec.items() if s.get("required") and s.get("default") is None
               and i not in takes and inputs.get(i) in (None, "")]
    if missing:
        raise ValueError(f"{what} needs {', '.join(missing)}")
    hidden = step.get("hidden_face")
    if hidden and hidden != "skip" and not (isinstance(hidden, dict) and set(hidden) <= set(spec)):
        raise ValueError(f"{what}: hidden_face is \"skip\" or inputs of the tool")
    kind = step.get("person_media")
    if kind and not any(kind in kinds for kinds in cast.KINDS.values()):
        raise ValueError(f"{what}: person_media is a kind of the People page's media")
    # the fixed settings, checked as a run would be (files and {text} come later)
    fixed = {k: v for k, v in inputs.items() if k not in takes}
    loose = {**tool, "inputs": {k: {**s, "required": False} for k, s in spec.items() if k not in takes}}
    tools.validate(loose, fixed)
    keep = ("tool", "name", "inputs", "takes", "result", "approve", "person_media", "hidden_face")
    return {k: step[k] for k in keep if step.get(k)}


def save(recipe, who):
    """Create (no id) or replace a saved recipe. A shipped one saved again becomes your own copy."""
    name = str(recipe.get("name") or "").strip()[:80]
    steps = recipe.get("steps") or []
    if not name:
        raise ValueError("a recipe needs a name")
    if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS:
        raise ValueError(f"a recipe has 1 to {MAX_STEPS} steps")
    rid = _id(recipe.get("id") or re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:50] or uuid.uuid4().hex[:8])
    if not recipe.get("id") and get(rid):
        rid = f"{rid}-{uuid.uuid4().hex[:4]}"
    out = {"id": rid, "name": name, "description": str(recipe.get("description") or "").strip()[:1000],
           "steps": [_check_step(n, s) for n, s in enumerate(steps, 1)], "updated": round(time.time(), 3), "by": who}
    _write(STORE / f"{rid}.json", out)
    return out | {"needs": needs(out)}


def delete(rid):
    path = STORE / f"{_id(rid)}.json"
    if not path.exists():
        raise ValueError("no such saved recipe (the shipped ones stay)")
    path.unlink()
    return rid


# ---- runs --------------------------------------------------------------------------------

def run_get(run_id):
    path = RUNS / f"{_id(run_id)}.json"
    return json.loads(path.read_text()) if path.exists() else None


def runs():
    """Every run, newest first, as summaries: how many cells are in each state."""
    out = []
    for path in RUNS.glob("*.json"):
        r = json.loads(path.read_text())
        out.append({k: r[k] for k in ("id", "collection", "status", "created", "by")}
                   | {"recipe": r["recipe"]["name"], "items": len(r["items"]), "steps": len(r["recipe"]["steps"]),
                      "counts": _counts(r)})
    return sorted(out, key=lambda r: -r["created"])


def _counts(run):
    out = {}
    for row in run["cells"]:
        for c in row:
            out[c["state"]] = out.get(c["state"], 0) + 1
    return out


def waiting():
    """Runs with something for the owner to look at: [{id, recipe, collection, count}]."""
    return [{"id": r["id"], "recipe": r["recipe"], "collection": r["collection"], "count": r["counts"]["approve"]}
            for r in runs() if r["counts"].get("approve")] if RUNS.exists() else []


def start(rid, items, who, collection=None, priority="normal"):
    """Run a recipe on a batch. Returns the run."""
    recipe = get(rid)
    if not recipe:
        raise ValueError("no such recipe")
    recipe = {k: v for k, v in recipe.items() if k != "shipped"}
    want = needs(recipe)
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_ITEMS:
        raise ValueError(f"a batch has 1 to {MAX_ITEMS} items")
    if priority not in jobs.PRIORITIES:
        raise ValueError(f"priority is one of {', '.join(jobs.PRIORITIES)}")
    clean = []
    for n, item in enumerate(items, 1):
        row = {k: str(item.get(k) or "").strip() for k in ("label", "file", "text", "person")}
        if want["file"]:
            if not row["file"]:
                raise ValueError(f"item {n} needs {'an' if want['file'] in ('image', 'audio') else 'a'} {want['file']} file")
            tools.uploads.resolve(row["file"], want["file"])
        if want["text"] and not row["text"]:
            raise ValueError(f"item {n} needs a text")
        who_it_is = cast.get(row["person"]) if row["person"] else None
        if (want["person"] or row["person"]) and not who_it_is:
            raise ValueError(f"item {n} needs someone from the People page")
        row["label"] = (row["label"] or (who_it_is or {}).get("name") or row["text"] or f"item {n}")[:80]
        clean.append(row)
    name = str(collection or f"{recipe['name']} {time.strftime('%Y-%m-%d')}").strip()[:80]
    run = {"id": time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4], "recipe": recipe, "items": clean,
           "collection": name, "priority": priority, "by": who, "created": round(time.time(), 3), "status": "running",
           "cells": [[{"state": "waiting"} for _ in recipe["steps"]] for _ in clean]}
    with _lock:
        _advance(run)
    return run


def _tool_files(tool, job):
    return gallery._split((job.get("result") or {}).get("files") or [], tool.get("results"))[0]


def _source(run, i, source):
    """The file an input takes: an upload id or job:<id>/<file>."""
    item = run["items"][i]
    if source == "item":
        return item["file"]
    if source.startswith("person."):
        person = cast.get(item["person"])
        if not person:
            raise ValueError("this person is no longer on the People page")
        if source == "person.picture":
            found = (cast.best(item["person"]) or {}).get("src")
        else:
            found = (person.get("voice") or {}).get("sample") or next(
                (m["src"] for m in person["media"] if m["kind"] == "voice" and m["status"] == "kept"), None)
        if not found:
            raise ValueError(f"{person['name']} has no kept {source.split('.')[1]} on the People page")
        return found
    step, _, pattern = source.removeprefix("step.").partition(":")
    cell = run["cells"][i][int(step) - 1]
    if cell["state"] != "done":
        raise ValueError(f"step {step} made nothing for this one")
    if not pattern:
        return f"job:{cell['job']}/{cell['pick']}"
    files = ((jobs.get(cell["job"]) or {}).get("result") or {}).get("files") or []
    hit = next((f for f in files if fnmatch.fnmatch(f, pattern)), None)
    if not hit:
        raise ValueError(f"step {step} made no {pattern}")
    return f"job:{cell['job']}/{hit}"


def _submit(run, i, n):
    """Queue one cell's tool run, or skip it. Raises ValueError with what is wrong."""
    step, item, cell = run["recipe"]["steps"][n], run["items"][i], run["cells"][i][n]
    tool = tools.get(step["tool"])
    if not tool:
        raise ValueError(f"the tool {step['tool']} is no longer installed")
    person = cast.get(item["person"]) if item["person"] else None
    hidden = bool(person and (person.get("rules") or {}).get("hide_face"))
    if hidden and step.get("hidden_face") == "skip":
        cell.update(state="skipped", error="their face is never shown")
        return
    words = cast.BOOK.prompt_words(person) if person else ""
    fill = lambda v: v.replace("{text}", item["text"]).replace("{words}", words) if isinstance(v, str) else v
    inputs = {k: fill(v) for k, v in (step.get("inputs") or {}).items()}
    if hidden:
        inputs |= step.get("hidden_face") or {}
    inputs |= {name: _source(run, i, source) for name, source in (step.get("takes") or {}).items()}
    if cell.get("seed") is not None:
        inputs["seed"] = cell["seed"]
    job = tools.submit(step["tool"], inputs, run["by"], run["collection"], item["label"], run["priority"],
                       item["person"] if tool.get("people") and item["person"] else None)
    cell.update(state="running", job=job["id"])
    cell.pop("error", None)


def _collect(run, i, n):
    """A running cell whose job has ended: its files, or why there are none."""
    step, cell = run["recipe"]["steps"][n], run["cells"][i][n]
    job = jobs.get(cell["job"])
    if job and job["status"] in ("queued", "running"):
        return False
    if not job or job["status"] != "done":
        cell.update(state="failed", error=(job or {}).get("error") or "the run was deleted")
        return True
    every = (job.get("result") or {}).get("files") or []
    files = [f for f in every if fnmatch.fnmatch(f, step["result"])] if step.get("result") \
        else _tool_files(tools.get(step["tool"]) or {}, job)
    if not files:
        cell.update(state="failed", error=f"made no {step.get('result') or 'files'}")
        return True
    cell.update(state="approve" if step.get("approve") else "done", files=files, pick=files[0])
    if cell["state"] == "done":
        _file(run, i, n, "waiting")
    return True


def _file(run, i, n, status):
    """The result on the person's page, when the step says so."""
    step, item, cell = run["recipe"]["steps"][n], run["items"][i], run["cells"][i][n]
    if not (step.get("person_media") and item["person"]):
        return
    try:
        cast.BOOK.add_media(item["person"], [{"src": f"job:{cell['job']}/{cell['pick']}", "kind": step["person_media"],
                                              "label": run["recipe"]["name"][:60], "status": status}], run["by"])
    except ValueError as e:
        cell["error"] = f"made, but not added to their page: {e}"


def _advance(run):
    """Move every item on as far as it can go, and save the run."""
    if run["status"] == "stopped":
        return
    for i, row in enumerate(run["cells"]):
        for n, cell in enumerate(row):
            if cell["state"] == "waiting":
                try:
                    _submit(run, i, n)
                except ValueError as e:
                    cell.update(state="failed", error=str(e))
            if cell["state"] == "running":
                _collect(run, i, n)
            if cell["state"] not in SETTLED:
                break
    counts = _counts(run)
    going = counts.get("running") or counts.get("approve")
    run["status"] = "running" if going else "done"
    _write(RUNS / f"{run['id']}.json", run)


def job_ended(job):
    """Called by the queue for every job that ends: moves on the run it belongs to, if any."""
    if job.get("kind") != "tool" or not RUNS.exists():
        return
    with _lock:
        for path in RUNS.glob("*.json"):
            text = path.read_text()
            if f'"{job["id"]}"' in text:
                run = json.loads(text)
                if run["status"] == "running":
                    _advance(run)


def resume():
    """At start: runs whose jobs ended while nobody was watching."""
    with _lock:
        for path in RUNS.glob("*.json") if RUNS.exists() else []:
            run = json.loads(path.read_text())
            if run["status"] == "running":
                _advance(run)


def decide(run_id, item, step, action, who, pick=None):
    """The owner's answer on a cell: "approve" (with `pick`, one of its files), "reject" (this
    item stops here) or "again" (another try with the next seed; also for a failed cell)."""
    with _lock:
        run = run_get(run_id)
        if not run:
            raise ValueError("no such run")
        try:
            cell = run["cells"][int(item)][int(step)]
            if int(item) < 0 or int(step) < 0:
                raise IndexError
        except (IndexError, TypeError):
            raise ValueError("no such item and step")
        if run["status"] == "stopped":
            raise ValueError("this run was stopped")
        if action == "again":
            if cell["state"] not in ("approve", "failed", "rejected"):
                raise ValueError("only a result to look at, or one that failed, can be tried again")
            old = jobs.get(cell.get("job") or "") or {}
            seed = ((old.get("params") or {}).get("inputs") or {}).get("seed")
            tried = [*cell.get("tried", []), *([cell["job"]] if cell.get("job") else [])]
            failed = cell["state"] == "failed"
            cell.clear()
            cell.update(state="waiting", tried=tried)
            if isinstance(seed, (int, float)):
                count = (old["params"]["inputs"].get("count") or 1) if not failed else 0   # a failure is tried as it was
                cell["seed"] = seed + int(count)
        elif cell["state"] != "approve":
            raise ValueError("nothing to decide here")
        elif action == "approve":
            if pick and pick not in cell["files"]:
                raise ValueError("pick one of its files")
            cell.update(state="done", pick=pick or cell["pick"], decided_by=who)
            _file(run, int(item), int(step), "kept")
        elif action == "reject":
            cell.update(state="rejected", decided_by=who)
        else:
            raise ValueError("action is approve, reject or again")
        run["status"] = "running"
        _advance(run)
        return run


def stop(run_id, who):
    """Stop a run: its queued and running jobs are cancelled, what is finished stays."""
    with _lock:
        run = run_get(run_id)
        if not run or run["status"] != "running":
            raise ValueError("this run is not going")
        run["status"] = "stopped"
        going = [c["job"] for row in run["cells"] for c in row if c["state"] == "running"]
        for row in run["cells"]:
            for c in row:
                if c["state"] in ("running", "waiting", "approve"):
                    c["state"] = "stopped"
        _write(RUNS / f"{run_id}.json", run)
    for job_id in going:
        jobs.cancel(job_id, who)
    events.record("info", "recipe", f"{run['recipe']['name']}: stopped by {who}")
    return run


def run_delete(run_id):
    """Forget a finished run. Its jobs and files stay."""
    run = run_get(run_id)
    if not run or run["status"] == "running":
        raise ValueError("only a finished run can be removed (stop it first)")
    (RUNS / f"{run_id}.json").unlink()
    return run_id


jobs.on_end(job_ended)

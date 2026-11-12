"""Coding bench: the same task for several models, side by side.

Tasks live in catalog/bench/*.json:
  {"id", "title", "language": "python", "prompt", "tests": "<python asserting on the answer>",
   "entry": "<function the tests call>", "notes", "reference": "<a solution that passes>"}
The reference is never sent to a model or listed by the API; bin/bench-check.py
runs every reference against its tests. Task "all" runs every task (a suite)
and writes a scoreboard to data/bench-suites.

A run is a job (one model at a time, so each gets the whole machine and the
timings compare). For each model: the answer, its timings, the code pulled
from the first fenced block, and whether the tests passed.

The tests run model-written code. It runs as a separate Python with -I, in an
empty temporary folder, with a time limit, but it is not a sandbox: only run
tasks and models you are happy to execute locally. Turn checks off per run
with "run_tests": false.
"""
import asyncio
import json
import re
import tempfile
import time
from pathlib import Path

from . import backends, jobs
from .config import CATALOG, DATA, SETTINGS

SYSTEM = ("You are a careful programmer. Answer with one complete code block that defines everything the "
          "task asks for, then at most three short sentences on your approach.")
RUNS = DATA / "bench-runs"
SUITES = DATA / "bench-suites"   # one file per run of every task: the scoreboard


def tasks():
    return [json.loads(p.read_text()) for p in sorted((CATALOG / "bench").glob("*.json"))]


def public():
    """Tasks as agents and the UI see them: no reference solution."""
    return [{k: v for k, v in t.items() if k != "reference"} for t in tasks()]


def task(task_id):
    return next((t for t in tasks() if t["id"] == task_id), None)


def extract_code(text):
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    blocks = re.findall(r"```[a-zA-Z0-9_+-]*\n(.*?)```", text, flags=re.S)
    return max(blocks, key=len) if blocks else text


async def run_tests(code, tests, seconds=20):
    with tempfile.TemporaryDirectory() as folder:
        script = Path(folder) / "check.py"
        script.write_text(code + "\n\n# --- tests ---\n" + tests + "\nprint('ALL TESTS PASSED')\n")
        proc = await asyncio.create_subprocess_exec(SETTINGS["runtimes"]["forge"], "-I", str(script), cwd=folder,
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), seconds)
        except asyncio.TimeoutError:
            proc.kill()
            return {"passed": False, "output": f"timed out after {seconds} s"}
    text = out.decode(errors="replace")
    return {"passed": proc.returncode == 0 and "ALL TESTS PASSED" in text, "output": text[-2000:]}


async def _answer(job, model, t, p):
    """One model's answer to one task, with its timings and test result."""
    jobs.log(job, f"{model}: answering {t['id']}")
    started, answer = time.time(), {"content": "", "thinking": "", "stats": {}}
    try:
        async for piece in backends.chat(model, [{"role": "system", "content": SYSTEM},
                                                 {"role": "user", "content": t["prompt"]}],
                                         {"temperature": 0.2, "num_predict": 4096}, think=p.get("think", False)):
            backends.absorb(answer, piece)
        entry = {"model": model, "answer": answer["content"], "thinking": answer["thinking"],
                 "stats": answer["stats"], "wall_seconds": round(time.time() - started, 1)}
        entry["code"] = extract_code(answer["content"])
        if p.get("run_tests", True) and t.get("tests"):
            entry["tests"] = await run_tests(entry["code"], t["tests"])
    except Exception as e:
        entry = {"model": model, "error": str(e), "wall_seconds": round(time.time() - started, 1)}
    jobs.log(job, f"{model}: {t['id']} in {entry['wall_seconds']} s"
             + (f", tests {'passed' if entry['tests']['passed'] else 'failed'}" if "tests" in entry else ""))
    return entry


def _summary(r):
    return {"model": r["model"], "passed": r.get("tests", {}).get("passed"),
            "tokens_per_s": r.get("stats", {}).get("tokens_per_s"), "seconds": r["wall_seconds"], "error": r.get("error")}


async def _run(job, outdir):
    p = job["params"]
    chosen = tasks() if p["task"] == "all" else [task(p["task"])]
    # Each model answers every task before the next model loads, so a suite
    # loads each model once.
    answers = {t["id"]: [] for t in chosen}
    for model in p["models"]:
        for t in chosen:
            answers[t["id"]].append(await _answer(job, model, t, p))
        if len(p["models"]) > 1:
            await backends.release(model)   # the next model gets the machine to itself
    when = time.strftime("%Y-%m-%d %H:%M")
    run_ids = []
    for t in chosen:
        run_id = job["id"] if len(chosen) == 1 else f"{job['id']}-{t['id']}"
        (RUNS / f"{run_id}.json").write_text(json.dumps(
            {"id": run_id, "task": t["id"], "title": t["title"], "when": when, "suite": job["id"] if len(chosen) > 1 else None,
             "results": answers[t["id"]]}, indent=1))
        run_ids.append(run_id)
    if len(chosen) == 1:
        return {"run": run_ids[0], "summary": [_summary(r) for r in answers[chosen[0]["id"]]]}
    board = []
    for model in p["models"]:
        mine = [next(r for r in answers[t["id"]] if r["model"] == model) for t in chosen]
        speeds = [r["stats"]["tokens_per_s"] for r in mine if r.get("stats", {}).get("tokens_per_s")]
        board.append({"model": model, "passed": sum(bool(r.get("tests", {}).get("passed")) for r in mine),
                      "total": len(mine), "failed": [t["id"] for t, r in zip(chosen, mine) if not r.get("tests", {}).get("passed")],
                      "tokens_per_s": round(sum(speeds) / len(speeds), 1) if speeds else None,
                      "seconds": round(sum(r["wall_seconds"] for r in mine), 1)})
    board.sort(key=lambda b: (-b["passed"], b["seconds"]))
    suite = {"id": job["id"], "when": when, "tasks": [t["id"] for t in chosen], "board": board, "runs": run_ids}
    SUITES.mkdir(parents=True, exist_ok=True)
    (SUITES / f"{job['id']}.json").write_text(json.dumps(suite, indent=1))
    return {"suite": job["id"], "board": board}


def submit(task_id, models, who, run_tests_flag=True, think=False):
    if task_id != "all" and not task(task_id):
        raise ValueError(f"no bench task {task_id} (or \"all\" for every task)")
    if not models:
        raise ValueError("pick at least one model")
    for m in models:
        backends.split(m)
    return jobs.submit("bench", {"task": task_id, "models": models, "run_tests": run_tests_flag, "think": think}, who)


def runs():
    files = sorted(RUNS.glob("*.json"), reverse=True)
    out = []
    for f in files:
        r = json.loads(f.read_text())
        if r.get("suite"):
            continue   # suite runs are listed under their suite
        out.append({"id": r["id"], "task": r["task"], "title": r["title"], "when": r["when"],
                    "results": [_summary(x) for x in r["results"]]})
    return out


def suites():
    return [json.loads(f.read_text()) for f in sorted(SUITES.glob("*.json"), reverse=True)] if SUITES.exists() else []


def run(run_id):
    path = RUNS / f"{run_id}.json"
    if not re.fullmatch(r"[0-9a-z-]+", run_id) or not path.exists():
        return None
    return json.loads(path.read_text())


jobs.register("bench", _run)

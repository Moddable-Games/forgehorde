"""Coding bench: the same task for several models, side by side.

Tasks live in catalog/bench/*.json:
  {"id", "title", "language": "python", "prompt", "tests": "<python asserting on the answer>",
   "entry": "<function the tests call>", "notes"}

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


def tasks():
    return [json.loads(p.read_text()) for p in sorted((CATALOG / "bench").glob("*.json"))]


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


async def _run(job, outdir):
    p = job["params"]
    t = task(p["task"])
    results = []
    for model in p["models"]:
        jobs.log(job, f"{model}: answering")
        started, answer, thinking, stats = time.time(), "", "", {}
        try:
            async for piece in backends.chat(model, [{"role": "system", "content": SYSTEM},
                                                     {"role": "user", "content": t["prompt"]}],
                                             {"temperature": 0.2, "num_predict": 4096}, think=p.get("think", False)):
                answer += piece.get("delta", "")
                thinking += piece.get("thinking", "")
                stats = piece.get("done", stats)
            entry = {"model": model, "answer": answer, "thinking": thinking, "stats": stats,
                     "wall_seconds": round(time.time() - started, 1)}
            entry["code"] = extract_code(answer)
            if p.get("run_tests", True) and t.get("tests"):
                jobs.log(job, f"{model}: testing")
                entry["tests"] = await run_tests(entry["code"], t["tests"])
        except Exception as e:
            entry = {"model": model, "error": str(e), "wall_seconds": round(time.time() - started, 1)}
        results.append(entry)
        jobs.log(job, f"{model}: done in {entry['wall_seconds']} s"
                 + (f", tests {'passed' if entry.get('tests', {}).get('passed') else 'failed'}" if "tests" in entry else ""))
    run = {"id": job["id"], "task": t["id"], "title": t["title"], "when": time.strftime("%Y-%m-%d %H:%M"),
           "results": results}
    (RUNS / f"{job['id']}.json").write_text(json.dumps(run, indent=1))
    return {"run": job["id"], "summary": [{"model": r["model"], "passed": r.get("tests", {}).get("passed"),
                                           "tokens_per_s": r.get("stats", {}).get("tokens_per_s"),
                                           "seconds": r["wall_seconds"]} for r in results]}


def submit(task_id, models, who, run_tests_flag=True, think=False):
    if not task(task_id):
        raise ValueError(f"no bench task {task_id}")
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
        out.append({"id": r["id"], "task": r["task"], "title": r["title"], "when": r["when"],
                    "results": [{"model": x["model"], "passed": x.get("tests", {}).get("passed"),
                                 "tokens_per_s": x.get("stats", {}).get("tokens_per_s"),
                                 "seconds": x["wall_seconds"], "error": x.get("error")} for x in r["results"]]})
    return out


def run(run_id):
    path = RUNS / f"{run_id}.json"
    if not re.fullmatch(r"[0-9a-z-]+", run_id) or not path.exists():
        return None
    return json.loads(path.read_text())


jobs.register("bench", _run)

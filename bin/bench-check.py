"""Check the coding bench itself: every task's reference solution must pass its
own tests, so a model that fails a task failed the task, not a broken test.

    .venv/bin/python bin/bench-check.py [task id ...]

Each task in catalog/bench/<id>.json carries a "reference" (never shown to a
model; the bench sends only the prompt). Exit code 1 if any reference fails.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

BENCH = Path(__file__).resolve().parents[1] / "catalog" / "bench"

failed = []
for path in sorted(BENCH.glob("*.json")):
    task = json.loads(path.read_text())
    if sys.argv[1:] and task["id"] not in sys.argv[1:]:
        continue
    if not task.get("reference"):
        print(f"{task['id']:<20} no reference")
        failed.append(task["id"])
        continue
    with tempfile.TemporaryDirectory() as folder:
        script = Path(folder) / "check.py"
        script.write_text(task["reference"] + "\n\n# --- tests ---\n" + task["tests"] + "\nprint('ALL TESTS PASSED')\n")
        run = subprocess.run([sys.executable, "-I", str(script)], cwd=folder, capture_output=True, text=True, timeout=20)
    ok = run.returncode == 0 and "ALL TESTS PASSED" in run.stdout
    print(f"{task['id']:<20} {'ok' if ok else 'FAILED'}")
    if not ok:
        print((run.stdout + run.stderr)[-1500:])
        failed.append(task["id"])


# The bench's own answer path (bench._answer: stream, code extraction, tests)
# must pass a reference given as a model's reply. A suite once scored every
# model 0 of 20 because that path broke while the references were fine.
def pipeline_check():
    import asyncio
    sys.path.insert(0, str(BENCH.parents[1] / "server"))
    from forge import backends, bench, jobs
    task = next(json.loads(p.read_text()) for p in sorted(BENCH.glob("*.json")))

    async def fake_chat(model, messages, options, think=False):
        yield {"delta": "Here it is:\n```python\n" + task["reference"] + "\n```\n"}
        yield {"done": {"tokens_per_s": 1.0}}

    backends.chat, jobs.log = fake_chat, lambda job, line: None
    entry = asyncio.run(bench._answer({"log": []}, "fake:model", task, {"run_tests": True}))
    ok = not entry.get("error") and entry.get("tests", {}).get("passed")
    print(f"{'answer path':<20} {'ok' if ok else 'FAILED: ' + str(entry.get('error') or entry.get('tests'))}")
    return ok


if not sys.argv[1:] and not pipeline_check():
    failed.append("answer path")
sys.exit(1 if failed else 0)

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
sys.exit(1 if failed else 0)

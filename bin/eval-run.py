"""Queue an evaluation run on the ForgeHorde server on this machine and follow it.

    .venv/bin/python bin/eval-run.py [--retrieval] <set> <model id> [<model id> ...]
    e.g. bin/eval-run.py moddable ollama:qwen3.5:9b mlx:mlx-community/Qwen3.5-9B-4bit

Closed book by default; --retrieval sends each question with the top corpus
passages, so the two scores compare on the Evals page.

The run is a job in ForgeHorde's queue (one heavy job at a time); scores appear on
the Evals page and in data/eval/. Signs in with the owner cookie, so it only
works on the machine ForgeHorde runs on.
"""
import sys
import time

import httpx

BASE = "http://127.0.0.1:8765"
retrieval = "--retrieval" in sys.argv
if retrieval:
    sys.argv.remove("--retrieval")
if len(sys.argv) < 3:
    sys.exit(__doc__)
with httpx.Client(base_url=BASE, timeout=30) as client:
    client.get("/")
    r = client.post(f"/api/evals/{sys.argv[1]}/run", json={"models": sys.argv[2:], "retrieval": retrieval})
    if r.status_code != 200:
        sys.exit(r.json().get("detail", r.text))
    job, shown = r.json(), 0
    print(f"queued as job {job['id']}")
    while job["status"] in ("queued", "running"):
        time.sleep(5)
        job = client.get(f"/api/jobs/{job['id']}").json()
        for line in job["log"][shown:]:
            print(line)
        shown = len(job["log"])
    print(job["status"], job.get("error") or "")

"""Check an evaluation set against its corpus: every item's quote must appear
word for word in its source document, and its answer (or one accepted
wording) must appear in the quote. So no answer rests on memory.

    .venv/bin/python bin/eval-check.py [catalog/eval/<name>.json]

Needs the corpus built first (bin/corpus-build.py). Exit code 1 on any failure.
The check itself lives in server/forge/evals.py, shared with the Evals page.
"""
import json
import sys
from pathlib import Path

FORGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(FORGE / "server"))
from forge import evals  # noqa: E402

path = Path(sys.argv[1]) if sys.argv[1:] else FORGE / "catalog" / "eval" / "moddable.json"
spec = json.loads(path.read_text())
problems = evals.check(spec)
for item in spec["items"]:
    print(f"{item['id']:<32} {'FAILED: ' + problems[item['id']] if item['id'] in problems else 'ok'}")
if "*" in problems:
    print(problems["*"])
print(f"\n{len(spec['items']) - len(problems)} of {len(spec['items'])} items check out")
sys.exit(1 if problems else 0)

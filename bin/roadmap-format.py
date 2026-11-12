"""Write catalog/roadmap.json in its compact layout: one line per step, so diffs stay readable.
Usage: .venv/bin/python bin/roadmap-format.py"""
import json
from pathlib import Path

path = Path(__file__).resolve().parents[1] / "catalog" / "roadmap.json"
road = json.loads(path.read_text())
d = lambda v: json.dumps(v, ensure_ascii=False)
out = ["{", f' "intro": {d(road["intro"])},', ' "sections": [']
for i, s in enumerate(road["sections"]):
    head = {k: v for k, v in s.items() if k != "steps"}
    out.append("  " + d(head)[:-1] + ",")
    out.append('   "steps": [')
    out += ["    " + d(st) + ("," if j < len(s["steps"]) - 1 else "") for j, st in enumerate(s["steps"])]
    out.append("   ]}" + ("," if i < len(road["sections"]) - 1 else ""))
out += [" ]", "}", ""]
path.write_text("\n".join(out))
json.loads(path.read_text())

"""catalog/hosting.json names every tool, only real tools, and only known answers.

    .venv/bin/python tests/test_hosting.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_every_tool_is_covered():
    entries = json.loads((ROOT / "catalog" / "hosting.json").read_text())["entries"]
    tools = {p.parent.name for p in (ROOT / "tools").glob("*/tool.json")}
    named = {t for e in entries for ids in e["models"].values() for t in ids}
    assert not tools - named, f"no hosting answer: {sorted(tools - named)}"
    assert not named - tools, f"no such tool: {sorted(named - tools)}"
    for e in entries:
        assert {e["outputs"], e["hosting"]} <= {"yes", "conditions", "no", "unknown"}, e["licence"]


if __name__ == "__main__":
    test_every_tool_is_covered()
    print("ok")

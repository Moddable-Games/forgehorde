"""Check an evaluation set against its corpus: every item's quote must appear
word for word in its source document, and its answer (or one accepted
wording) must appear in the quote. So no answer rests on memory.

    .venv/bin/python bin/eval-check.py [catalog/eval/<name>.json]

Needs the corpus built first (bin/corpus-build.py). Exit code 1 on any failure.
"""
import json
import sys
from pathlib import Path

FORGE = Path(__file__).resolve().parents[1]
SAME = str.maketrans({"×": "x", "−": "-", "–": "-", "—": "-", "’": "'", "‘": "'", "“": '"', "”": '"'})


def plain(text: str) -> str:
    """Lower case, one kind of dash, quote and times sign, no markdown stars."""
    return " ".join(text.translate(SAME).replace("*", "").replace("`", "").lower().split())


def check(set_path: Path):
    spec = json.loads(set_path.read_text())
    corpus = FORGE / "data" / "corpus" / spec["name"] / "docs.jsonl"
    if not corpus.exists():
        sys.exit(f"no corpus at {corpus}: run bin/corpus-build.py first")
    docs = {d["id"]: d["text"] for d in map(json.loads, corpus.open())}
    failed = []
    for item in spec["items"]:
        problem = None
        if item["source"] not in docs:
            problem = "source not in the corpus"
        elif item["quote"] not in docs[item["source"]]:
            problem = "quote not found word for word in the source"
        elif not any(plain(a) in plain(item["quote"]) for a in [item["answer"], *item.get("accept", [])]):
            problem = "neither the answer nor an accepted wording is in the quote"
        print(f"{item['id']:<32} {'ok' if not problem else 'FAILED: ' + problem}")
        if problem:
            failed.append(item["id"])
    print(f"\n{len(spec['items']) - len(failed)} of {len(spec['items'])} items check out")
    return failed


if __name__ == "__main__":
    path = Path(sys.argv[1]) if sys.argv[1:] else FORGE / "catalog" / "eval" / "moddable.json"
    sys.exit(1 if check(path) else 0)

"""Ask a model every question in an evaluation set, closed book (no
retrieval), through Forge's own chat API, and score the answers.

    .venv/bin/python bin/eval-run.py <model id> [catalog/eval/<name>.json]
    e.g. bin/eval-run.py ollama:qwen3.5:9b

An answer counts as right when it contains the item's answer or one of its
accepted wordings (same normalising as bin/eval-check.py). This is strict:
a right answer in other words counts as wrong, so read the misses before
drawing conclusions. Results go to data/eval/<set>-<model>-<time>.json.

Runs against a Forge server on this machine (the owner cookie); run it only
when no other heavy job is using the models.
"""
import importlib.util
import json
import sys
import time
from pathlib import Path

import httpx

FORGE = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8765"
SYSTEM = ("Answer the question about a Moddable Games rulebook or Moddable's own software "
          "in one short sentence. If you do not know, say you do not know.")

spec = importlib.util.spec_from_file_location("eval_check", FORGE / "bin" / "eval-check.py")
eval_check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(eval_check)
plain = eval_check.plain


def ask(client, model, question):
    """One question, one-off chat (nothing saved), answer text and seconds."""
    start, text = time.time(), ""
    body = {"model": model, "message": question, "system": SYSTEM, "save": False, "think": False,
            "options": {"temperature": 0}}
    with client.stream("POST", f"{BASE}/api/chat", json=body, timeout=600) as reply:
        for line in reply.iter_lines():
            piece = json.loads(line) if line else {}
            if "error" in piece:
                raise RuntimeError(piece["error"])
            text += piece.get("delta", "")
    return text.strip(), round(time.time() - start, 1)


def run(model, set_path):
    items = json.loads(set_path.read_text())["items"]
    results = []
    with httpx.Client() as client:
        client.get(f"{BASE}/")  # the owner cookie for this machine
        for n, item in enumerate(items, 1):
            reply, seconds = ask(client, model, item["question"])
            right = any(plain(a) in plain(reply) for a in [item["answer"], *item.get("accept", [])])
            results.append({"id": item["id"], "right": right, "reply": reply, "expected": item["answer"],
                            "seconds": seconds})
            print(f"{n:>2}/{len(items)} {'right' if right else 'wrong':<5} {item['id']}: {reply[:90]}")
    score = sum(r["right"] for r in results)
    out = FORGE / "data" / "eval"
    out.mkdir(parents=True, exist_ok=True)
    name = f"{set_path.stem}-{model.replace(':', '_').replace('/', '_')}-{time.strftime('%Y%m%d-%H%M%S')}.json"
    (out / name).write_text(json.dumps({"model": model, "set": set_path.stem, "right": score,
                                        "of": len(results), "results": results}, indent=1, ensure_ascii=False))
    print(f"\n{model}: {score} of {len(results)} right (closed book) -> data/eval/{name}")


if __name__ == "__main__":
    if not sys.argv[1:]:
        sys.exit(__doc__)
    run(sys.argv[1], Path(sys.argv[2]) if sys.argv[2:] else FORGE / "catalog" / "eval" / "moddable.json")

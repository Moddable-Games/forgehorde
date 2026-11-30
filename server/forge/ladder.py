"""The steps towards a model on Moddable's own data, each done or not, with its evidence.
Shown on the Evals page above the Moddable set (GET /api/ladder)."""
from . import corpus, evals


def ladder():
    """Steps towards a model on Moddable's own data, each done or not, with evidence."""
    built = corpus.summary("moddable")["manifest"] if "moddable" in corpus.names() else None
    spec_ok = None
    try:
        spec_ok = not evals.check(evals.load("moddable"))
    except ValueError:
        pass
    scores = evals.latest_by_model("moddable")
    closed = [s for s in scores if not s.get("retrieval")]
    retrieval = [s for s in scores if s.get("retrieval")]
    best = lambda runs: max(runs, key=lambda r: r["right"]) if runs else None
    show = lambda r: f"best {r['right']} of {r['of']} ({r['model']})" if r else ""
    return [
        {"step": "Corpus gathered", "done": bool(built),
         "evidence": f"{built['documents']:,} documents, {built['chars'] / 1e6:.1f}\u00a0M characters" if built else "not built"},
        {"step": "Evaluation set checked", "done": bool(spec_ok),
         "evidence": f"{len(evals.load('moddable')['items'])} questions, every answer quoted from the corpus" if spec_ok else "set missing or failing its check"},
        {"step": "Closed-book baseline", "done": bool(closed), "evidence": show(best(closed)) or "no runs yet"},
        {"step": "Retrieval baseline", "done": bool(retrieval), "evidence": show(best(retrieval)) or "not built yet"},
        {"step": "Fine-tune (only if retrieval falls short)", "done": False, "evidence": "not started"},
        {"step": "Served from ForgeHorde", "done": False, "evidence": "not started"},
    ]

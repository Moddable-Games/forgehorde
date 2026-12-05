"""Saved conversations: one JSON file each in data/conversations.

A conversation keeps its model, system prompt and messages; each assistant
message keeps the model that wrote it and its stats, so switching model in
the middle of a chat stays visible.
"""
import json
import re
import time
import uuid

from .config import DATA

FOLDER = DATA / "conversations"


def _path(cid):
    if not re.fullmatch(r"[0-9a-z-]+", cid):
        raise ValueError("bad conversation id")
    return FOLDER / f"{cid}.json"


def new(model, system="", title=""):
    convo = {"id": time.strftime("%Y%m%d-") + uuid.uuid4().hex[:8], "title": title or "New chat", "model": model,
             "system": system, "created": time.strftime("%Y-%m-%d %H:%M"), "updated": time.time(), "messages": []}
    save(convo)
    return convo


def save(convo):
    convo["updated"] = time.time()
    _path(convo["id"]).write_text(json.dumps(convo, indent=1))


def get(cid):
    path = _path(cid)
    return json.loads(path.read_text()) if path.exists() else None


def delete(cid):
    _path(cid).unlink(missing_ok=True)


def listing():
    out = []
    for p in FOLDER.glob("*.json"):
        c = json.loads(p.read_text())
        out.append({"id": c["id"], "title": c["title"], "model": c["model"], "updated": c["updated"],
                    "messages": len(c["messages"])})
    return sorted(out, key=lambda c: c["updated"], reverse=True)


REPO_RULES = ("Answer from the numbered passages from the project's own files given with the question. "
              "Name the file you take each point from, like [2] tools/studio/cars.mjs. If the passages do not "
              "cover the question, say so plainly instead of guessing.")


def _with_passages(m):
    """A question asked of a corpus, as the model sees it: its passages first."""
    text = "\n\n".join(f"[{n}] {h['doc']}\n{h['text']}" for n, h in enumerate(m["context"], 1))
    return f"Passages from {m['corpus']}:\n\n{text}\n\nQuestion: {m['content']}"


def cast_brief():
    """The People page in words for a chat (a question asked with `cast`): each character's
    name, role, description, decided traits and rules, read fresh so edits show at once."""
    from . import cast
    lines = []
    for entry in cast.listing():
        d = cast.get(entry["id"])
        if not d:
            continue
        rules = d.get("rules") or {}
        said = [f"{d['name']} (id {d['id']}{', ' + d['role'] if d.get('role') else ''})", cast.prompt_words(d)]
        traits = d.get("traits") or {}
        for key, label in (("pronouns", "Pronouns"), ("personality", "Personality"), ("speech", "Way of speaking"),
                           ("origin", "From")):   # kept out of picture prompts, useful in words
            if traits.get(key) and not re.search(r"not decided|never shown", traits[key], re.I):
                said.append(f"{label}: {traits[key].rstrip('.')}.")
        if rules.get("neutral"):
            said.append("Never describe them with gendered words: they/them only.")
        kept = [m for m in d.get("media") or [] if m.get("status") == "kept"]
        if kept:
            said.append(f"Kept media: {len(kept)} ({', '.join(sorted({m['kind'] for m in kept}))}).")
        lines.append("- " + " ".join(said))
    if not lines:
        return ""
    return ("The project's characters (the People page in ForgeHorde). Keep to these descriptions and "
            "rules when writing about them or prompts for them:\n" + "\n".join(lines))


def prompt_messages(convo):
    """The messages a model sees: system prompt first, then the chat (roles and text only).
    A question asked of a corpus carries its passages, but only the latest one: earlier
    questions go as asked, so a long chat does not fill the context with old passages.
    A question asked with the cast puts the People page in the system prompt."""
    system = convo.get("system") or ""
    last = max((i for i, m in enumerate(convo["messages"]) if m["role"] == "user"), default=-1)
    if last >= 0 and convo["messages"][last].get("context"):
        system = (system + "\n\n" + REPO_RULES).strip()
    if last >= 0 and convo["messages"][last].get("cast"):
        system = (system + "\n\n" + cast_brief()).strip()
    msgs = [{"role": "system", "content": system}] if system else []
    return msgs + [{"role": m["role"], "content": _with_passages(m) if i == last and m.get("context") else m["content"]}
                   for i, m in enumerate(convo["messages"])]

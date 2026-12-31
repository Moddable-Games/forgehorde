"""Chat as the guide to ForgeHorde: a local model that answers how to do things and runs
the tools itself (Chat's "Uses ForgeHorde" switch, `tools: true` on POST /api/chat).

The model gets a short guide to the pages (GUIDE) and a few actions it can call through
Ollama's native tool calling (ACTIONS): find help in the docs and records, list the tools,
read one tool's inputs, queue a run (with a person from People, whose rules are checked),
look at a job, and read the People page. Each round streams the model's words; when it
asks for actions, they run with the caller's own scopes, their answers go back to it, and
it goes on, for at most ROUNDS rounds. Runs it may queue in one message: RUNS_MOST.

Only models whose Ollama capabilities include "tools" can do this (Qwen3.5 4B and 9B here).
"""
import json
import re

from . import backends, cast, designs, jobs, scripts, search, tools

ROUNDS = 8
RUNS_MOST = 3

# Pages by section, as the bar shows them (js/app.js SECTIONS): hash, name, what it is for.
PAGES = [
    ("Plan", "#chat", "Chat", "talk to a local model; with Uses ForgeHorde on, it runs tools"),
    ("Plan", "#compare", "Compare", "the same prompt to several models side by side"),
    ("Define", "#cast", "People", "characters: looks in words, rules (a hidden face, neutral), tags, Avoid list, voice, kept and rejected pictures and sounds"),
    ("Define", "#places", "Places", "locations, kept the same way as People"),
    ("Define", "#scripts", "Scripts", "stories in Markdown (comic issues, scenes, lore)"),
    ("Ideate", "#tools/<tool id>", "Tools", "every model wrapped as a form: image, audio, video, 3D, map tools; a run waits its turn on the queue"),
    ("Ideate", "#recipes", "Recipes", "saved chains of tools run on a batch of files, texts or people, with approval steps"),
    ("Edit", "#sprite", "Sprite", "pixel editor: layers, frames, motion and shape tweens, effects, GIF/WebP export"),
    ("Edit", "#audio", "Audio", "our own DAW: clips, notes, drum machine, LMMS both ways"),
    ("Edit", "#video", "Video", "timeline editor: clips, ISF effects, captions, render to MP4"),
    ("Edit", "#design", "Design", "Canva-like pages: text, pictures, vectors, PDF and print export"),
    ("Edit", "#scene", "Scene", "3D scenes from models and PBR maps"),
    ("Curate", "#gallery", "Gallery", "every result: keep, archive, file with a person or place, compare a collection"),
    ("Analyze", "#jobs", "Jobs", "the queue (heavy and light lanes), reviews waiting on the owner"),
    ("Analyze", "#evals", "Evals", "question sets scored per model"),
    ("Analyze", "#bench", "Bench", "coding tasks scored per model"),
    ("Analyze", "#corpus", "Corpus", "project files for answering from"),
    ("Govern", "#keys", "Keys", "agent keys and their scopes"),
    ("Govern", "#logs", "Logs", "calls and events"),
    ("Govern", "#docs", "Docs", "START, API, MCP, PLUGINS, Roadmap, Research"),
]

GUIDE = ("You are the guide inside ForgeHorde, a private studio on this Mac that runs open models as tools "
         "(pictures, sound, video, 3D) and keeps characters, places and stories. Answer how to do things in "
         "ForgeHorde and, when asked to make something, do it with the actions: find the right tool, read its "
         "inputs, then run it. Never invent a tool id, an input name or a choice value: read them first. Heavy "
         "runs take minutes and wait their turn; say so and give the job's link (#jobs). When a person from the "
         "People page is in the request, pass their id as person and use their prompt words, tags and Avoid "
         "list, with their must_say sentence word for word; their rules are checked. Speak of a neutral person as they/them. Keep answers short. Link pages as Markdown links to their address, such as [Gallery](#gallery) or [the job](#jobs/<id>).\n\n"
         "Pages by section:\n" + "\n".join(f"- {s}: {name} ({h}): {what}" for s, h, name, what in PAGES))


def _fn(name, description, props=None, required=()):
    return {"type": "function", "function": {"name": name, "description": description, "parameters": {
        "type": "object", "properties": props or {}, "required": list(required)}}}


ACTIONS = [
    _fn("find_help", "Search ForgeHorde's docs, tools, People, Places, scripts, jobs and saved records by words.",
        {"words": {"type": "string", "description": "a few words, such as: talking head voice"}}, ["words"]),
    _fn("list_tools", "Every tool: id, name, type, a one-line summary.",
        {"type": {"type": "string", "description": "optional: image, audio, video, 3d, map"}}),
    _fn("tool_inputs", "One tool's inputs: names, kinds, choices, defaults, limits, help. Read before run_tool.",
        {"tool_id": {"type": "string"}}, ["tool_id"]),
    _fn("run_tool", "Queue a run of a tool. Returns the job id; the result comes later (job_status).",
        {"tool_id": {"type": "string"},
         "inputs": {"type": "object", "description": "input name -> value, as tool_inputs lists them"},
         "collection": {"type": "string", "description": "optional Gallery collection to group the results"},
         "person": {"type": "string", "description": "optional People id the run draws (tools that take a person)"}},
        ["tool_id", "inputs"]),
    _fn("job_status", "A job's status (queued, running, done, failed), its result files and any error.",
        {"job_id": {"type": "string"}}, ["job_id"]),
    _fn("list_people", "Everyone on the People page: id, name, role, rules."),
    _fn("person", "One person: their words for a picture prompt, tags, Avoid list, rules, kept media.",
        {"person_id": {"type": "string"}}, ["person_id"]),
    _fn("list_scripts", "The Scripts page: stories, comic issues, scenes and lore (id, name, kind, words)."),
    _fn("script", "One script's text (Markdown), to work from its scenes, panels and lines.",
        {"script_id": {"type": "string"}}, ["script_id"]),
    _fn("list_designs", "The Design editor's designs (comic pages, posters, cards): id, name, pages."),
]

# A turn that ends announcing an action it never called ("I'll run that tool now.")
INTENT = re.compile(r"\b(I'll|I will|Let me|I'm going to|Now I)\b[^.!?\n]*[.!:]?\s*$", re.I)


def _short_tool(t):
    return {"id": t["id"], "name": t["name"], "type": t.get("category", ""), "summary": (t.get("summary") or "")[:200],
            "takes_person": bool(t.get("people"))}


def _inputs(t):
    out = {}
    for name, spec in (t.get("inputs") or {}).items():
        if spec.get("hidden"):
            continue
        keep = {k: spec[k] for k in ("type", "label", "default", "min", "max", "max_length", "help", "required") if k in spec}
        if spec.get("choices"):
            keep["choices"] = [c["value"] if isinstance(c, dict) else c for c in spec["choices"]]
        out[name] = keep
    return out


def _named(text):
    """The person on the People page the text names (their name, with or without a leading
    "The"; script words are left out, being too broad: "hooded"), or None."""
    low, best = f" {text.lower()} ", (0, None)   # the longest name found wins: "white knight" over "knight"
    for p in cast.listing():
        d = cast.get(p["id"]) or {}
        names = {d.get("name", "").lower(), d.get("name", "").lower().removeprefix("the ")}
        for n in names:
            if len(n) > 2 and len(n) > best[0] and re.search(rf"\b{re.escape(n)}\b", low):
                best = (len(n), d)
    return best[1]


def act(name, args, caller, budget):
    """Run one action for the caller; returns a JSON-able answer (errors as {"error"})."""
    try:
        if name == "find_help":
            words = str(args.get("words", ""))
            # tools first, ranked by how many of the words their name and summary hold (names count more)
            asked = [w for w in words.lower().replace(",", " ").split() if len(w) > 2]
            ranked = []
            for t in tools.listing():
                name, about = t["name"].lower(), f"{t.get('summary', '')} {t.get('pick', '')} {t['id']}".lower()
                score = sum(3 if w in name else 1 if w in about else 0 for w in asked)
                if score:
                    ranked.append((score, t))
            ranked.sort(key=lambda x: -x[0])
            found = [{"kind": "Tool", "title": t["name"], "where": f"#tools/{t['id']}", "tool_id": t["id"],
                      "snippet": (t.get("summary") or "")[:200]} for _, t in ranked[:4]]
            hits = search.search(words)["hits"]
            if not hits:   # every word must match: try the longer words one at a time
                for w in sorted(asked, key=len, reverse=True)[:3]:
                    hits += search.search(w)["hits"][:4]
            return found + [{"kind": h["kind"], "title": h["title"], "where": h["href"], "snippet": h["snippet"]}
                            for h in hits if h["kind"] != "Tool"][:8 - len(found)]
        if name == "list_tools":
            kind = str(args.get("type") or "").lower()
            return [_short_tool(t) for t in tools.listing() if not kind or t.get("category") == kind]
        if name == "tool_inputs":
            t = tools.get(str(args.get("tool_id")))
            if not t:
                return {"error": f"no tool {args.get('tool_id')}; list_tools gives the ids"}
            return {"id": t["id"], "name": t["name"], "summary": t.get("summary"), "heavy": t.get("heavy", True),
                    "takes_person": bool(t.get("people")), "inputs": _inputs(t)}
        if name == "run_tool":
            t = tools.get(str(args.get("tool_id")))
            named = _named(budget.get("question", "")) if t and t.get("people") and not args.get("person") else None
            if named:
                return {"error": f"the request names {named['name']} from the People page (id {named['id']}): call "
                                 f"person with that id, put their prompt words in the prompt, and run again with person set"}
            if "run-tools" not in caller.scopes:
                return {"error": "this key may not run tools (run-tools scope)"}
            if budget["runs"] >= RUNS_MOST:
                return {"error": f"at most {RUNS_MOST} runs from one message: ask the person before queueing more"}
            inputs = args.get("inputs") or {}
            if isinstance(inputs, str):
                inputs = json.loads(inputs)
            job = tools.submit(str(args.get("tool_id")), inputs, caller.name, args.get("collection") or "Chat runs",
                               None, "normal", args.get("person") or None)
            budget["runs"] += 1
            return {"job_id": job["id"], "status": job["status"], "lane": job.get("lane"), "link": f"#jobs/{job['id']}"}
        if name == "job_status":
            job = jobs.get(str(args.get("job_id")))
            if not job:
                return {"error": "no such job"}
            out = {"id": job["id"], "status": job["status"], "tool": (job.get("params") or {}).get("tool")}
            if job.get("error"):
                out["error"] = str(job["error"])[:400]
            if job["status"] == "done":
                folder = jobs.OUTPUTS / job["id"]
                out["files"] = sorted(f"job:{job['id']}/{f.name}" for f in folder.glob("*")
                                      if f.is_file() and not f.name.endswith(".provenance.json"))[:12] if folder.is_dir() else []
                out["see"] = f"#gallery/all/{job['id']}"
            return out
        if name == "list_people":
            return [{"id": p["id"], "name": p["name"], "role": p.get("role", ""), "rules": p.get("rules")} for p in cast.listing()]
        if name == "person":
            d = cast.get(str(args.get("person_id")))
            if not d:
                return {"error": "no such person; list_people gives the ids"}
            kept = [{"kind": m["kind"], "label": m.get("label", ""), "src": m["src"]} for m in d.get("media") or [] if m["status"] == "kept"]
            rules = d.get("rules") or {}
            out = {"id": d["id"], "name": d["name"], "prompt": cast.prompt_words(d), "tags": d.get("tags", ""),
                   "avoid": d.get("avoid", ""), "rules": rules, "kept": kept[:20], "page": f"#cast/{d['id']}"}
            if rules.get("hide_face"):
                out["must_say"] = " ".join(w.rstrip(".") + "." for w in cast._rule_words(d))
            if rules.get("neutral"):
                out["never_say"] = "gendered words or tags (he, she, man, woman, 1boy, 1girl...): they/them only"
            return out
        if name == "list_scripts":
            return scripts.listing()[:40]
        if name == "script":
            d = scripts.get(str(args.get("script_id")))
            if not d:
                return {"error": "no such script; list_scripts gives the ids"}
            text = d.get("text", "")
            return {"id": d["id"], "name": d["name"], "kind": d.get("kind"), "page": f"#scripts/{d['id']}",
                    "text": text[:12000], "cut": len(text) > 12000}
        if name == "list_designs":
            return [{"id": d["id"], "name": d["name"], "pages": [pg.get("name") for pg in d["pages"]], "page": f"#design/{d['id']}"}
                    for d in designs.listing()[:40]]
        return {"error": f"no action {name}"}
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as e:
        return {"error": str(e)}


async def capable(model_id):
    """True when the model can call tools (an Ollama model whose capabilities include "tools")."""
    backend, name = backends.split(model_id)
    return backend.NAME == "ollama" and "tools" in await backend.capabilities(name)


async def converse(model_id, messages, options, think, caller):
    """The model answers, calling actions as it needs them. Yields the usual pieces ({"delta"},
    {"thinking"}, {"done"}) plus {"step": {name, args, result}} after each action, so the page
    shows what was done. The steps' messages are only for this answer: later questions send
    the chat as text, as every chat does."""
    backend, name = backends.split(model_id)
    talk = [dict(m) for m in messages]
    if talk and talk[0]["role"] == "system":
        talk[0]["content"] = GUIDE + "\n\n" + talk[0]["content"]
    else:
        talk.insert(0, {"role": "system", "content": GUIDE})
    question = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
    budget, totals = {"runs": 0, "question": question}, {"tokens": 0, "prompt_tokens": 0, "seconds": 0.0}
    for round_ in range(ROUNDS):
        said, calls, stats = "", [], {}
        async for piece in backend.chat(name, talk, options, think, tools=ACTIONS):
            if "tool_calls" in piece:
                calls += piece["tool_calls"]
            elif "done" in piece:
                stats = piece["done"]
            else:
                said += piece.get("delta", "")
                yield piece
        for key in totals:
            totals[key] += stats.get(key) or 0
        if not calls:
            # small models often stop on "I'll run it now" without the call: nudge once
            if not budget.get("nudged") and round_ < ROUNDS - 1 and INTENT.search(said[-200:]):
                budget["nudged"] = True
                talk += [{"role": "assistant", "content": said}, {"role": "user", "content": "Go on: do it now with the actions."}]
                yield {"delta": "\n\n"}
                continue
            break
        if said.strip():
            yield {"delta": "\n\n"}   # words said before acting stand apart from what follows
        talk.append({"role": "assistant", "content": said, "tool_calls": calls})
        for call in calls:
            fn = call.get("function") or {}
            args = fn.get("arguments") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except ValueError:
                    args = {}
            result = act(fn.get("name", ""), args, caller, budget)
            yield {"step": {"name": fn.get("name", ""), "args": args, "result": result}}
            talk.append({"role": "tool", "tool_name": fn.get("name", ""), "content": json.dumps(result)[:6000]})
        if round_ == ROUNDS - 1:
            yield {"delta": "\n\n(Stopped after the most steps one message may take: ask again to go on.)"}
    gen = totals["seconds"]
    yield {"done": {**totals, "seconds": round(gen, 2), "load_seconds": 0, "rounds": round_ + 1,
                    "tokens_per_s": stats.get("tokens_per_s")}}

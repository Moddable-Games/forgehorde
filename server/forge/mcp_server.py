"""ForgeHorde as an MCP server (streamable HTTP at /mcp), for any agent with a key.

Same keys, scopes and audit log as the REST API: the ASGI guard below reads
the Bearer key before MCP sees the request, and each tool checks its scope.
Documented in docs/MCP.md.
"""
import asyncio
import base64
import functools
import json
import time

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import audit, backends, bench, brands, cast, comic_script, scripts, locations, conversations, design_film, design_layers, design_trace, design_out, design_psd, design_render, designs, events, films, fonts, jobs, lmms, recipes, songs, sprites, tools, uploads
from . import bake as bake_fx
from .auth import current, identify
from . import codemode, mcp_skills, mcp_tasks
from .config import VERSION

server = MCPServer(
    name="forge",
    extensions=[mcp_skills.Skills(), mcp_tasks.Tasks()],
    version=VERSION,
    instructions=("ForgeHorde runs local AI models on Mark's machine. Use list_models then chat to talk to a local "
                  "LLM; list_tools then run_tool to start a tool job (voices, image cut-outs, and more as they are added; "
                  "upload_image first for a tool that takes an image), "
                  "then get_job until it is done and read_output for its files. Heavy jobs run one at a time. "
                  "Studio's editors keep documents a person edits in the browser at the same time: sprites (pixel art), "
                  "songs (Audio editor) and films (Video editor). list_documents, get_document, then save_document with "
                  "the rev you read; the editor open in the browser follows the save. Schemas: docs/API.md. "
                  "ForgeHorde serves skills (how to run jobs, which models suit published work, covered-face facesets): "
                  "list_skills, then read_skill for the one that fits, before your first run_tool."),
)


def _need(scope):
    c = current.get()
    if c and not scope:
        return c   # open to every valid key
    if not c or scope not in c.scopes:
        raise PermissionError(f"this key lacks the '{scope}' scope")
    return c


def _logged(name, scope):
    """Scope check plus one audit line per tool call."""
    def wrap(fn):
        @functools.wraps(fn)   # keeps the signature MCP reads for the tool's schema
        async def inner(*args, **kwargs):
            started = time.time()
            c = current.get()
            try:
                _need(scope)
                result = await fn(*args, **kwargs)
                audit.record(c.name if c else "?", "mcp", name, 200, (time.time() - started) * 1000)
                return result
            except Exception as e:
                audit.record(c.name if c else "?", "mcp", name, 403 if isinstance(e, PermissionError) else 500,
                             (time.time() - started) * 1000, detail=str(e)[:200])
                if not isinstance(e, PermissionError):
                    events.record("error", "mcp", f"{name} failed for {c.name if c else '?'}: {e}")
                raise ToolError(str(e)) from e   # the agent sees the reason, not a bare failure
        return inner
    return wrap


@server.tool()
@_logged("list_models", "chat")
async def list_models() -> list[dict]:
    """Local models available to chat with (ids like ollama:qwen3.5:9b or mlx:<repo>), with size and quantisation."""
    return await backends.all_models()


@server.tool()
@_logged("chat", "chat")
async def chat(model: str, message: str, system: str = "", conversation_id: str = "",
               temperature: float = 0.7, think: bool = False, cast: bool = False) -> dict:
    """Send one message to a local model and get the whole answer. Pass conversation_id to continue a saved
    conversation (the answer returns it); leave it empty to start a new saved one. cast: the characters on
    the People page (looks, rules, pronouns) go in the system prompt with this message."""
    convo = conversations.get(conversation_id) if conversation_id else None
    if conversation_id and not convo:
        raise ValueError("no such conversation")
    if not convo:
        convo = conversations.new(model, system, message[:60])
    elif system:
        convo["system"] = system
    convo["model"] = model
    convo["messages"].append({"role": "user", "content": message, "at": time.strftime("%H:%M"), **({"cast": True} if cast else {})})
    answer = {"content": "", "thinking": "", "stats": {}}
    async for piece in backends.chat(model, conversations.prompt_messages(convo), {"temperature": temperature}, think):
        backends.absorb(answer, piece)
    convo["messages"].append({"role": "assistant", **answer, "model": model, "at": time.strftime("%H:%M")})
    conversations.save(convo)
    return {"conversation_id": convo["id"], "answer": answer["content"], "stats": answer["stats"]}


@server.tool()
@_logged("list_skills", "")
async def list_skills() -> list[dict]:
    """ForgeHorde's skills: name, description and the skill:// address of each file. The same as the
    io.modelcontextprotocol/skills extension, for clients without it. read_skill gives a file's text."""
    return [{"name": s.name, "description": s.frontmatter["description"],
             "files": [s.uri(rel) for rel in s.files]} for s in mcp_skills.SKILLS.values()]


@server.tool()
@_logged("read_skill", "")
async def read_skill(uri: str) -> str:
    """One skill file's text, by its skill:// address from list_skills (start with SKILL.md;
    supporting files are named relative to it)."""
    skill, rel = mcp_skills.find(uri)
    return skill.files[rel]


@server.tool()
@_logged("search", "read-outputs")
async def search(code: str) -> dict:
    """Code Mode: find tools, functions and skills by running JavaScript against `catalog`
    ({tools: [{id, name, group, category, summary, heavy, inputs, outputs, model_name, licence}],
    functions: [{name, description, parameters}], skills: [{name, description, uri}]}) and returning
    only what you need. Example: return catalog.tools.filter(t => t.category === "image").map(t => ({id: t.id, inputs: Object.keys(t.inputs)}))
    Runs in a sandbox (no network or files). Returns {ok, value, error, logs}."""
    return await codemode.run_script(server, current.get(), "search", code, wall_s=codemode.SEARCH_WALL_S)


EXECUTE_DOC = ("""Code Mode: run one JavaScript script that chains ForgeHorde tools, instead of many tool calls.
    Intermediate results stay on this machine; only what the script returns (and console.log lines)
    comes back. The script is the body of an async function, with:

    """ + codemode.API + """

    Example: const face = await forge.run("faceset", {character: "job:<id>/sheet.png", covered: "both", model: "flux2-klein-4b"},
    {collection: "Cast", label: "Guard faceset"}); return {checks: face.result.data, job: face.job}

    The script runs as a job in the script lane (one at a time), with your key's scopes; it is never
    run twice. If it finishes within wait_s seconds you get {job, ok, value, error, logs, jobs};
    otherwise you get the job: poll get_job (or collect it as an MCP task). Group its tool jobs with
    collection; label names the script in the queue.""")


@server.tool(description=EXECUTE_DOC)
@_logged("execute", "run-tools")
async def execute(code: str, collection: str = "", label: str = "", wait_s: int = 20) -> dict:
    c = current.get()
    job = jobs.submit("code-mode", {"code": code, "scopes": sorted(c.scopes), "collection": collection or None,
                                    "label": label or "Code Mode script", "tool": "code-mode"},
                      c.name, lane="script")
    deadline = time.time() + max(0, min(wait_s, 60))
    while time.time() < deadline:
        await asyncio.sleep(0.25)
        done = jobs.get(job["id"])
        if done and done["status"] in ("done", "failed", "cancelled"):
            r = done.get("result") or {}
            return {"job": done["id"], "ok": done["status"] == "done", "value": r.get("value"),
                    "error": r.get("error") or done.get("error"), "logs": r.get("logs", []), "jobs": r.get("jobs", [])}
    now = jobs.get(job["id"])   # still running: a short note, not the whole job (the script is the agent's own text)
    return {"id": now["id"], "status": now["status"], "lane": "script", "jobs": now["params"].get("children", []),
            "next": "get_job(id) (or tasks/get) until done; the result holds {ok, value, error, logs, jobs}"}


@server.tool()
@_logged("list_tools", "run-tools")
async def list_tools() -> list[dict]:
    """Tools ForgeHorde can run, with their inputs (types, defaults, allowed choices) and outputs."""
    return tools.listing()


@server.tool()
@_logged("run_tool", "run-tools")
async def run_tool(tool_id: str, inputs_json: str = "{}", collection: str = "", label: str = "",
                   priority: str = "normal", person: str = "") -> dict:
    """Queue a tool job. inputs_json is a JSON object of the tool's inputs (see list_tools). collection groups
    runs on the Gallery page (a trial or a batch) and label names this run in it (for example the prompt's
    short name). priority: urgent (before everything else), normal, or overnight (only inside the overnight
    window, 23:00-07:00 by default, and only when nothing else waits; use it for big batches). person: a cast id
    (list_cast) when the run draws that character (tools whose list_tools entry has people: true); the run is
    refused when the inputs break their rules (gendered words for a neutral character, a hidden face not
    guarded in the prompt or Avoid list). get_character's prompt, tags and avoid keep them. Returns the job;
    poll get_job until status is done or failed."""
    return tools.submit(tool_id, json.loads(inputs_json), current.get().name, collection or None, label or None,
                        priority or "normal", person or None)


@server.tool()
@_logged("list_cast", "read-outputs")
async def list_cast() -> list[dict]:
    """Every character in the cast (Define's People page): id, name, role, rules, portrait, media counts."""
    return cast.listing()


@server.tool()
@_logged("get_character", "read-outputs")
async def get_character(character_id: str) -> dict:
    """One character: description, traits (gender, age, height, hair, outfit...; "not decided" or
    "never shown" means leave it out), rules (hide_face: the face is never shown; neutral: never
    gendered words or tags), tags and avoid (for the Redraw tool), script words, voice, and media
    (pictures, sounds, videos) with their status: only kept items are to be used. "prompt" is the
    character in words for a picture prompt, rules included."""
    d = cast.get(character_id)
    if not d:
        raise ValueError("no such character")
    return d | {"prompt": cast.prompt_words(d)}


@server.tool()
@_logged("character_reference", "read-outputs")
async def character_reference(character_id: str, pose: str = "") -> dict:
    """The kept picture to pass as a tool's reference for this character: the kept pose asked for
    (a pose label such as back, sit-stool, leap) if there is one, else their main reference.
    Its src goes straight into an image input. {picture: null} when nothing is kept yet."""
    return {"picture": cast.best(character_id, pose or None)}


@server.tool()
@_logged("add_to_cast", "run-tools")
async def add_to_cast(character_id: str, media_json: str) -> dict:
    """Add media to a character for review: a JSON list of {src, type (image, audio, video), kind
    (image: reference, pose, game, faceset, scene; audio: voice, line, theme, effect; video:
    motion, clip), label (a pose's name), tags, note}. They wait until kept on the People page."""
    return cast.add_media(character_id, json.loads(media_json), current.get().name)


@server.tool()
@_logged("list_places", "read-outputs")
async def list_places() -> list[dict]:
    """Every place (Define's Places page: buildings, streets, rooms, landmarks): id, name, role, portrait, media counts."""
    return locations.listing()


@server.tool()
@_logged("get_place", "read-outputs")
async def get_place(place_id: str) -> dict:
    """One place: description, traits (kind, map, position, game piece, size, style, signs,
    lighting, neighbours, rooms, people, music...), tags and avoid, script words, and media
    (front: the game's picture; location: where it stands on its map; photo, scene, interior,
    music...) with their status: only kept items are to be used. "prompt" is the place in words
    for a picture prompt."""
    d = locations.get(place_id)
    if not d:
        raise ValueError("no such place")
    return d | {"prompt": locations.prompt_words(d)}


@server.tool()
@_logged("place_reference", "read-outputs")
async def place_reference(place_id: str, kind: str = "") -> dict:
    """The kept picture to pass as a tool's reference for this place: the first kept picture of
    the kind asked (front, photo, scene, location) if there is one, else its main picture.
    {picture: null} when nothing is kept yet."""
    kinds = [kind] + [k for k in locations.BOOK.face_kinds if k != kind] if kind else None
    return {"picture": locations.best(place_id, None, kinds)}


@server.tool()
@_logged("add_to_places", "run-tools")
async def add_to_places(place_id: str, media_json: str) -> dict:
    """Add media to a place for review: a JSON list of {src, type (image, audio, video), kind
    (image: front, location, photo, scene, interior, map; audio: music, ambience, effect; video:
    flythrough, clip), label, tags, note}. They wait until kept on the Places page."""
    return locations.add_media(place_id, json.loads(media_json), current.get().name)


@server.tool()
@_logged("queue", "read-outputs")
async def queue() -> dict:
    """The job queue: each lane (heavy: big models, light: small checks), whether it is paused, the running
    job, and the waiting jobs in the order they will run, with estimated start and run times in seconds
    (an overnight job outside the overnight window is marked held). overnight: the window, whether it
    is open, and the last morning summary of what ran and what failed."""
    return jobs.queue() | {"overnight": jobs.overnight()}


@server.tool()
@_logged("list_recipes", "read-outputs")
async def list_recipes() -> list[dict]:
    """Recipes: saved chains of tools for a batch, with their steps and what each item needs
    (needs: file kind, text, person)."""
    return recipes.listing()


@server.tool()
@_logged("save_recipe", "run-tools")
async def save_recipe(recipe_json: str) -> dict:
    """Create (no "id") or replace a saved recipe: {name, description, steps: [{tool, name, inputs, takes:
    {file input: "item" | "step.1" | "step.1:<file>" | "person.picture" | "person.voice"}, result, approve,
    person_media, hidden_face}]}. {text} in a text input is the item's text, {words} the person's description."""
    return recipes.save(json.loads(recipe_json), current.get().name)


@server.tool()
@_logged("run_recipe", "run-tools")
async def run_recipe(recipe_id: str, items_json: str, collection: str = "", priority: str = "normal") -> dict:
    """Run a recipe on a batch: items_json is a list of {label?, file?, text?, person?}. Each step is an
    ordinary job in the queue. Steps marked approve wait for the owner (#recipes/run/<id>). Returns the run."""
    return await asyncio.to_thread(recipes.start, recipe_id, json.loads(items_json), current.get().name, collection or None, priority)


@server.tool()
@_logged("recipe_run", "read-outputs")
async def recipe_run(run_id: str = "") -> dict | list:
    """One recipe run with every item's state per step, its jobs and files; without an id, all runs."""
    if not run_id:
        return recipes.runs()
    run = recipes.run_get(run_id)
    if not run:
        raise ValueError("no such run")
    return run


@server.tool()
@_logged("steer_job", "run-tools")
async def steer_job(job_id: str, priority: str = "", move: str = "") -> dict:
    """Change a waiting job's place: priority urgent, normal or overnight; move top, bottom, up or down
    (within its priority)."""
    who = current.get().name
    if priority and not jobs.set_priority(job_id, priority, who):
        raise ValueError("only a waiting job's priority changes: urgent, normal or overnight")
    if move and not jobs.move(job_id, move, who):
        raise ValueError("only a waiting job moves: top, bottom, up or down")
    return jobs.get(job_id)


@server.tool()
@_logged("cancel_jobs", "run-tools")
async def cancel_jobs(job_id: str = "", collection: str = "", label_prefix: str = "") -> dict:
    """Cancel one job (waiting or running), or every waiting job in a collection or whose label starts
    with label_prefix."""
    who = current.get().name
    if job_id:
        if not jobs.cancel(job_id, who):
            raise ValueError("only waiting or running jobs can be cancelled")
        return {"cancelled": [job_id]}
    return {"cancelled": jobs.cancel_many(who, collection or None, label_prefix or None)}


@server.tool()
@_logged("upload_image", "run-tools")
async def upload_image(data_base64: str) -> dict:
    """Upload an image (PNG, JPEG, WebP or GIF, base64, up to 25 MB) for a tool's image input. Returns {id}:
    pass the id as that input's value in run_tool. A file another job made can be passed instead as
    "job:<job id>/<file>" without uploading."""
    return uploads.save(base64.b64decode(data_base64, validate=True))


@server.tool()
@_logged("get_job", "read-outputs")
async def get_job(job_id: str) -> dict:
    """A job's status, log and result (files are read with read_output)."""
    job = jobs.get(job_id)
    if not job:
        raise ValueError("no such job")
    return job


@server.tool()
@_logged("read_output", "read-outputs")
async def read_output(job_id: str, name: str) -> dict:
    """A job's output file: text files come back as text; other files as their local path and the URL to fetch
    them from the REST API with the same key."""
    if "/" in name or name.startswith("."):
        raise ValueError("bad name")
    path = jobs.OUTPUTS / job_id / name
    if not path.is_file():
        raise ValueError("no such file")
    if path.suffix in (".txt", ".json", ".md", ".py", ".csv"):
        return {"name": name, "text": path.read_text()[:200_000]}
    return {"name": name, "path": str(path), "bytes": path.stat().st_size, "url": f"/api/outputs/{job_id}/{name}"}


@server.tool()
@_logged("list_conversations", "read-outputs")
async def list_conversations() -> list[dict]:
    """Saved conversations, newest first."""
    return conversations.listing()


@server.tool()
@_logged("bench_tasks", "read-outputs")
async def bench_tasks() -> list[dict]:
    """Coding bench tasks (prompt and tests) that run_bench can give to several models."""
    return bench.public()


@server.tool()
@_logged("run_bench", "run-tools")
async def run_bench(task: str, models: list[str], run_tests: bool = True) -> dict:
    """Queue a coding bench run: the task to each model in turn, then its tests on each answer. task "all" runs
    every task and returns a scoreboard (passed, tok/s, time per model) in the job's result."""
    return bench.submit(task, models, current.get().name, run_tests)


codemode.install(server)


def app():
    """The MCP ASGI app behind a key check (no key, or a bad one: 401 before MCP runs)."""
    inner = server.streamable_http_app(streamable_http_path="/mcp", stateless_http=True, json_response=True)

    async def guarded(scope, receive, send):
        if scope["type"] != "http":
            return await inner(scope, receive, send)
        headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
        cookies = {}
        for part in headers.get("cookie", "").split(";"):
            if "=" in part:
                k, v = part.strip().split("=", 1)
                cookies[k] = v
        c = identify(headers, cookies, (scope.get("client") or ("", 0))[0])
        if not c:
            audit.record("anonymous", "mcp", "connect", 401, 0)
            body = b'{"error": "send Authorization: Bearer <forge key>"}'
            await send({"type": "http.response.start", "status": 401,
                        "headers": [(b"content-type", b"application/json")]})
            await send({"type": "http.response.body", "body": body})
            return
        c.via = "mcp"
        current.set(c)
        await inner(scope, receive, send)

    return guarded, inner


# ---- Studio documents: the same sprites, songs and films the editors open ----------

STORES = {"sprite": sprites, "song": songs, "film": films, "design": designs, "character": cast}


def _store(kind):
    if kind not in STORES:
        raise ValueError("kind is sprite, song, film, design or character")
    return STORES[kind]


@server.tool()
@_logged("list_documents", "read-outputs")
async def list_documents(kind: str) -> list[dict]:
    """Studio documents of one kind ("sprite", "song", "film" or "design"), newest first, without their contents."""
    return _store(kind).listing()


@server.tool()
@_logged("get_document", "read-outputs")
async def get_document(kind: str, doc_id: str) -> dict:
    """One sprite, song, film or design with everything in it (schemas in docs/API.md). Sprite cels are PNG data URLs."""
    d = _store(kind).get(doc_id)
    if not d:
        raise ValueError(f"no such {kind}")
    return d


@server.tool()
@_logged("save_document", "run-tools")
async def save_document(kind: str, document_json: str, base_rev: int = -1) -> dict:
    """Create (no "id") or replace a sprite, song, film or design (a design may carry "description", "set" and "tags"; its effect layers are baked before this returns, as the editor's Save does). base_rev is the rev you read (from get_document); a
    save based on an older rev than stored is refused, so a person's edits in the open editor are never
    overwritten unseen: read again and redo the change. -1 overwrites. Returns the saved document's id and rev."""
    store = _store(kind)
    doc = json.loads(document_json)
    old = store.get(doc["id"]) if doc.get("id") else None
    try:
        out = store.save(doc, current.get().name, None if base_rev < 0 else base_rev)
    except store.Conflict as e:
        raise ValueError(f"changed since you read it: now rev {e.stored.get('rev')} by {e.stored.get('by')}") from e
    answer = {"id": out["id"], "rev": out["rev"], "name": out["name"]}
    if kind == "design" and bake_fx.stale(out, old):
        # effect layers are drawn in WebGL: baked here as the editor does on Save (bake.py)
        done = await asyncio.to_thread(bake_fx.bake, out["id"])
        answer |= {"rev": done["rev"], "baked": done["baked"]}
    return answer


@server.tool()
@_logged("render_document", "run-tools")
async def render_document(kind: str, doc_id: str) -> dict:
    """A sprite, song or film rendered as its editor's Gallery button does, into the Gallery
    (made in a headless browser with the editor's own code): a sprite's animation as a GIF
    (one frame: a PNG), a song's mix as WAV and MP3, a film as WebM and MP4 (drawn frame by
    frame; checked afterwards: frame count, black stretches, silence, loudness, in "checks";
    caption tracks also as SRT and VTT). Returns {job, files, checks}. Designs: export_design."""
    if kind not in ("sprite", "song", "film"):
        raise ValueError("kind is sprite, song or film")
    doc = _store(kind).get(doc_id)
    if not doc:
        raise ValueError(f"no such {kind}")
    return await asyncio.to_thread(bake_fx.render, kind, doc_id, None, bake_fx.seconds(kind, doc))


@server.tool()
@_logged("film_frames", "run-tools")
async def film_frames(film_id: str, times: list[float] | None = None, count: int = 12) -> dict:
    """Look at a film without rendering it: frames at `times` (seconds), or `count` spread
    evenly over it, drawn exactly as the render draws them, as PNGs plus a contact sheet (a
    grid of every frame with its time) in the Gallery. Returns {job, files}; read a picture
    with the Gallery tools. Use it to check a cut, a title or a transition before rendering."""
    doc = films.get(film_id)
    if not doc:
        raise ValueError("no such film")
    return await asyncio.to_thread(bake_fx.frames, film_id, films.frame_times(doc, times, count))


@server.tool()
@_logged("design_presets", "read-outputs")
async def design_presets() -> dict:
    """Page sizes for new designs (screen sizes in pixels, print sizes in points with bleed), the export
    formats, and the fonts on this machine by PostScript name (a text layer's "font")."""
    return designs.presets() | {"formats": {k: v[0] for k, v in design_out.FORMATS.items()},
                                "fonts": [f["ps"] for f in fonts.listing()]}


@server.tool()
@_logged("export_design", "run-tools")
async def export_design(design_id: str, format: str = "png", page: str = "", scale: float = 0, dpi: float = 0,
                        all_pages: bool = False) -> dict:
    """A design exported and kept in the Gallery (collection: the design's set, else Designs; titled, described and tagged from the design). format: png, jpeg, webp, pdf (screen
    colours), print (PDF/X-4 in CMYK with bleed and crop marks), svg or psd (layers kept). page: id or index,
    default the first. Returns {job, files, notes}; notes say what will differ (text as pictures in a PSD,
    effects as SVG filters)."""
    doc = designs.get(design_id)
    if not doc:
        raise ValueError("no such design")
    return await asyncio.to_thread(design_out.keep, doc, format, current.get().name, page, scale or None, dpi or None,
                                   True, all_pages)


@server.tool()
@_logged("script_pages", "run-tools")
async def script_pages(script_id: str = "", design_id: str = "") -> dict:
    """Comic scripts and their pages. script_id alone: its pages as a new design, every line lettered.
    design_id: bring the design and its script together both ways, line by line (add script_id to link a design
    that has no script yet). Returns notes on every change; a line changed in both places is left alone."""
    who = current.get().name
    if design_id:
        return await asyncio.to_thread(comic_script.sync, design_id, who, script_id or None)
    script = scripts.get(script_id)
    if not script:
        raise ValueError("no such script")
    return await asyncio.to_thread(comic_script.build, script, who)


@server.tool()
@_logged("animate_design", "run-tools")
async def animate_design(design_id: str, page: str = "", seconds: float = 6) -> dict:
    """A design's page as a new film, one clip per layer standing where it does in the design, to animate:
    change the clips' from, to, path and ease (get_document and save_document, kind film), then
    render_document. "gif" on the film (a width in pixels, films up to 30 s) adds a GIF. Returns the film."""
    return await asyncio.to_thread(design_film.make, design_id, current.get().name, page, seconds)


@server.tool()
@_logged("check_design", "read-outputs")
async def check_design(design_id: str) -> list[dict]:
    """What may go wrong when a design is printed or posted: pictures below 300 dpi on print pages, stretched
    pictures on screen pages, missing fonts or fonts that may not be embedded, effects drawn as pictures."""
    doc = designs.get(design_id)
    if not doc:
        raise ValueError("no such design")
    return await asyncio.to_thread(design_render.check, doc)


@server.tool()
@_logged("design_from_layers", "run-tools")
async def design_from_layers(job_id: str) -> dict:
    """A finished "Picture to layers" job (run_tool design-layers on a picture) as a new design: background
    and subject as picture layers, each paragraph as editable text with its font, size, colour and glow
    matched. Returns {id, rev, notes} (notes: the font chosen per paragraph and how well its letters match)."""
    doc, notes = await asyncio.to_thread(design_layers.from_job, job_id, current.get().name)
    return {"id": doc["id"], "rev": doc["rev"], "notes": notes}


@server.tool()
@_logged("trace_design_layer", "run-tools")
async def trace_design_layer(design_id: str, layer: str, page: str = "", detail: str = "medium") -> dict:
    """A picture layer of a design traced into a vector layer (sharp at any size, real paths in SVG and print),
    put just above it; the picture is hidden, not removed. layer: its name or index (0 = bottom); page: id or
    index, default the first; detail: low, medium or high. Best for flat-colour art (logos, icons, flat
    illustration); photos make thousands of shapes. Returns {id, rev, shapes}."""
    doc = designs.get(design_id)
    if not doc:
        raise ValueError("no such design")
    pg = designs.page_of(doc, page or 0)
    layers = pg["layers"]
    idx = int(layer) if layer.isdigit() else next((k for k, l in enumerate(layers) if l.get("name") == layer), None)
    if idx is None or not 0 <= idx < len(layers):
        raise ValueError(f"no layer {layer!r} on that page")
    vector, shapes = await asyncio.to_thread(design_trace.trace, layers[idx], detail)
    layers[idx]["hidden"] = True
    layers.insert(idx + 1, vector)
    out = designs.save(doc, current.get().name, doc.get("rev"))
    return {"id": out["id"], "rev": out["rev"], "shapes": shapes}


@server.tool()
@_logged("list_design_templates", "read-outputs")
async def list_design_templates() -> list[dict]:
    """Templates for new designs: starters (social card, square post, story, A3 poster, A5 flyer) and designs
    saved as templates. Their layers carry roles, so a brand kit restyles them. Returns [{id, name, about, pages}]."""
    return brands.templates()


@server.tool()
@_logged("design_from_template", "run-tools")
async def design_from_template(template: str, brand: str = "", name: str = "") -> dict:
    """A new design from a template id (list_design_templates), in a brand kit's fonts, colours and logo when
    `brand` (a kit id, list_brand_kits) is given. Edit its words after with get/save on the design. Returns
    {id, rev, notes}."""
    doc, notes = await asyncio.to_thread(brands.from_template, template, current.get().name, brand or None, name or None)
    return {"id": doc["id"], "rev": doc["rev"], "notes": notes}


@server.tool()
@_logged("list_brand_kits", "read-outputs")
async def list_brand_kits() -> list[dict]:
    """Brand kits: {id, name, colours {primary, secondary, accent, background, text}, extra, heading_font,
    body_font, logos (picture refs)}."""
    return brands.listing()


@server.tool()
@_logged("save_brand_kit", "run-tools")
async def save_brand_kit(kit: dict) -> dict:
    """Create (no id) or replace a brand kit. kit: {name, colours: {primary, secondary, accent, background,
    text} as #rrggbb, extra: [#rrggbb], heading_font, body_font (PostScript names, see design_presets),
    logos: [job:<job>/<file> or upload:<id>]}. Returns the saved kit."""
    return brands.save(kit, current.get().name)


@server.tool()
@_logged("apply_brand_kit", "run-tools")
async def apply_brand_kit(design_id: str, brand: str) -> dict:
    """A saved design restyled with a brand kit: fonts (heading/body by role, or the largest text as heading),
    role colours, the logo slot. Saved over the design (undo by saving its old copy). Returns {id, rev, notes}."""
    doc = designs.get(design_id)
    kit = brands.get(brand)
    if not doc or not kit:
        raise ValueError("no such design or brand kit")
    new, notes = await asyncio.to_thread(brands.apply, doc, kit)
    out = designs.save(new, current.get().name, doc.get("rev"))
    return {"id": out["id"], "rev": out["rev"], "notes": notes}


@server.tool()
@_logged("import_psd", "run-tools")
async def import_psd(path: str, name: str = "") -> dict:
    """A Photoshop file on this machine (under ~/Documents, ~/Desktop, ~/Downloads or /Applications/MAMP/htdocs)
    as a new design: layers, groups, opacity and blend modes kept; text editable when its font is installed.
    Returns {id, rev, warnings}."""
    from pathlib import Path
    p = Path(path).expanduser().resolve()
    allowed = [Path.home() / "Documents", Path.home() / "Desktop", Path.home() / "Downloads", Path("/Applications/MAMP/htdocs")]
    if p.suffix.lower() != ".psd" or not any(p.is_relative_to(a.resolve()) for a in allowed if a.exists()):
        raise ValueError("a .psd file under ~/Documents, ~/Desktop, ~/Downloads or /Applications/MAMP/htdocs")
    doc, warnings = await asyncio.to_thread(design_psd.import_psd, p.read_bytes(), name or p.stem)
    out = designs.save(doc, current.get().name)
    return {"id": out["id"], "rev": out["rev"], "warnings": warnings}


@server.tool()
@_logged("import_lmms", "run-tools")
async def import_lmms(path: str, name: str = "") -> dict:
    """An LMMS project on this machine (.mmp or .mmpz, under ~/Documents/lmms, ~/Desktop, ~/Downloads or
    /Applications/MAMP/htdocs) as a new Audio editor song: notes, beat and bassline (unrolled), effects, volume
    and pan automation; instruments the browser cannot play are sampled by LMMS. Returns {id, rev, warnings,
    missing} (missing: samples not found in the sample folders)."""
    from pathlib import Path
    p = Path(path).expanduser().resolve()
    if p.suffix not in (".mmp", ".mmpz") or not any(p.is_relative_to(a.resolve()) for a in lmms.ALLOWED if a.exists()):
        raise ValueError("an .mmp or .mmpz file under ~/Documents/lmms, ~/Desktop, ~/Downloads or /Applications/MAMP/htdocs")
    from . import lmms_import
    song, warnings, missing = lmms_import.convert(p.read_bytes(), name or p.stem, p)
    out = songs.save(song, current.get().name)
    return {"id": out["id"], "rev": out["rev"], "warnings": warnings, "missing": missing}


@server.tool()
@_logged("export_lmms", "admin")
async def export_lmms(song_id: str, place: str, folder: str = "", name: str = "", replace: bool = False) -> dict:
    """An Audio editor song saved as an LMMS project (.mmp) into a save place (GET /api/places lists them) and a
    folder inside it; a song that came from LMMS is written over its original project, so what only LMMS has
    stays. Samples it needs are copied beside it. Returns {file, warnings}."""
    from . import lmms_export
    song = songs.get(song_id)
    if not song:
        raise ValueError("no such song")
    path, warnings = lmms_export.save(song, place, folder, name, replace)
    song["lmms"] = (song.get("lmms") or {}) | {"file": path}
    songs.save(song, current.get().name, song["rev"])
    return {"file": path, "warnings": warnings}


@server.tool()
@_logged("render_lmms", "run-tools")
async def render_lmms(song_id: str) -> dict:
    """LMMS renders an Audio editor song into the Gallery (collection Songs), beside the editor's own mix, to
    compare. Returns a task {id, status}; poll it with lmms_task."""
    from . import lmms_export
    song = songs.get(song_id)
    if not song:
        raise ValueError("no such song")
    return lmms_export.render_to_gallery(song, current.get().name)


@server.tool()
@_logged("lmms_task", "read-outputs")
async def lmms_task(task_id: str) -> dict:
    """An LMMS render or stems task: {status: running|done|failed, message, result}."""
    from . import lmms_export
    t = lmms_export.TASKS.get(task_id)
    if not t:
        raise ValueError("no such task")
    return t

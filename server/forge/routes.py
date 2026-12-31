"""The REST API (/api/...). Documented in docs/API.md and live at /api/docs."""
import asyncio
import json
import os
import re
import shutil
import time
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from . import bake as bake_fx
from . import token_count
from . import assistant, audit, backends, brands, cast, comic_script, curation, drumkits, scripts, usage, locations, isf, bench, design_film, design_layers, design_out, design_trace, design_psd, design_render, designs, fonts, gallery, conversations, corpus, evals, films, events, history, jobs, keys, lmms, lmms_export, lmms_import, memory, ladder, pages, pixelfx, places, recipes, retrieve, reviews, scene_editor, scenes, search, song_from_audio, songs, sprites, tools, uploads, wam
from .auth import Caller, caller, scoped
from .config import CATALOG, DATA, VERSION

api = APIRouter(prefix="/api")


# ---- status and models -------------------------------------------------------

@api.get("/status")
async def status(c: Caller = Depends(caller)):
    models = await backends.all_models()
    queue = [j for j in jobs.listing(100) if j["status"] in ("queued", "running")]
    return {"version": VERSION, "you": {"name": c.name, "scopes": sorted(c.scopes)},
            "ollama": any(m["backend"] == "ollama" for m in models),
            "models": len(models), "tools": len(tools.listing()),
            "queue": [{"id": j["id"], "kind": j["kind"], "status": j["status"]} for j in queue],
            "waiting": len(reviews.listing(True)) + len(recipes.waiting()),   # reviews waiting on the owner: the badge by the logo
            "memory": await memory.now()}


@api.get("/models")
async def models(c: Caller = Depends(scoped("chat"))):
    return await backends.all_models()


class DownloadIn(BaseModel):
    model: str | None = None   # an MLX or Ollama model id (mlx:..., ollama:...)
    repo: str | None = None    # or any Hugging Face repo (owner/name), e.g. an image model
    heavy: bool = True         # False: the light lane, so it downloads while an eval runs
    files: list[str] = []      # with repo: only these files (paths or patterns in the repo)


@api.post("/models/download")
def model_download(body: DownloadIn, c: Caller = Depends(scoped("run-tools"))):
    """Queue a model download (a heavy-lane job, so downloads run one at a time; progress
    in its log): an Ollama pull, an MLX model, or a plain Hugging Face repo."""
    if body.repo:
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", body.repo):
            raise HTTPException(400, "repo is owner/name")
        params = {"repo": body.repo, "backend": "hf"} | ({"files": body.files} if body.files else {})
        return jobs.submit("download", params, c.name, heavy=body.heavy)
    if not body.model:
        raise HTTPException(400, "give a model id or a repo")
    try:
        backend, name = backends.split(body.model)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if backend.NAME == "ollama":
        return jobs.submit("download", {"name": name, "model": body.model, "backend": "ollama"}, c.name, heavy=body.heavy)
    if backend.NAME != "mlx":
        raise HTTPException(400, f"{backend.NAME} models do not download through ForgeHorde")
    return jobs.submit("download", {"repo": name, "model": body.model}, c.name)


# ---- chat ---------------------------------------------------------------------

class ChatIn(BaseModel):
    model: str
    message: str = Field(max_length=100_000)
    conversation_id: str | None = None     # continue a saved conversation
    system: str | None = None              # set or change the system prompt
    options: dict = {}                     # temperature, top_p, num_predict, num_ctx
    think: bool | None = None              # reasoning on or off, for models that have it
    save: bool = True                      # False: one-off, nothing written
    corpus: str | None = None              # answer from this corpus: its best passages go with the question
    passages: int = Field(6, ge=1, le=12)  # how many
    cast: bool = False                     # the characters on the People page go in the system prompt
    tools: bool = False                    # the model guides and runs ForgeHorde's tools itself (assistant.py; Ollama models with tools)


@api.post("/chat")
async def chat(body: ChatIn, c: Caller = Depends(scoped("chat"))):
    """Streams NDJSON: {"conversation": id} first, then {"delta"}, {"thinking"}, finally {"done": stats}."""
    backends.split(body.model)
    convo = conversations.get(body.conversation_id) if body.conversation_id else None
    if body.conversation_id and not convo:
        raise HTTPException(404, "no such conversation")
    if not convo:
        if body.save:
            convo = conversations.new(body.model, body.system or "", body.message[:60])
        else:
            convo = {"id": None, "model": body.model, "system": body.system or "", "messages": []}
    if body.system is not None:
        convo["system"] = body.system
    convo["model"] = body.model
    asked = {"role": "user", "content": body.message, "at": time.strftime("%H:%M")}
    if body.corpus:
        if body.corpus not in corpus.names():
            raise HTTPException(404, "no such corpus")
        # meaning and words when the embedding index is current, else words alone
        mode = "hybrid" if retrieve.status(body.corpus)["current"] else "words"
        hits = await asyncio.to_thread(retrieve.search, body.corpus, body.message, body.passages, mode)
        asked.update({"corpus": body.corpus, "search": mode, "context": hits,
                      "sources": [{"doc": h["doc"], "n": h["n"], "score": h["score"]} for h in hits]})
    if body.cast:
        asked["cast"] = True
    if body.tools:
        asked["tools"] = True
    convo["messages"].append(asked)

    async def stream():
        yield json.dumps({"conversation": convo["id"]}) + "\n"
        if asked.get("sources"):
            yield json.dumps({"sources": asked["context"], "search": asked["search"], "corpus": body.corpus}) + "\n"
        answer = {"content": "", "thinking": "", "stats": {}}
        try:
            if body.tools and not await assistant.capable(body.model):
                raise RuntimeError("this model cannot call tools: pick an Ollama model with tools, such as qwen3.5:9b")
            pieces = (assistant.converse(body.model, conversations.prompt_messages(convo), body.options, body.think, c)
                      if body.tools else backends.chat(body.model, conversations.prompt_messages(convo), body.options, body.think))
            async for piece in pieces:
                backends.absorb(answer, piece)
                if "step" in piece:
                    answer.setdefault("steps", []).append(piece["step"])
                yield json.dumps(piece) + "\n"
        except Exception as e:
            code = "not_downloaded" if type(e).__name__ == "NotDownloaded" else None
            yield json.dumps({"error": str(e), "code": code}) + "\n"
            answer["error"] = str(e)
            events.record("warn" if code else "error", "chat", f"{body.model}: {e}")
        convo["messages"].append({"role": "assistant", **answer, "model": body.model, "at": time.strftime("%H:%M")})
        if body.save and convo["id"]:
            conversations.save(convo)

    return StreamingResponse(stream(), media_type="application/x-ndjson")


@api.get("/conversations")
def conversation_list(c: Caller = Depends(scoped("read-outputs"))):
    return conversations.listing()


@api.get("/conversations/{cid}")
def conversation_get(cid: str, c: Caller = Depends(scoped("read-outputs"))):
    convo = conversations.get(cid)
    if not convo:
        raise HTTPException(404, "no such conversation")
    return convo


class ConvoPatch(BaseModel):
    title: str | None = Field(None, max_length=200)
    system: str | None = None


@api.patch("/conversations/{cid}")
def conversation_patch(cid: str, body: ConvoPatch, c: Caller = Depends(scoped("chat"))):
    convo = conversations.get(cid)
    if not convo:
        raise HTTPException(404, "no such conversation")
    for k, v in body.model_dump(exclude_none=True).items():
        convo[k] = v
    conversations.save(convo)
    return convo


@api.delete("/conversations/{cid}")
def conversation_delete(cid: str, c: Caller = Depends(scoped("chat"))):
    conversations.delete(cid)
    return {"deleted": cid}


MY_PROMPTS = DATA / "prompts.json"


def _read(path):
    return json.loads(path.read_text()) if path.exists() else []


@api.get("/prompts")
def prompts(c: Caller = Depends(scoped("chat"))):
    """Saved system prompts: the shipped ones (catalog/prompts.json), then
    the ones saved here (data/prompts.json, marked mine)."""
    return _read(CATALOG / "prompts.json") + [dict(p, mine=True) for p in _read(MY_PROMPTS)]


class PromptIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=20000)


@api.post("/prompts")
def prompt_save(body: PromptIn, c: Caller = Depends(scoped("chat"))):
    """Save a system prompt. Saving under a name already used replaces it."""
    name = body.name.strip()
    mine = [p for p in _read(MY_PROMPTS) if p["name"] != name]
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "prompt"
    entry = {"id": f"mine-{slug}-{int(time.time())}", "name": name, "text": body.text}
    MY_PROMPTS.write_text(json.dumps(mine + [entry], indent=1))
    return dict(entry, mine=True)


@api.delete("/prompts/{pid}")
def prompt_delete(pid: str, c: Caller = Depends(scoped("chat"))):
    """Delete a saved prompt (only ones saved here; shipped ones stay)."""
    mine = _read(MY_PROMPTS)
    if not any(p["id"] == pid for p in mine):
        raise HTTPException(404, "No saved prompt with that id (shipped prompts cannot be deleted)")
    MY_PROMPTS.write_text(json.dumps([p for p in mine if p["id"] != pid], indent=1))
    return {"deleted": pid}


# ---- tools and jobs -----------------------------------------------------------

@api.post("/uploads")
async def upload(request: Request, c: Caller = Depends(scoped("run-tools"))):
    """An image or a sound for a tool's image or audio input: send the file's bytes as the body.
    Returns {id}; pass the id as the input's value."""
    try:
        return uploads.save(await request.body())
    except ValueError as e:
        raise HTTPException(400, str(e))


@api.get("/uploads/{uid}")
def upload_get(uid: str, c: Caller = Depends(scoped("read-outputs"))):
    try:
        ext = uid.rsplit(".", 1)[-1]
        return FileResponse(uploads.resolve(uid, next((f for f, kinds in uploads.FAMILIES.items() if ext in kinds), "image")))
    except ValueError as e:
        raise HTTPException(404, str(e))


@api.get("/tools")
def tool_list(c: Caller = Depends(caller)):
    return tools.listing()


class ToolRun(BaseModel):
    inputs: dict = {}
    collection: str | None = None   # gallery grouping, e.g. "Image trial 2026-11-14"
    label: str | None = None        # this run's row in the collection, e.g. "title"
    priority: str = "normal"        # urgent, normal or overnight (runs only in the overnight window, when nothing else waits)
    person: str | None = None       # a People id the run draws (tools with "people": true): their rules are checked


@api.post("/tools/{tool_id}/run")
def tool_run(tool_id: str, body: ToolRun, c: Caller = Depends(scoped("run-tools"))):
    try:
        return tools.submit(tool_id, body.inputs, c.name, body.collection, body.label, body.priority, body.person)
    except ValueError as e:
        raise HTTPException(400, str(e))


# ---- recipes: chains of tools on a batch (server/forge/recipes.py) ------------------

def _said(fn, *args):
    try:
        return fn(*args)
    except ValueError as e:
        raise HTTPException(400, str(e))


@api.get("/recipes")
def recipe_list(c: Caller = Depends(caller)):
    """Every recipe with its steps and what each item of a batch needs (file, text, person)."""
    return recipes.listing()


class RecipeIn(BaseModel):
    recipe: dict


@api.put("/recipes")
def recipe_save(body: RecipeIn, c: Caller = Depends(scoped("run-tools"))):
    return _said(recipes.save, body.recipe, c.name)


@api.delete("/recipes/{rid}")
def recipe_delete(rid: str, c: Caller = Depends(scoped("run-tools"))):
    return {"deleted": _said(recipes.delete, rid)}


class RecipeRun(BaseModel):
    items: list[dict]                 # {label?, file?, text?, person?}
    collection: str | None = None     # default: the recipe's name and the date
    priority: str = "normal"


@api.post("/recipes/{rid}/run")
def recipe_run(rid: str, body: RecipeRun, c: Caller = Depends(scoped("run-tools"))):
    """Run a recipe on a batch: every step is an ordinary tool run in the queue. Returns the run."""
    return _said(recipes.start, rid, body.items, c.name, body.collection, body.priority)


@api.get("/recipe-runs")
def recipe_runs(waiting: bool = False, c: Caller = Depends(scoped("read-outputs"))):
    """Runs, newest first; waiting=true: only those with something for the owner to approve."""
    return recipes.waiting() if waiting else recipes.runs()


@api.get("/recipe-runs/{run_id}")
def recipe_run_get(run_id: str, c: Caller = Depends(scoped("read-outputs"))):
    run = _said(recipes.run_get, run_id)
    if not run:
        raise HTTPException(404, "no such run")
    return run


class CellIn(BaseModel):
    item: int
    step: int                  # both counted from 0
    action: str                # approve, reject or again
    pick: str | None = None    # approve: which of its files goes on


@api.post("/recipe-runs/{run_id}/decide")
def recipe_decide(run_id: str, body: CellIn, c: Caller = Depends(scoped("run-tools"))):
    """Approve, reject or try again. Approving and rejecting are the owner's (admin); an agent
    may only try a failed step again."""
    run = _said(recipes.run_get, run_id)
    failed = run and 0 <= body.item < len(run["cells"]) and 0 <= body.step < len(run["cells"][body.item]) \
        and run["cells"][body.item][body.step]["state"] == "failed"
    if not (body.action == "again" and failed) and "admin" not in c.scopes:
        raise HTTPException(403, "only the owner decides on a result")
    return _said(recipes.decide, run_id, body.item, body.step, body.action, c.name, body.pick)


@api.post("/recipe-runs/{run_id}/stop")
def recipe_stop(run_id: str, c: Caller = Depends(scoped("run-tools"))):
    return _said(recipes.stop, run_id, c.name)


@api.delete("/recipe-runs/{run_id}")
def recipe_run_delete(run_id: str, c: Caller = Depends(scoped("run-tools"))):
    """Forget a finished run; its jobs and files stay."""
    return {"deleted": _said(recipes.run_delete, run_id)}


class TokenCount(BaseModel):
    text: str = Field("", max_length=20000)
    tokenizer: str = "clip"
    limit: int = 77
    before: str = Field("", max_length=2000)   # words the tool puts before the text
    after: str = Field("", max_length=2000)    # and after it


@api.post("/tokens")
def tokens(body: TokenCount, c: Caller = Depends(caller)):
    """How much of a prompt a model reads (tool forms' token counter)."""
    try:
        return token_count.count(body.text, body.tokenizer, body.limit, body.before, body.after)
    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(400, str(e))


# ---- sprites (Studio: the Sprite editor) ------------------------------------

@api.get("/sprites")
def sprite_list(c: Caller = Depends(scoped("read-outputs"))):
    """Every sprite, newest first, without pixel data."""
    return sprites.listing()


@api.get("/sprites/{sid}")
def sprite_get(sid: str, c: Caller = Depends(scoped("read-outputs"))):
    """One sprite with its layers, frames and cels (PNG data URLs); see server/forge/sprites.py."""
    try:
        d = sprites.get(sid)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not d:
        raise HTTPException(404, "no such sprite")
    return d


@api.get("/sprites/{sid}/sheet.png")
def sprite_sheet(sid: str, c: Caller = Depends(scoped("read-outputs"))):
    """The frames flattened in one row, as saved by the editor."""
    try:
        png = sprites.sheet_png(sid)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if png is None:
        raise HTTPException(404, "no sheet saved for this sprite")
    return Response(png, media_type="image/png")


class SpriteIn(BaseModel):
    sprite: dict
    base_rev: int | None = None   # the rev your change started from; omit to overwrite


@api.put("/sprites")
def sprite_save(body: SpriteIn, c: Caller = Depends(scoped("run-tools"))):
    """Create (no id) or replace a sprite. A base_rev older than the stored one is refused
    with 409 and the stored sprite, so a person and an agent never overwrite each other unseen."""
    try:
        return sprites.save(body.sprite, c.name, body.base_rev)
    except sprites.Conflict as e:
        raise HTTPException(409, {"message": str(e), "rev": e.stored.get("rev"), "by": e.stored.get("by")})
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(400, f"bad sprite: {e}")


async def _render_here(kind, store, doc_id, request, c):
    """A render made on the server (bake.py) when the caller sent no file: what the editor's
    button makes, from the stored document."""
    if c.via == "baker":   # the bake page sent an empty file: never render inside a render
        raise HTTPException(400, f"the {kind} render came out empty")
    doc = store.get(doc_id)
    if not doc:
        raise HTTPException(404, f"no such {kind}")
    try:
        return await asyncio.to_thread(bake_fx.render, kind, doc_id, str(request.base_url), bake_fx.seconds(kind, doc))
    except (RuntimeError, ValueError) as e:
        raise HTTPException(500, f"the {kind} could not be rendered: {e}")


@api.post("/sprites/webp")
async def sprite_webp(request: Request, c: Caller = Depends(scoped("read-outputs"))):
    """Frames into an animated WebP (lossless, looping, transparency kept). Body: the ZIP the
    Sprite editor's "Frames (ZIP)" download makes (frame-001.png ..., frames.json {frames:
    [{file, ms}], scale}). Nothing is stored; the WebP comes back."""
    try:
        webp = await asyncio.to_thread(sprites.animated_webp, await request.body())
    except ValueError as e:
        raise HTTPException(400, str(e))
    return Response(webp, media_type="image/webp")


@api.post("/sprites/{sid}/render")
async def sprite_render(sid: str, request: Request, c: Caller = Depends(scoped("run-tools"))):
    """The sprite kept in the Gallery: its animation as a GIF (or its one frame as a PNG) in
    the body, plus the stored sheet. Returns {job, files}. No body: made on the server from
    the stored sprite, as the Sprite editor makes it."""
    body = await request.body()
    if not body:
        return await _render_here("sprite", sprites, sid, request, c)
    try:
        return sprites.publish(sid, body, c.name)
    except ValueError as e:
        raise HTTPException(400, str(e))


class SceneIn(BaseModel):
    scene: dict
    base_rev: int | None = None   # the rev your change started from; omit to overwrite


@api.get("/scenes")
def scene_list(c: Caller = Depends(scoped("read-outputs"))):
    """Every Scene editor scene, newest first, without its project; plus the lighting choices
    and whether the editor is installed (plugins/three/install.py)."""
    return {"scenes": scenes.listing(), "lighting": scenes.lighting_choices(), "installed": scene_editor.installed()}


@api.get("/scenes/{sid}")
def scene_get(sid: str, c: Caller = Depends(scoped("read-outputs"))):
    """One scene: the editor's project JSON and its lighting (server/forge/scenes.py)."""
    try:
        d = scenes.get(sid)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not d:
        raise HTTPException(404, "no such scene")
    return d


@api.put("/scenes")
def scene_save(body: SceneIn, c: Caller = Depends(scoped("run-tools"))):
    """Create (no id) or replace a scene; a base_rev older than stored is refused with 409."""
    try:
        return scenes.save(body.scene, c.name, body.base_rev)
    except scenes.Conflict as e:
        raise HTTPException(409, {"message": str(e), "rev": e.stored.get("rev"), "by": e.stored.get("by")})
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(400, f"bad scene: {e}")


@api.post("/scenes/{sid}/render")
async def scene_render(sid: str, request: Request, c: Caller = Depends(scoped("run-tools"))):
    """The scene kept in the Gallery. Body: a PNG picture, a GLB, or both as multipart fields
    `picture` and `model` (both made in the editor's frame). Returns {job, files}."""
    picture = model = None
    if request.headers.get("content-type", "").startswith("multipart/"):
        form = await request.form()
        picture = await form["picture"].read() if "picture" in form else None
        model = await form["model"].read() if "model" in form else None
    else:
        body = await request.body()
        picture, model = (body, None) if body.startswith(b"\x89PNG") else (None, body)
    try:
        return scenes.publish(sid, picture, model, c.name)
    except ValueError as e:
        raise HTTPException(400, str(e))


@api.delete("/scenes/{sid}")
def scene_delete(sid: str, c: Caller = Depends(scoped("run-tools"))):
    try:
        return {"deleted": scenes.delete(sid)}
    except ValueError as e:
        raise HTTPException(400, str(e))


@api.delete("/sprites/{sid}")
def sprite_delete(sid: str, c: Caller = Depends(scoped("run-tools"))):
    try:
        return {"deleted": sprites.delete(sid)}
    except ValueError as e:
        raise HTTPException(400, str(e))


# ---- scripts (Define: the stories in words, Markdown) --------------------------

@api.get("/scripts")
def script_list(c: Caller = Depends(scoped("read-outputs"))):
    """Every script, newest change first, without its text."""
    return scripts.listing()


@api.get("/scripts/{sid}")
def script_get(sid: str, c: Caller = Depends(scoped("read-outputs"))):
    """One script with its Markdown text; see server/forge/scripts.py."""
    try:
        d = scripts.get(sid)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not d:
        raise HTTPException(404, "no such script")
    return d


class ScriptIn(BaseModel):
    script: dict
    base_rev: int | None = None   # the rev your change started from; omit to overwrite


@api.put("/scripts")
def script_save(body: ScriptIn, c: Caller = Depends(scoped("run-tools"))):
    """Create (no id) or replace a script: {name, kind, text, source}. A base_rev older
    than the stored one is refused with 409."""
    try:
        return scripts.save(body.script, c.name, body.base_rev)
    except scripts.Conflict as e:
        raise HTTPException(409, {"message": str(e), "rev": e.stored.get("rev"), "by": e.stored.get("by")})
    except ValueError as e:
        raise HTTPException(400, str(e))


@api.delete("/scripts/{sid}")
def script_delete(sid: str, c: Caller = Depends(scoped("run-tools"))):
    try:
        return {"deleted": scripts.delete(sid)}
    except ValueError as e:
        raise HTTPException(400, str(e))


# ---- songs (Studio: the Audio editor) ---------------------------------------

@api.get("/songs")
def song_list(c: Caller = Depends(scoped("read-outputs"))):
    """Every song, newest first, without its tracks."""
    return songs.listing()


@api.get("/songs/{sid}")
def song_get(sid: str, c: Caller = Depends(scoped("read-outputs"))):
    """One song with its tracks, clips and notes; see server/forge/songs.py."""
    try:
        d = songs.get(sid)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not d:
        raise HTTPException(404, "no such song")
    return d


@api.get("/song-notes")
def song_notes(src: str, c: Caller = Depends(scoped("read-outputs"))):
    """The notes the audio notes tool found in one sound (src as in a clip), or 404."""
    try:
        d = songs.notes_for(src)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not d:
        raise HTTPException(404, "this sound has not been turned into notes")
    return d


class SongIn(BaseModel):
    song: dict
    base_rev: int | None = None   # the rev your change started from; omit to overwrite


@api.put("/songs")
def song_save(body: SongIn, c: Caller = Depends(scoped("run-tools"))):
    """Create (no id) or replace a song. A base_rev older than the stored one is refused
    with 409, as for sprites."""
    try:
        return songs.save(body.song, c.name, body.base_rev)
    except songs.Conflict as e:
        raise HTTPException(409, {"message": str(e), "rev": e.stored.get("rev"), "by": e.stored.get("by")})
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(400, f"bad song: {e}")


@api.post("/songs/import-lmms")
async def song_import_lmms(request: Request, name: str = "", c: Caller = Depends(scoped("run-tools"))):
    """An LMMS project (.mmp or .mmpz bytes as the body) saved as a new song (server/forge/
    lmms_import.py). Returns the song plus {warnings} (what plays differently or only in
    LMMS) and {missing}: samples not found in the sample folders ([{orig, tracks}])."""
    try:
        song, warnings, missing = lmms.convert(await request.body(), name)
        saved = songs.save(song, c.name)
    except Exception as e:   # bad XML, missing files, LMMS failures: all the caller's to see
        raise HTTPException(400, f"could not import: {e}")
    return saved | {"warnings": warnings, "missing": missing}



class FromSound(BaseModel):
    src: str                  # job:<job>/<file> or an upload id: a finished song or loop
    name: str = ""
    stems: str = "4"          # 4: drums, bass, vocals, other; 6 adds guitar and piano
    bpm: float | None = None  # leave out: the Music tool's tempo for its own sounds, else the drums' tempo


@api.post("/songs/from-sound")
def song_from_sound(body: FromSound, c: Caller = Depends(scoped("run-tools"))):
    """A sound turned into an editable song (server/forge/song_from_audio.py): split into stems,
    each stem's notes found and played by a sample of its own sound, the stem kept beside its
    notes and the whole sound as a muted track. Queues a stem split and one To notes run per
    stem; returns a task (GET /api/lmms/tasks/{id}) whose result names the song."""
    if body.stems not in ("4", "6"):
        raise HTTPException(400, "stems is 4 or 6")
    try:
        tools.validate(tools.get("stem-split"), {"audio": body.src})
    except ValueError as e:
        raise HTTPException(400, str(e))
    return song_from_audio.build(body.src, body.name, c.name, body.stems, body.bpm)

def _song(sid):
    song = songs.get(sid) if re.fullmatch(r"[a-z0-9-]{4,40}", sid or "") else None
    if not song:
        raise HTTPException(404, "no such song")
    return song


@api.get("/drumkits")
def drumkit_list(c: Caller = Depends(scoped("read-outputs"))):
    """Drum banks for the Audio editor's drum machine, from LMMS's factory drums and your sample
    folders: [{id, name, from, sounds: {role: [{key, name}]}, default: {role: key}}] (server/forge/drumkits.py)."""
    return {"roles": drumkits.ROLE_NAMES, "banks": drumkits.banks()}


class KitKeys(BaseModel):
    keys: list[str]


@api.post("/drumkits/load")
def drumkit_load(body: KitKeys, c: Caller = Depends(scoped("run-tools"))):
    """Bank sounds (by key) as uploads the editor can play: {key: "upload:<id>"}."""
    if len(body.keys) > 64:
        raise HTTPException(400, "at most 64 sounds at a time")
    return drumkits.load(body.keys)


@api.get("/lmms")
def lmms_info(c: Caller = Depends(scoped("read-outputs"))):
    """LMMS on this machine: {binary, folders: [{path, from, removable}]} (where samples are looked for)."""
    return {"binary": lmms.binary(), "folders": lmms.folders()}


class Folder(BaseModel):
    path: str = ""
    place: str = ""


def _place_folder(body):
    if body.place:
        return places._folder(body.place, body.path)
    return body.path


@api.post("/lmms/folders")
def lmms_folder_add(body: Folder, c: Caller = Depends(scoped("admin"))):
    """Add a sample folder (a path, or a save place and a folder inside it)."""
    try:
        lmms.add_folder(_place_folder(body))
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"folders": lmms.folders()}


@api.delete("/lmms/folders")
def lmms_folder_remove(body: Folder, c: Caller = Depends(scoped("admin"))):
    lmms.remove_folder(body.path)
    return {"folders": lmms.folders()}


@api.post("/songs/{sid}/lmms/relink")
def song_relink(sid: str, body: Folder, c: Caller = Depends(scoped("run-tools"))):
    """Look again for the samples the song is missing (sample folders, plus one folder named
    by a save place and a path inside it); the song is saved when any are found.
    Returns {found, missing, rev}."""
    song = _song(sid)
    try:
        extra = [_place_folder(body)] if (body.place or body.path) else []
        found = lmms_import.relink(song, extra)
    except ValueError as e:
        raise HTTPException(400, str(e))
    rev = song["rev"]
    if found:
        rev = songs.save(song, c.name, song["rev"])["rev"]
    left = [x for t in song["tracks"] for x in [*(k.get("orig") for k in t.get("clips") or [] if not k.get("src")),
                                                (t.get("sampler") or {}).get("orig") if (t.get("sampler") or {}).get("orig")
                                                and not (t.get("sampler") or {}).get("src") and not (t.get("sampler") or {}).get("keys") else None] if x]
    return {"found": found, "missing": sorted(set(left)), "rev": rev}


@api.get("/songs/{sid}/lmms/export")
def song_lmms_export(sid: str, c: Caller = Depends(scoped("read-outputs"))):
    """The song as an LMMS project (.mmp), written over the project it came from (server/forge/
    lmms_export.py). Samples are named by their full paths on this machine. Header
    X-Warnings: what LMMS will play differently (JSON list)."""
    song = _song(sid)
    data, warnings = lmms_export.build(song)
    name = lmms_export._safe(song.get("name"))
    return Response(data, media_type="application/xml", headers={
        "Content-Disposition": f'attachment; filename="{name}.mmp"', "X-Warnings": json.dumps(warnings)[:6000]})


class LmmsSave(BaseModel):
    place: str
    path: str = ""
    name: str = ""
    replace: bool = False


@api.post("/songs/{sid}/lmms/save")
def song_lmms_save(sid: str, body: LmmsSave, c: Caller = Depends(scoped("admin"))):
    """The LMMS project saved into a save place (samples it needs copied beside it, in
    "<name> samples"); the song remembers the file, so Reload from LMMS reads it back.
    Returns {file, warnings, rev}."""
    song = _song(sid)
    try:
        path, warnings = lmms_export.save(song, body.place, body.path, body.name, body.replace)
    except ValueError as e:
        raise HTTPException(400, str(e))
    song["lmms"] = (song.get("lmms") or {}) | {"file": path}
    rev = songs.save(song, c.name, song["rev"])["rev"]
    return {"file": path, "warnings": warnings, "rev": rev}


@api.post("/songs/{sid}/lmms/reload")
def song_lmms_reload(sid: str, c: Caller = Depends(scoped("run-tools"))):
    """Read the song's LMMS file again (after editing it in LMMS): the song is replaced by it,
    keeping its id and name. Returns the song with {warnings, missing}."""
    song = _song(sid)
    f = (song.get("lmms") or {}).get("file")
    if not f or not os.path.isfile(f):
        raise HTTPException(400, "this song has no LMMS file to read: save it as an LMMS project first")
    try:
        fresh, warnings, missing = lmms_import.convert(open(f, "rb").read(), song["name"], f)
        fresh["id"] = sid
        saved = songs.save(fresh, c.name, song["rev"])
    except Exception as e:
        raise HTTPException(400, f"could not read {os.path.basename(f)}: {e}")
    return saved | {"warnings": warnings, "missing": missing}


@api.post("/songs/{sid}/lmms/render")
def song_lmms_render(sid: str, c: Caller = Depends(scoped("run-tools"))):
    """LMMS renders the song (as exported) into the Gallery, collection Songs, to compare with
    the editor's own render. Returns a task: GET /api/lmms/tasks/{id}."""
    if not lmms.binary():
        raise HTTPException(400, "LMMS is not installed here")
    return lmms_export.render_to_gallery(_song(sid), c.name)


class Stems(BaseModel):
    tracks: list[str] = []


@api.post("/songs/{sid}/lmms/stems")
def song_lmms_stems(sid: str, body: Stems, c: Caller = Depends(scoped("run-tools"))):
    """LMMS renders each track (or the listed track ids) on its own; each becomes its track's
    stem and the song is saved. Returns a task: GET /api/lmms/tasks/{id}."""
    if not lmms.binary():
        raise HTTPException(400, "LMMS is not installed here")
    _song(sid)
    return lmms_export.stems(sid, c.name, set(body.tracks) or None)


@api.get("/lmms/tasks/{tid}")
def lmms_task(tid: str, c: Caller = Depends(scoped("read-outputs"))):
    t = lmms_export.TASKS.get(tid)
    if not t:
        raise HTTPException(404, "no such task")
    return t


@api.post("/songs/{sid}/render")
async def song_render(sid: str, request: Request, c: Caller = Depends(scoped("run-tools"))):
    """A mix of the song made in the Audio editor (WAV bytes as the body) into the Gallery:
    returns {job, files} (an MP3 and the WAV). No body: mixed on the server from the stored
    song, as the Audio editor mixes it."""
    body = await request.body()
    if not body:
        return await _render_here("song", songs, sid, request, c)
    try:
        return songs.publish(sid, body, c.name)
    except ValueError as e:
        raise HTTPException(400, str(e))


@api.delete("/songs/{sid}")
def song_delete(sid: str, c: Caller = Depends(scoped("run-tools"))):
    try:
        return {"deleted": songs.delete(sid)}
    except ValueError as e:
        raise HTTPException(400, str(e))


# ---- books: the cast (characters, cast.py) and places (locations.py), book.py ---------

class CharacterIn(BaseModel):
    character: dict | None = None   # an entry of the cast
    place: dict | None = None       # an entry of the places
    base_rev: int | None = None     # the rev your change started from; omit to overwrite


class MediaIn(BaseModel):
    media: list[dict]   # each {src, type (image, audio, video), kind, label, tags, status, note}


class MarkIn(BaseModel):
    status: str | None = None   # waiting, kept, rejected
    note: str | None = None
    label: str | None = None
    kind: str | None = None


def book_routes(prefix, mod, noun, field):
    """The same routes for each book: /<prefix> lists, /<prefix>-meta says what an entry can
    hold, /<prefix>/<id> gets, PUT /<prefix> saves, media added and marked, deleted."""

    @api.get(f"/{prefix}", name=f"{prefix}_list")
    def listing(c: Caller = Depends(scoped("read-outputs"))):
        f"""Every {noun} by name, with media counts by status (waiting, kept, rejected)."""
        return mod.listing()

    @api.get(f"/{prefix}-meta", name=f"{prefix}_meta")
    def meta(c: Caller = Depends(scoped("read-outputs"))):
        return mod.meta()

    @api.get(f"/{prefix}/{{eid}}", name=f"{prefix}_get")
    def get_one(eid: str, c: Caller = Depends(scoped("read-outputs"))):
        try:
            d = mod.get(eid)
        except ValueError as e:
            raise HTTPException(400, str(e))
        if not d:
            raise HTTPException(404, f"no such {noun}")
        return d

    @api.get(f"/{prefix}/{{eid}}/reference", name=f"{prefix}_reference")
    def reference(eid: str, pose: str = "", label: str = "", c: Caller = Depends(scoped("read-outputs"))):
        """The kept picture to use as a reference (the kept pose or view asked for if there is
        one): {picture} with its src, the value a tool's image input takes; null if nothing is kept."""
        try:
            return {"picture": mod.best(eid, pose or label or None)}
        except ValueError as e:
            raise HTTPException(404, str(e))

    @api.put(f"/{prefix}", name=f"{prefix}_save")
    def save(body: CharacterIn, c: Caller = Depends(scoped("run-tools"))):
        """Create (no id) or replace an entry. A base_rev older than the stored one is refused with 409."""
        doc = getattr(body, field) or body.character or body.place
        if doc is None:
            raise HTTPException(400, f"send the {noun} as \"{field}\"")
        try:
            return mod.save(doc, c.name, body.base_rev)
        except mod.Conflict as e:
            raise HTTPException(409, {"message": str(e), "rev": e.stored.get("rev"), "by": e.stored.get("by")})
        except (ValueError, KeyError, TypeError) as e:
            raise HTTPException(400, f"bad {noun}: {e}")

    @api.get(f"/{prefix}/{{eid}}/prompt", name=f"{prefix}_prompt")
    def prompt(eid: str, c: Caller = Depends(scoped("read-outputs"))):
        """The entry in words for a picture prompt: description, decided traits, rules."""
        d = mod.get(eid) if mod.ID.match(eid) else None
        if not d:
            raise HTTPException(404, f"no such {noun}")
        return {"prompt": mod.prompt_words(d), "avoid": d.get("avoid", ""), "tags": d.get("tags", "")}

    @api.post(f"/{prefix}/{{eid}}/media", name=f"{prefix}_add")
    def add(eid: str, body: MediaIn, c: Caller = Depends(scoped("run-tools"))):
        """Add media (a src already there is skipped); new items wait for review unless a status is given."""
        try:
            return mod.add_media(eid, body.media, c.name)
        except (ValueError, KeyError, TypeError) as e:
            raise HTTPException(400, str(e))

    @api.post(f"/{prefix}/{{eid}}/media/{{pid}}", name=f"{prefix}_mark")
    def mark(eid: str, pid: str, body: MarkIn, c: Caller = Depends(scoped("run-tools"))):
        """Keep or reject an item, or change its note, label or kind."""
        if body.status is not None and body.status not in mod.STATUSES:
            raise HTTPException(400, f"status is one of {', '.join(mod.STATUSES)}")
        try:
            return mod.mark(eid, pid, c.name, body.status, body.note, body.label, body.kind)
        except ValueError as e:
            raise HTTPException(400, str(e))

    @api.delete(f"/{prefix}/{{eid}}", name=f"{prefix}_delete")
    def delete(eid: str, c: Caller = Depends(scoped("run-tools"))):
        try:
            return {"deleted": mod.delete(eid)}
        except ValueError as e:
            raise HTTPException(400, str(e))


book_routes("cast", cast, "character", "character")
book_routes("locations", locations, "place", "place")


# ---- films (Studio: the Video editor) ----------------------------------------

@api.get("/films")
def film_list(c: Caller = Depends(scoped("read-outputs"))):
    """Every film, newest first, without its tracks."""
    return films.listing()


@api.get("/films/{fid}")
def film_get(fid: str, c: Caller = Depends(scoped("read-outputs"))):
    """One film with its tracks and clips; see server/forge/films.py."""
    try:
        d = films.get(fid)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not d:
        raise HTTPException(404, "no such film")
    return d


@api.get("/films/{fid}/versions")
def film_versions(fid: str, c: Caller = Depends(scoped("read-outputs"))):
    """Every earlier save of the film, newest first (the current one is GET /films/{fid})."""
    try:
        return films.versions(fid)
    except ValueError as e:
        raise HTTPException(400, str(e))


@api.get("/films/{fid}/versions/{rev}")
def film_version(fid: str, rev: int, c: Caller = Depends(scoped("read-outputs"))):
    """One earlier save as it was. To restore it, PUT it to /films with base_rev = the current rev."""
    try:
        d = films.version(fid, rev)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not d:
        raise HTTPException(404, "no such version")
    return d


class FilmIn(BaseModel):
    film: dict
    base_rev: int | None = None   # the rev your change started from; omit to overwrite


@api.put("/films")
def film_save(body: FilmIn, c: Caller = Depends(scoped("run-tools"))):
    """Create (no id) or replace a film. A base_rev older than the stored one is refused
    with 409, as for sprites and songs."""
    try:
        return films.save(body.film, c.name, body.base_rev)
    except films.Conflict as e:
        raise HTTPException(409, {"message": str(e), "rev": e.stored.get("rev"), "by": e.stored.get("by")})
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(400, f"bad film: {e}")


@api.post("/films/{fid}/render")
async def film_render(fid: str, request: Request, limiter_db: float | None = None, limiter_share: float | None = None,
                      c: Caller = Depends(scoped("run-tools"))):
    """A render of the film made in the Video editor (WebM bytes as the body) into the
    Gallery: returns {job, files} (the WebM and an MP4 copy). No body: recorded on the
    server from the stored film, as the Video editor renders it (frame by frame: up to about the film's
    length for one full of video, much less for pictures)."""
    body = await request.body()
    if not body:
        return await _render_here("film", films, fid, request, c)
    try:
        limiter = None if limiter_db is None else {"db": limiter_db, "share": limiter_share or 0}
        return films.publish(fid, body, c.name, limiter)
    except ValueError as e:
        raise HTTPException(400, str(e))


class FramesIn(BaseModel):
    times: list[float] | None = None    # seconds to grab
    count: int | None = None            # or this many, spread over the film (default 12)
    sheet: str | None = None            # from the editor: the contact sheet (PNG, base64)...
    frames: list[dict] | None = None    # ...and [{t, png}] (base64)


@api.post("/films/{fid}/frames")
async def film_frames(fid: str, body: FramesIn, request: Request, c: Caller = Depends(scoped("run-tools"))):
    """Frames of a film as PNGs plus a contact sheet (every frame with its time, in a grid),
    kept in the Gallery (collection Films): {job, files}. Send {times} or {count} and the
    server draws them with the Video editor's own code; the editor sends the pictures."""
    if body.frames:
        try:
            return films.keep_frames(fid, body.model_dump(), c.name)
        except (ValueError, KeyError) as e:
            raise HTTPException(400, str(e))
    if c.via == "baker":
        raise HTTPException(400, "the frames came out empty")
    doc = films.get(fid)
    if not doc:
        raise HTTPException(404, "no such film")
    times = films.frame_times(doc, body.times, body.count)
    try:
        return await asyncio.to_thread(bake_fx.frames, fid, times, str(request.base_url))
    except (RuntimeError, ValueError) as e:
        raise HTTPException(500, f"the frames could not be drawn: {e}")


@api.delete("/films/{fid}")
def film_delete(fid: str, c: Caller = Depends(scoped("run-tools"))):
    try:
        return {"deleted": films.delete(fid)}
    except ValueError as e:
        raise HTTPException(400, str(e))


# ---- designs (Studio: the Design editor) ---------------------------------------

@api.get("/designs")
def design_list(c: Caller = Depends(scoped("read-outputs"))):
    """Every design, newest first, with its pages but not their layers."""
    return designs.listing()


@api.get("/design-presets")
def design_presets(c: Caller = Depends(scoped("read-outputs"))):
    """Page sizes (catalog/design-presets.json) and the export formats."""
    return designs.presets() | {"formats": {k: v[0] for k, v in design_out.FORMATS.items()}}


@api.get("/designs/sets")
def design_sets(c: Caller = Depends(scoped("read-outputs"))):
    """The sets designs are grouped in: [{set, designs}]."""
    return designs.sets()


@api.get("/designs/templates")
def design_templates(c: Caller = Depends(scoped("read-outputs"))):
    """Starter templates and designs saved as templates: [{id, name, starter, about, pages}]."""
    return brands.templates()


class FromTemplateIn(BaseModel):
    template: str
    brand: str | None = None
    name: str | None = None


@api.post("/designs/from-template")
def design_from_template(body: FromTemplateIn, c: Caller = Depends(scoped("run-tools"))):
    """A new design from a template, a brand kit applied when given: {id, rev, notes}."""
    try:
        doc, notes = brands.from_template(body.template, c.name, body.brand, body.name)
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(400, str(e))
    return {"id": doc["id"], "rev": doc["rev"], "notes": notes}


class FromScriptIn(BaseModel):
    issue: dict                    # pages, panels and lines: see server/forge/comic_build.py
    caps: bool = True              # letter dialogue in capitals, as comics usually are


@api.post("/designs/from-script")
def design_from_script(body: FromScriptIn, c: Caller = Depends(scoped("run-tools"))):
    """A comic issue as a new design: pages laid out from the script, empty panels carrying
    their descriptions, every line lettered and sized to its words: {id, rev, notes}."""
    from . import comic_build
    try:
        doc, notes = comic_build.build(body.issue, caps=body.caps)
        doc.setdefault("set", doc.get("name"))   # an issue's pages and their exports stay together
        saved = designs.save(doc, c.name)
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(400, f"bad script: {e}")
    return {"id": saved["id"], "rev": saved["rev"], "notes": notes}


class ScriptPagesIn(BaseModel):
    caps: bool = True


@api.get("/scripts/{sid}/plan")
def script_plan(sid: str, c: Caller = Depends(scoped("read-outputs"))):
    """A comic script read as pages, panels and lines, and the designs built from it (comic_script.py)."""
    script = _said(scripts.get, sid)
    if not script:
        raise HTTPException(404, "no such script")
    return _said(comic_script.plan, script)


@api.post("/scripts/{sid}/pages")
def script_pages(sid: str, body: ScriptPagesIn, c: Caller = Depends(scoped("run-tools"))):
    """A comic script's pages as a new design, every line lettered and linked to the script: {id, rev, notes}."""
    script = _said(scripts.get, sid)
    if not script:
        raise HTTPException(404, "no such script")
    return _said(comic_script.build, script, c.name, body.caps)


class ScriptSyncIn(BaseModel):
    script: str | None = None   # links a design that has no script yet


@api.post("/designs/{did}/script")
def design_script_sync(did: str, body: ScriptSyncIn, c: Caller = Depends(scoped("run-tools"))):
    """Bring a comic design and its script together, line by line, both ways: {notes, design_rev,
    script_rev, script_id}. A line changed in both places is left alone and named in notes."""
    try:
        return _said(comic_script.sync, did, c.name, body.script)
    except (designs.Conflict, scripts.Conflict) as e:
        raise HTTPException(409, {"message": str(e)})


# ---- brand kits (colours, fonts and logos applied to designs; server/forge/brands.py) ----

@api.get("/brands")
def brand_list(c: Caller = Depends(scoped("read-outputs"))):
    return brands.listing()


class BrandIn(BaseModel):
    kit: dict
    base_rev: int | None = None


@api.put("/brands")
def brand_save(body: BrandIn, c: Caller = Depends(scoped("run-tools"))):
    """Create (no id) or replace a brand kit; a stale base_rev is refused with 409."""
    try:
        return brands.save(body.kit, c.name, body.base_rev)
    except designs.Conflict as e:
        raise HTTPException(409, {"message": str(e), "rev": e.stored.get("rev"), "by": e.stored.get("by")})
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(400, f"bad brand kit: {e}")


@api.delete("/brands/{bid}")
def brand_delete(bid: str, c: Caller = Depends(scoped("run-tools"))):
    try:
        return {"deleted": brands.delete(bid)}
    except ValueError as e:
        raise HTTPException(400, str(e))


class DesignBody(BaseModel):
    design: dict


@api.post("/brands/suggest")
def brand_suggest(body: DesignBody, c: Caller = Depends(scoped("read-outputs"))):
    """A brand kit draft drawn from a design's colours and fonts (not saved)."""
    return brands.suggest(body.design)


@api.post("/brands/{bid}/apply")
def brand_apply(bid: str, body: DesignBody, c: Caller = Depends(scoped("read-outputs"))):
    """The design (as sent, not saved) in the kit's fonts, colours and logo: {design, notes}."""
    kit = brands.get(bid)
    if not kit:
        raise HTTPException(404, "no such brand kit")
    try:
        doc, notes = brands.apply(body.design, kit)
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(400, str(e))
    return {"design": doc, "notes": notes}


@api.get("/designs/{did}")
def design_get(did: str, c: Caller = Depends(scoped("read-outputs"))):
    """One design with its pages and layers; see server/forge/designs.py."""
    try:
        d = designs.get(did)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not d:
        raise HTTPException(404, "no such design")
    return d


class DesignIn(BaseModel):
    design: dict
    base_rev: int | None = None   # the rev your change started from; omit to overwrite


@api.put("/designs")
def design_save(body: DesignIn, request: Request, bake: bool = True, c: Caller = Depends(scoped("run-tools"))):
    """Create (no id) or replace a design. A base_rev older than the stored one is refused
    with 409, as for the other editors' documents. Effect layers left without an up-to-date
    picture (a new effect, changed settings, or a change under one, saved without baking as
    the editor does) are baked before this returns (bake.py), so an API save exports like an
    editor save; the answer then carries "baked" (how many) and the later rev. bake=false
    skips that (POST /designs/{id}/bake does it later)."""
    try:
        old = designs.get(body.design["id"]) if body.design.get("id") else None
        saved = designs.save(body.design, c.name, body.base_rev)
    except designs.Conflict as e:
        raise HTTPException(409, {"message": str(e), "rev": e.stored.get("rev"), "by": e.stored.get("by")})
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(400, f"bad design: {e}")
    if not bake or c.via == "baker" or not bake_fx.stale(saved, old):
        return saved
    try:
        done = bake_fx.bake(saved["id"], str(request.base_url))
    except RuntimeError as e:
        raise HTTPException(500, f"saved as rev {saved['rev']}, but its effects could not be baked: {e}")
    return (designs.get(saved["id"]) or saved) | {"baked": done["baked"]}


@api.post("/designs/{did}/bake")
def design_bake(did: str, request: Request, c: Caller = Depends(scoped("run-tools"))):
    """Bakes every effect layer whose picture is out of date, as the editor does on Save:
    {baked, rev}."""
    _design(did)
    try:
        return bake_fx.bake(did, str(request.base_url))
    except RuntimeError as e:
        raise HTTPException(500, str(e))


@api.delete("/designs/{did}")
def design_delete(did: str, c: Caller = Depends(scoped("run-tools"))):
    try:
        return {"deleted": designs.delete(did)}
    except ValueError as e:
        raise HTTPException(400, str(e))


def _design(did):
    try:
        d = designs.get(did)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not d:
        raise HTTPException(404, "no such design")
    return d


@api.get("/designs/{did}/export")
def design_export(did: str, format: str = "png", page: str = "", scale: float | None = None, dpi: float | None = None,
                  marks: bool = True, all: bool = False, below: str = "", c: Caller = Depends(scoped("read-outputs"))):
    """The design as a file: format png, jpeg, webp, pdf, print (PDF/X-4 in CMYK), svg or psd;
    page by id or index (default the first); all=true puts every page in one PDF; below=<layer
    id> draws only the layers under that one (what an effect layer filters, for baking).
    Notes on what will differ come back in the X-Forge-Notes header (JSON)."""
    doc = _design(did)
    if below:
        pg = designs.page_of(doc, page)
        cut = next((i for i, l in enumerate(pg.get("layers") or []) if l.get("id") == below), None)
        if cut is None:
            raise HTTPException(400, f"no layer {below!r} on that page")
        doc = doc | {"pages": [p if p is not pg else pg | {"layers": pg["layers"][:cut]} for p in doc["pages"]]}
    try:
        data, name, mime, notes = design_out.export(doc, format, page, scale, dpi, marks, all)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return Response(data, media_type=mime, headers={
        "Content-Disposition": f'attachment; filename="{name}"', "X-Forge-Notes": json.dumps(notes)})


class DesignKeep(BaseModel):
    format: str = "png"
    page: str = ""
    scale: float | None = None
    dpi: float | None = None
    marks: bool = True
    all: bool = False


@api.post("/designs/{did}/keep")
def design_keep(did: str, body: DesignKeep, c: Caller = Depends(scoped("run-tools"))):
    """The export kept in the Gallery (collection Designs): returns {job, files, notes}."""
    try:
        return design_out.keep(_design(did), body.format, c.name, body.page, body.scale, body.dpi, body.marks, body.all)
    except ValueError as e:
        raise HTTPException(400, str(e))


class DesignFilm(BaseModel):
    page: str = ""
    seconds: float = 6


@api.post("/designs/{did}/film")
def design_to_film(did: str, body: DesignFilm, c: Caller = Depends(scoped("run-tools"))):
    """A design's page as a new film, one clip per layer in place, to animate and export in the
    Video editor: returns the film."""
    try:
        return design_film.make(did, c.name, body.page, body.seconds)
    except ValueError as e:
        raise HTTPException(400, str(e))


class FilmUpdate(BaseModel):
    base_rev: int | None = None


@api.post("/films/{fid}/from-design")
def film_from_design(fid: str, body: FilmUpdate, c: Caller = Depends(scoped("run-tools"))):
    """Brings the current design into the film made from it, keeping the film's movement: {film, notes}."""
    try:
        return design_film.update(fid, c.name, body.base_rev)
    except films.Conflict as e:
        raise HTTPException(409, {"message": str(e), "rev": e.stored.get("rev"), "by": e.stored.get("by")})
    except ValueError as e:
        raise HTTPException(400, str(e))


@api.get("/designs/{did}/proof")
def design_proof(did: str, page: str = "", scale: float = 1.0, c: Caller = Depends(scoped("read-outputs"))):
    """How the page will look printed: drawn, taken to CMYK with the print profile and back (PNG)."""
    try:
        return Response(design_render.proof(designs.page_of(_design(did), page), min(max(scale, 0.05), 4)),
                        media_type="image/png")
    except ValueError as e:
        raise HTTPException(400, str(e))


@api.get("/designs/{did}/check")
def design_check(did: str, c: Caller = Depends(scoped("read-outputs"))):
    """What may go wrong in print or on screen, per layer: [{page, layer, name, level, message}]."""
    return design_render.check(_design(did))


@api.post("/designs/from-job/{job}")
async def design_from_job(job: str, c: Caller = Depends(scoped("run-tools"))):
    """A finished "Picture to layers" job as a new design: returns {id, rev, notes}."""
    try:
        doc, notes = await asyncio.to_thread(design_layers.from_job, job, c.name)
    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(400, f"not a finished Picture to layers job: {e}")
    return {"id": doc["id"], "rev": doc["rev"], "notes": notes}


class TraceIn(BaseModel):
    layer: dict                 # a picture layer as it is in the design
    detail: str = "medium"      # low, medium or high


@api.post("/designs/trace")
async def design_trace_layer(body: TraceIn, c: Caller = Depends(scoped("run-tools"))):
    """A picture layer traced into a vector layer (VTracer) in the same place: returns
    {layer, shapes}. Nothing is saved; the editor or agent puts the layer in its design."""
    try:
        layer, shapes = await asyncio.to_thread(design_trace.trace, body.layer, body.detail)
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(400, str(e))
    return {"layer": layer, "shapes": shapes}


@api.post("/designs/import")
async def design_import(request: Request, name: str = "", c: Caller = Depends(scoped("run-tools"))):
    """A Photoshop file (PSD bytes as the body) as a new design: returns {id, rev, warnings}."""
    data = await request.body()
    if data[:4] != b"8BPS":
        raise HTTPException(400, "not a Photoshop file (PSD)")
    if len(data) > 400_000_000:
        raise HTTPException(400, "PSD files up to 400 MB")
    try:
        doc, warnings = await asyncio.to_thread(design_psd.import_psd, data, name)
        out = designs.save(doc, c.name)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"id": out["id"], "rev": out["rev"], "warnings": warnings}


# ---- ISF plug-ins (effects for the Video and Design editors; plugins/README.md) ----

@api.get("/plugins/isf")
def isf_list(c: Caller = Depends(scoped("read-outputs"))):
    """Every ISF effect in plugins/isf: [{id, name, pack, author, licence, source, description,
    categories, inputs, filter, vertex}]."""
    return isf.listing()


@api.get("/plugins/isf/{pack}/{name}.{ext}")
def isf_file(pack: str, name: str, ext: str, c: Caller = Depends(scoped("read-outputs"))):
    """One effect's shader source (fs, or vs when it has one)."""
    try:
        kind = {"png": "image/png", "jpg": "image/jpeg"}.get(ext, "text/plain; charset=utf-8")
        return Response(isf.file(pack, name, ext), media_type=kind)
    except ValueError as e:
        raise HTTPException(404, str(e))


@api.get("/plugins/pixelfx")
def plugins_pixelfx(c: Caller = Depends(scoped("read-outputs"))):
    """pixelfx effects for the Sprite editor: {installed, pixelfx (commit), frame, licence, source}."""
    return pixelfx.status()


@api.get("/plugins/wam")
def wam_list(c: Caller = Depends(scoped("read-outputs"))):
    """Every WAM instrument in plugins/wam/catalogue.json: [{id, name, api, about, author,
    licence, source, installed, frame}]; install with plugins/wam/install.py."""
    return wam.listing()


@api.get("/fonts")
def font_list(c: Caller = Depends(scoped("read-outputs"))):
    """Every font on this machine the Design editor can use, by PostScript name."""
    return fonts.listing()


@api.post("/fonts/refresh")
def font_refresh(c: Caller = Depends(scoped("run-tools"))):
    """Look for fonts again (after installing one)."""
    return {"fonts": len(fonts.refresh())}


@api.get("/fonts/{ps}/file")
def font_file(ps: str, c: Caller = Depends(scoped("read-outputs"))):
    """The font as one TrueType or OpenType file (variable fonts made static), for the editor."""
    try:
        path = fonts.file_for(ps)
    except ValueError as e:
        raise HTTPException(404, str(e))
    return FileResponse(path, media_type="font/otf" if path.suffix == ".otf" else "font/ttf",
                        headers={"Cache-Control": "max-age=86400"})


@api.get("/gallery")
def gallery_list(job: str | None = None, c: Caller = Depends(scoped("read-outputs"))):
    """Every Gallery item, or with ?job= only that run's (a People or Places picture's details)."""
    return gallery.listing(job)


class CurateFile(BaseModel):
    job: str
    file: str


class Curate(BaseModel):
    items: list[CurateFile]
    title: str | None = None
    description: str | None = None
    tags: list[str] | None = None
    add_tags: list[str] = []
    remove_tags: list[str] = []
    status: str | None = None


@api.patch("/gallery/items")
def gallery_curate(body: Curate, c: Caller = Depends(scoped("admin"))):
    """Curate: title and description (one file), tags and status (one or many)."""
    try:
        return gallery.curated(curation.update([i.model_dump() for i in body.items], c.name, body.title, body.description,
                               body.tags, body.add_tags, body.remove_tags, body.status))
    except ValueError as e:
        raise HTTPException(400, str(e))


@api.get("/gallery/tags")
def gallery_tags(c: Caller = Depends(scoped("read-outputs"))):
    return curation.tags()


class FileWith(BaseModel):
    items: list[CurateFile]
    book: str              # "cast" (People) or "locations" (Places)
    id: str = ""           # an existing person or place ...
    new_name: str = ""     # ... or a new one, made with this name
    role: str = ""
    kind: str


@api.post("/gallery/file")
def gallery_file(body: FileWith, c: Caller = Depends(scoped("admin"))):
    """File one or more Gallery files with a person or a place (kept there), and mark them kept here.
    With new_name instead of an id, the person or place is made first (its first picture the portrait)."""
    mod = {"cast": cast, "locations": locations}.get(body.book)
    if not mod:
        raise HTTPException(404, "People or Places only")
    if body.new_name.strip():
        first = next((i for i in body.items if Path(i.file).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")), None)
        try:
            made = mod.BOOK.save({"name": body.new_name.strip(), "role": body.role.strip(),
                                  "portrait": f"job:{first.job}/{first.file}" if first else ""}, c.name)
        except ValueError as e:
            raise HTTPException(400, str(e))
        body.id = made["id"]
    if not mod.BOOK.get(body.id):
        raise HTTPException(404, "no such person or place")
    kinds = {".png": "image", ".jpg": "image", ".jpeg": "image", ".webp": "image", ".gif": "image", ".wav": "audio",
             ".mp3": "audio", ".flac": "audio", ".ogg": "audio", ".mp4": "video", ".webm": "video", ".mov": "video"}
    media = []
    for i in body.items:
        kind = kinds.get(Path(i.file).suffix.lower())
        if not kind or not jobs.output_path(i.job, i.file):
            raise HTTPException(400, f"not a picture, sound or video: {i.job}/{i.file}")
        note = curation.record(i.job, i.file)
        media.append({"src": f"job:{i.job}/{i.file}", "type": kind, "kind": body.kind, "label": (note["title"] or Path(i.file).stem)[:60],
                      "tags": note["tags"], "status": "kept", "note": (note["description"] or "filed from Curate")[:400]})
    try:
        mod.BOOK.add_media(body.id, media, c.name)
        return gallery.curated(curation.update([i.model_dump() for i in body.items], c.name, placed={"book": body.book, "id": body.id, "kind": body.kind}))
    except ValueError as e:
        raise HTTPException(400, str(e))


@api.post("/gallery/delete")
def gallery_delete(body: Curate, c: Caller = Depends(scoped("admin"))):
    """Delete archived files for good. Refused unless every one is archived, and refused
    while any of them (or the run parts that would go with them) is used anywhere."""
    rows = [i.model_dump() for i in body.items]
    results, parts = gallery.delete_plan([curation.key(r["job"], r["file"]) for r in rows])
    used = usage.uses(results + parts)
    if used:
        raise HTTPException(409, {"message": "still in use, so nothing was deleted", "uses": used})
    try:
        return {"deleted": curation.delete(rows, c.name, parts)}
    except ValueError as e:
        raise HTTPException(400, str(e))


@api.get("/gallery/uses")
def gallery_uses(job: str, file: str, c: Caller = Depends(scoped("read-outputs"))):
    """Where one file is used, and the run parts that would go with it if it were deleted."""
    results, parts = gallery.delete_plan([curation.key(job, file)])
    return {"uses": usage.uses(results + parts), "parts": parts}


@api.get("/thumbs/{job_id}/{name:path}")
def thumb_file(job_id: str, name: str, c: Caller = Depends(scoped("read-outputs"))):
    path = gallery.thumb(job_id, name)
    if not path:
        raise HTTPException(404, "no such image")
    return FileResponse(path, headers={"cache-control": "max-age=86400"})


@api.get("/jobs")
def job_list(c: Caller = Depends(scoped("read-outputs"))):
    return jobs.listing()


@api.get("/jobs/{job_id}")
def job_get(job_id: str, c: Caller = Depends(scoped("read-outputs"))):
    job = jobs.get(job_id) if re.fullmatch(r"[0-9a-z-]+", job_id) else None
    if not job:
        raise HTTPException(404, "no such job")
    return job


@api.get("/outputs/{job_id}/{name:path}")
def output_file(job_id: str, name: str, request: Request, c: Caller = Depends(scoped("read-outputs"))):
    path = jobs.output_path(job_id, name)   # sub-folders allowed, each part checked
    if not path:
        raise HTTPException(404, "no such file")
    response = FileResponse(path)
    if str(path).lower().endswith(pages.PAGE_TYPES) and pages.sandboxed_tool(job_id):
        # a model-made page: never in ForgeHorde's own origin (server/forge/pages.py)
        response.headers["Content-Security-Policy"] = pages.policy(f"{request.url.scheme}://{request.url.netloc}")
    return response


@api.get("/jobs/{job_id}/files.zip")
def job_zip(job_id: str, c: Caller = Depends(scoped("read-outputs"))):
    """Every file of a run (results, parts, provenance) in one zip, folders kept."""
    import tempfile
    import zipfile
    from starlette.background import BackgroundTask
    job = jobs.get(job_id) if re.fullmatch(r"[0-9a-z-]+", job_id) else None
    folder = jobs.OUTPUTS / job_id
    if not job or not folder.is_dir():
        raise HTTPException(404, "no such job")
    tmp = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(folder.rglob("*")):
            if f.is_file() and not any(p.startswith(".") for p in f.relative_to(folder).parts):
                z.write(f, f.relative_to(folder).as_posix())
    tmp.close()
    return FileResponse(tmp.name, media_type="application/zip", filename=f"{job_id}.zip",
                        background=BackgroundTask(os.unlink, tmp.name))


@api.get("/places")
def places_list(c: Caller = Depends(scoped("admin"))):
    """Folders the Gallery can save into: [{name, root}]."""
    return [{"name": n, "root": str(p)} for n, p in places.places().items()]


@api.get("/places/{place}/folders")
def places_folders(place: str, path: str = "", c: Caller = Depends(scoped("admin"))):
    """The folders inside place/path, to pick where a file goes."""
    try:
        return places.folders(place, path)
    except ValueError as e:
        raise HTTPException(400, str(e))


class SaveTo(BaseModel):
    job: str
    files: list[str]
    place: str
    path: str = ""
    new_folder: str = ""
    replace: bool = False


@api.post("/places/save")
def places_save(body: SaveTo, c: Caller = Depends(scoped("admin"))):
    """A run's files copied into place/path (and a new folder there), each with its
    provenance beside it. Same names get -2, -3 ... unless replace. Returns {folder, files}."""
    try:
        return places.save(body.job, body.files, body.place, body.path, body.new_folder, body.replace, c.name)
    except ValueError as e:
        raise HTTPException(400, str(e))


# ---- queue control (server/forge/jobs.py) ------------------------------------------

@api.get("/queue")
def queue_view(c: Caller = Depends(scoped("read-outputs"))):
    """Each lane (heavy, light): paused or not, the running job, and the waiting line in run
    order with estimated start (starts_in_s) and run time (takes_s) from past runs."""
    return jobs.queue()


@api.get("/queue/overnight")
def overnight_view(c: Caller = Depends(scoped("read-outputs"))):
    """The overnight window (settings overnight_window, e.g. 23:00-07:00; null = any time),
    whether it is open now, how many overnight jobs wait, and the last morning summary
    ({opened, closed, ran, waiting, counts}) written when the window closed."""
    return jobs.overnight()


class PauseIn(BaseModel):
    paused: bool


@api.post("/queue/{lane}/pause")
def queue_pause(lane: str, body: PauseIn, c: Caller = Depends(scoped("run-tools"))):
    """Pause a lane (the running job finishes, nothing new starts) or resume it."""
    try:
        return jobs.pause(lane, body.paused, c.name)
    except ValueError as e:
        raise HTTPException(400, str(e))


class PriorityIn(BaseModel):
    priority: str   # urgent, normal, overnight


@api.post("/jobs/{job_id}/priority")
def job_priority(job_id: str, body: PriorityIn, c: Caller = Depends(scoped("run-tools"))):
    job = jobs.set_priority(job_id, body.priority, c.name) if re.fullmatch(r"[0-9a-z-]+", job_id) else None
    if not job:
        raise HTTPException(400, "only a queued job's priority can change: urgent, normal or overnight")
    return {"id": job_id, "priority": job["priority"]}


class MoveIn(BaseModel):
    where: str   # top, bottom, up, down (within its priority)


@api.post("/jobs/{job_id}/move")
def job_move(job_id: str, body: MoveIn, c: Caller = Depends(scoped("run-tools"))):
    job = jobs.move(job_id, body.where, c.name) if re.fullmatch(r"[0-9a-z-]+", job_id) else None
    if not job:
        raise HTTPException(400, "only a queued job moves: top, bottom, up or down")
    return {"id": job_id}


class CancelManyIn(BaseModel):
    collection: str | None = None
    label: str | None = None   # cancels queued jobs whose label starts with this


@api.post("/jobs/cancel")
def jobs_cancel_many(body: CancelManyIn, c: Caller = Depends(scoped("run-tools"))):
    """Cancel every queued job in a collection, or whose label starts with the given text."""
    try:
        return {"cancelled": jobs.cancel_many(c.name, body.collection, body.label)}
    except ValueError as e:
        raise HTTPException(400, str(e))


@api.post("/jobs/{job_id}/cancel")
def job_cancel(job_id: str, c: Caller = Depends(scoped("run-tools"))):
    job = jobs.cancel(job_id, c.name) if re.fullmatch(r"[0-9a-z-]+", job_id) else None
    if not job:
        raise HTTPException(400, "only queued or running jobs can be cancelled")
    return {"cancelled": job_id}


@api.put("/jobs/{job_id}")
def job_edit(job_id: str, body: ToolRun, c: Caller = Depends(scoped("run-tools"))):
    """Change a queued tool run before it starts (a typo in the prompt): inputs, collection and
    label, checked as at submit. It keeps its place and priority (body.priority is ignored)."""
    if not re.fullmatch(r"[0-9a-z-]+", job_id):
        raise HTTPException(400, "bad job id")
    try:
        return tools.edit(job_id, body.inputs, c.name, body.collection, body.label, body.person)
    except ValueError as e:
        raise HTTPException(400, str(e))


@api.delete("/jobs/{job_id}")
def job_delete(job_id: str, c: Caller = Depends(scoped("run-tools"))):
    job = jobs.get(job_id) if re.fullmatch(r"[0-9a-z-]+", job_id) else None
    if not job or job["status"] in ("queued", "running"):
        raise HTTPException(400, "only finished jobs can be deleted (cancel it first)")
    (jobs.JOBS / f"{job_id}.json").unlink()
    shutil.rmtree(jobs.OUTPUTS / job_id, ignore_errors=True)
    return {"deleted": job_id}


# ---- bench --------------------------------------------------------------------

@api.get("/bench/tasks")
def bench_tasks(c: Caller = Depends(caller)):
    return bench.public()


class BenchRun(BaseModel):
    task: str
    models: list[str]
    run_tests: bool = True
    think: bool = False


@api.post("/bench/run")
def bench_run(body: BenchRun, c: Caller = Depends(scoped("run-tools"))):
    try:
        return bench.submit(body.task, body.models, c.name, body.run_tests, body.think)
    except ValueError as e:
        raise HTTPException(400, str(e))


@api.get("/bench/runs")
def bench_runs(c: Caller = Depends(scoped("read-outputs"))):
    return bench.runs()


@api.get("/bench/suites")
def bench_suites(c: Caller = Depends(scoped("read-outputs"))):
    """Runs of every task: a scoreboard per model (tests passed, speed, time)."""
    return bench.suites()


@api.get("/bench/runs/{run_id}")
def bench_run_get(run_id: str, c: Caller = Depends(scoped("read-outputs"))):
    run = bench.run(run_id)
    if not run:
        raise HTTPException(404, "no such run")
    return run


# ---- Moddable model ladder, corpus and evaluations ----------------------------------------

@api.get("/ladder")
def ladder_get(c: Caller = Depends(scoped("read-outputs"))):
    """Steps towards a model on Moddable's own data, each done or not, with evidence."""
    return ladder.ladder()


@api.get("/corpus")
def corpus_list(c: Caller = Depends(scoped("read-outputs"))):
    return [corpus.summary(n) for n in corpus.names()]


@api.get("/corpus/{name}/search")
def corpus_search(name: str, q: str = "", repo: str | None = None, kind: str | None = None,
                  flagged: bool = False, limit: int = 40, c: Caller = Depends(scoped("read-outputs"))):
    """Documents containing every word of q (all documents when q is empty), with a snippet."""
    try:
        return corpus.search(name, q, repo, kind, flagged, min(limit, 200))
    except ValueError as e:
        raise HTTPException(404, str(e))


@api.get("/corpus/{name}/doc")
def corpus_doc(name: str, id: str, c: Caller = Depends(scoped("read-outputs"))):
    try:
        return corpus.document(name, id)
    except ValueError as e:
        raise HTTPException(404, str(e))


@api.post("/corpus/{name}/embed")
def corpus_embed(name: str, c: Caller = Depends(scoped("run-tools"))):
    """Queue the embedding index for a corpus (heavy job), for hybrid search."""
    try:
        return retrieve.submit_index(name, c.name)
    except ValueError as e:
        raise HTTPException(400, str(e))


@api.get("/reviews")
def review_list(open: bool = False, c: Caller = Depends(scoped("read-outputs"))):
    """Things waiting on the owner, and decisions already made (newest first)."""
    return reviews.listing(open)


class ReviewIn(BaseModel):
    title: str
    question: str
    links: list[dict] = []


@api.post("/reviews")
def review_add(body: ReviewIn, c: Caller = Depends(scoped("run-tools"))):
    """Ask the owner to review or decide something; links point inside ForgeHorde."""
    try:
        return reviews.add(body.title, body.question, body.links, c.name)
    except ValueError as e:
        raise HTTPException(400, str(e))


class Decision(BaseModel):
    status: str
    note: str = ""


@api.post("/reviews/{review_id}")
def review_decide(review_id: str, body: Decision, c: Caller = Depends(scoped("admin"))):
    """The owner's decision: approved, or changes (with a note). Admin scope: no agent decides."""
    try:
        return reviews.decide(review_id, body.status, body.note, c.name)
    except ValueError as e:
        raise HTTPException(400, str(e))


@api.get("/history")
def score_history(c: Caller = Depends(scoped("read-outputs"))):
    """Every eval and bench score by date, and each corpus's size per build."""
    return history.build()


@api.get("/evals")
def eval_sets(c: Caller = Depends(scoped("read-outputs"))):
    """Evaluation sets with their check result and each model's latest score."""
    return evals.sets()


@api.get("/evals/{name}")
def eval_detail(name: str, c: Caller = Depends(scoped("read-outputs"))):
    """Every question with each model's latest reply."""
    try:
        return evals.detail(name)
    except ValueError as e:
        raise HTTPException(404, str(e))


class EvalRun(BaseModel):
    models: list[str]
    retrieval: bool = False
    search: str = "words"


@api.post("/evals/{name}/run")
def eval_run(name: str, body: EvalRun, c: Caller = Depends(scoped("run-tools"))):
    """Queue a run of the set for each model (a job): closed book, or with retrieval
    (each question sent with the corpus passages a word search ranks top)."""
    try:
        return evals.submit(name, body.models, c.name, body.retrieval, body.search)
    except ValueError as e:
        raise HTTPException(400, str(e))


# ---- search ------------------------------------------------------------------

@api.get("/search")
def search_all(q: str = "", c: Caller = Depends(scoped("read-outputs"))):
    """Every word of q, across research cards and trial records, roadmap, tools, bench,
    evals, jobs, reviews, conversations and docs: [{kind, title, snippet, href}]."""
    return search.search(q[:200])


# ---- research cards and roadmap ---------------------------------------------



# ---- keys and audit (admin) -------------------------------------------------

class KeyIn(BaseModel):
    name: str = Field(min_length=2, max_length=40)
    scopes: list[str]


@api.get("/keys")
def key_list(c: Caller = Depends(scoped("admin"))):
    return {"scopes": keys.SCOPES, "keys": keys.listing()}


@api.post("/keys")
def key_create(body: KeyIn, c: Caller = Depends(scoped("admin"))):
    """The key is in this response only. It is also saved in the Keychain as forge-agent-<name>."""
    try:
        return {"name": body.name, "key": keys.create(body.name, body.scopes), "keychain": f"forge-agent-{body.name}"}
    except ValueError as e:
        raise HTTPException(400, str(e))


@api.delete("/keys/{name}")
def key_revoke(name: str, c: Caller = Depends(scoped("admin"))):
    try:
        keys.revoke(name)
    except ValueError as e:
        raise HTTPException(404, str(e))
    return {"revoked": name}


@api.get("/audit")
def audit_log(limit: int = 200, c: Caller = Depends(scoped("admin"))):
    return audit.tail(min(limit, 2000))


@api.get("/logs")
def logs(limit: int = 300, level: str | None = None, c: Caller = Depends(scoped("admin"))):
    """Events (jobs, errors) newest first; level = info, warn or error."""
    return events.tail(min(limit, 3000), level)

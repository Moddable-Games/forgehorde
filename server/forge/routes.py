"""The REST API (/api/...). Documented in docs/API.md and live at /api/docs."""
import asyncio
import json
import os
import re
import shutil
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from . import audit, backends, brands, isf, bench, design_layers, design_out, design_trace, design_psd, design_render, designs, fonts, gallery, conversations, corpus, evals, films, events, history, jobs, keys, lmms, lmms_export, lmms_import, memory, overview, pages, pixelfx, places, retrieve, reviews, search, songs, sprites, tools, uploads, wam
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
            "waiting": len(reviews.listing(True)),   # reviews waiting on the owner: the badge by the logo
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
    convo["messages"].append(asked)

    async def stream():
        yield json.dumps({"conversation": convo["id"]}) + "\n"
        if asked.get("sources"):
            yield json.dumps({"sources": asked["context"], "search": asked["search"], "corpus": body.corpus}) + "\n"
        answer = {"content": "", "thinking": "", "stats": {}}
        try:
            async for piece in backends.chat(body.model, conversations.prompt_messages(convo), body.options, body.think):
                backends.absorb(answer, piece)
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


@api.post("/tools/{tool_id}/run")
def tool_run(tool_id: str, body: ToolRun, c: Caller = Depends(scoped("run-tools"))):
    try:
        return tools.submit(tool_id, body.inputs, c.name, body.collection, body.label)
    except ValueError as e:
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


@api.post("/sprites/{sid}/render")
async def sprite_render(sid: str, request: Request, c: Caller = Depends(scoped("run-tools"))):
    """The sprite kept in the Gallery: its animation as a GIF (or its one frame as a PNG) in
    the body, plus the stored sheet. Returns {job, files}."""
    try:
        return sprites.publish(sid, await request.body(), c.name)
    except ValueError as e:
        raise HTTPException(400, str(e))


@api.delete("/sprites/{sid}")
def sprite_delete(sid: str, c: Caller = Depends(scoped("run-tools"))):
    try:
        return {"deleted": sprites.delete(sid)}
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


def _song(sid):
    song = songs.get(sid) if re.fullmatch(r"[a-z0-9-]{4,40}", sid or "") else None
    if not song:
        raise HTTPException(404, "no such song")
    return song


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
    returns {job, files} (an MP3 and the WAV)."""
    try:
        return songs.publish(sid, await request.body(), c.name)
    except ValueError as e:
        raise HTTPException(400, str(e))


@api.delete("/songs/{sid}")
def song_delete(sid: str, c: Caller = Depends(scoped("run-tools"))):
    try:
        return {"deleted": songs.delete(sid)}
    except ValueError as e:
        raise HTTPException(400, str(e))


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
async def film_render(fid: str, request: Request, c: Caller = Depends(scoped("run-tools"))):
    """A render of the film made in the Video editor (WebM bytes as the body) into the
    Gallery: returns {job, files} (the WebM and an MP4 copy)."""
    try:
        return films.publish(fid, await request.body(), c.name)
    except ValueError as e:
        raise HTTPException(400, str(e))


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
def design_save(body: DesignIn, c: Caller = Depends(scoped("run-tools"))):
    """Create (no id) or replace a design. A base_rev older than the stored one is refused
    with 409, as for the other editors' documents."""
    try:
        return designs.save(body.design, c.name, body.base_rev)
    except designs.Conflict as e:
        raise HTTPException(409, {"message": str(e), "rev": e.stored.get("rev"), "by": e.stored.get("by")})
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(400, f"bad design: {e}")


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
                  marks: bool = True, all: bool = False, c: Caller = Depends(scoped("read-outputs"))):
    """The design as a file: format png, jpeg, webp, pdf, print (PDF/X-4 in CMYK), svg or psd;
    page by id or index (default the first); all=true puts every page in one PDF.
    Notes on what will differ come back in the X-Forge-Notes header (JSON)."""
    try:
        data, name, mime, notes = design_out.export(_design(did), format, page, scale, dpi, marks, all)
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
def gallery_list(c: Caller = Depends(scoped("read-outputs"))):
    return gallery.listing()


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


@api.post("/jobs/{job_id}/cancel")
def job_cancel(job_id: str, c: Caller = Depends(scoped("run-tools"))):
    job = jobs.cancel(job_id, c.name) if re.fullmatch(r"[0-9a-z-]+", job_id) else None
    if not job:
        raise HTTPException(400, "only queued or running jobs can be cancelled")
    return {"cancelled": job_id}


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


# ---- overview, corpus and evaluations ----------------------------------------

@api.get("/overview")
def overview_get(c: Caller = Depends(scoped("read-outputs"))):
    """Every project with its tools, trials, roadmap steps, corpus, evaluation scores and open issues."""
    return overview.build()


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

@api.get("/research")
def research(c: Caller = Depends(caller)):
    return [json.loads(p.read_text()) for p in sorted((CATALOG / "research").glob("*.json"))]


@api.get("/roadmap")
def roadmap(c: Caller = Depends(caller)):
    return json.loads((CATALOG / "roadmap.json").read_text())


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

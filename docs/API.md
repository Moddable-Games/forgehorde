# REST API

Base URL `http://127.0.0.1:8765`. The live, generated reference (every route and body) is at `/api/docs`.

## Authentication

Send a key on every call:

```
Authorization: Bearer forge_...
```

Keys are made on the Keys page or with `bin/forge-key new <name> <scopes>`. A key is shown once and saved in the macOS Keychain as `forge-agent-<name>`. Read it back where it is used, never into a file, and hand it to curl as a header file (`-H @<(...)`) rather than on the command line, so it never shows in the process list:

```
KEY="$(security find-generic-password -s forge-agent-<name> -w)"
curl -H @<(printf 'Authorization: Bearer %s\n' "$KEY") http://127.0.0.1:8765/api/models
```

Scopes:

| Scope | Allows |
|---|---|
| `chat` | list models, chat, edit and delete conversations, read and save prompts |
| `run-tools` | start tool jobs and bench runs, delete finished jobs |
| `read-outputs` | jobs, output files, conversations, bench runs |
| `admin` | make and revoke keys, read the audit log |

No key: 401. Missing scope: 403 with the scope named. Every call, allowed or not, is written to the audit log (who, how, what, status, time; never the request body).

## Routes

| Method and path | Scope | Does |
|---|---|---|
| `GET /api/status` | any | version, you and your scopes, model and tool counts, the queue, memory (in use, swap, models held) |
| `GET /api/models` | chat | `[{id, backend, name, size_gb, params, quant}]`; ids look like `ollama:qwen3.5:9b`, `mlx:mlx-community/Qwen3.5-9B-4bit`, `colibri:qwen36-q4km` or `remote:<server>:<model>` (docs/START.md, `remote_servers`) |
| `POST /api/models/download` | run-tools | `{model: "mlx:<repo>" \| "ollama:<name>"}` or `{repo: "<owner>/<name>", files?: [...]}` (any Hugging Face repo, or only the listed files of it), optional `heavy: false` for the light lane -> a download job, progress in its log (chat never downloads by itself) |
| `POST /api/chat` | chat | streams NDJSON (below) |
| `GET /api/conversations` | read-outputs | saved conversations, newest first |
| `GET /api/conversations/{id}` | read-outputs | one conversation with every message |
| `PATCH /api/conversations/{id}` | chat | `{title?, system?}` |
| `DELETE /api/conversations/{id}` | chat | delete |
| `GET /api/prompts` | chat | saved system prompts: shipped ones, then yours (`mine: true`) |
| `POST /api/prompts` | chat | `{name, text}` -> save a system prompt (same name replaces it) |
| `DELETE /api/prompts/{id}` | chat | delete one of yours (shipped prompts stay: 404) |
| `GET /api/tools` | any | tool manifests (inputs, choices, outputs, licence) |
| `POST /api/uploads` | run-tools | the image's bytes as the body (PNG, JPEG, WebP, GIF, up to 25 MB) -> `{id}` for an image input |
| `GET /api/uploads/{id}` | read-outputs | an uploaded image |
| `POST /api/tools/{id}/run` | run-tools | `{inputs: {...}, collection?, label?}` -> the queued job; image and audio inputs take an upload id or `job:<job id>/<file>`; `collection` (a trial, a batch) and `label` (this run's place in it) group runs on the Gallery page; `person` (a People id, on tools with `"people": true`) records who the run draws and refuses inputs that break their rules (gendered words for a neutral character, a hidden face guarded neither in the prompt nor in Avoid) |
| `GET /api/recipes` | any key | recipes: chains of tools for a batch, with steps and `needs` (what each item must have: `file` kind, `text`, `person`) |
| `PUT /api/recipes`, `DELETE /api/recipes/{id}` | run-tools | `{recipe: {id?, name, description, steps}}`; a step is `{tool, name?, inputs?, takes?, result?, approve?, person_media?, hidden_face?}` (all explained in `server/forge/recipes.py`). Shipped recipes stay; saving one under its id makes your own copy |
| `POST /api/recipes/{id}/run` | run-tools | `{items: [{label?, file?, text?, person?}], collection?, priority?}` -> the run; every step is an ordinary job, queued when the step before it is settled |
| `GET /api/recipe-runs`, `GET /api/recipe-runs/{id}` | read-outputs | runs and their cells (item by step: `state`, `job`, `files`, `pick`, `error`); `?waiting=true`: only runs with something to approve |
| `POST /api/recipe-runs/{id}/decide` | admin | `{item, step, action: approve\|reject\|again, pick?}`, counted from 0; with run-tools a failed step can be tried again, nothing else |
| `POST /api/recipe-runs/{id}/stop`, `DELETE /api/recipe-runs/{id}` | run-tools | cancel what is queued and running; forget a finished run (its files stay) |
| `GET /api/sprites` | read-outputs | Sprite editor documents, newest first: `{id, name, width, height, fps, frames, layers, rev, by, updated}` |
| `GET /api/sprites/{id}` | read-outputs | one sprite: `layers` (bottom to top: `{id, name, visible, opacity}`), `frames` (`{cels: {<layer id>: PNG data URL}, ms?}`, a missing cel is empty; `ms` 10-10000 overrides fps), `tags` (`[{name, from, to}]` frame indexes), `palette`, `rev`, `sheet` (frames flattened in one row) |
| `GET /api/sprites/{id}/sheet.png` | read-outputs | that sheet as a PNG |
| `PUT /api/sprites` | run-tools | `{sprite, base_rev?}`: create (no `id`) or replace; a `base_rev` older than the stored rev is refused with 409, so edits from the page and from agents never overwrite each other unseen. Open editors follow saves made elsewhere within a few seconds |
| `GET /api/jobs/{id}/files.zip` | read-outputs | every file of a run (results, parts, provenance sidecars) in one zip |
| `GET /api/places` | admin | folders the Gallery can save into: `[{name, root}]` (settings `save_places`; default Web projects, Desktop, Downloads, Documents) |
| `GET /api/places/{place}/folders?path=` | admin | `{place, path, folders, files}`: the folders inside one (hidden and build folders left out) |
| `POST /api/places/save` | admin | `{job, files, place, path, new_folder?, replace?}`: copy a run's files into that folder (and a new folder there), each with `<file>.provenance.json` beside it; same names get `-2`, `-3` unless `replace`. Returns `{folder, files}` |
| `DELETE /api/sprites/{id}` | run-tools | delete a sprite |
| `POST /api/sprites/{id}/render` | run-tools | body: the sprite's animation as a GIF (or one frame as a PNG), made by the editor; kept as a finished Gallery job (tool `sprite-editor`, collection Sprites) with the stored sheet PNG beside it. No body: the server makes it from the stored sprite with the editor's own code (headless browser, about 2 s). Returns `{job, files}` |
| `GET /api/songs` | read-outputs | Audio editor songs, newest first: `{id, name, bpm, bars, tracks, rev, by, updated}` |
| `GET /api/songs/{id}` | read-outputs | one song: `bpm`, `bars`, `loop` (`[start beat, end beat]` or null), `tracks` (top to bottom: `{id, name, kind: audio|notes, gain 0-2, pan -1..1, mute, solo}`; audio tracks have `clips` `{id, src: "job:<job>/<file>"|"upload:<id>", at (beat), offset, length (seconds of the sound)}`, notes tracks have `synth` `{wave, attack, release, cutoff}` and `notes` `{t, d (beats), p (MIDI pitch), v 0-1}`; a notes track played by a WAM instrument has `wam` `{plugin, state, label}`, its recorded keys in `sampler.keys` and its render, if made, as `stem` with `from: "wam"`) |
| `PUT /api/songs` | run-tools | `{song, base_rev?}`: create (no `id`) or replace; a `base_rev` older than the stored rev is refused with 409, as for sprites |
| `DELETE /api/songs/{id}` | run-tools | delete a song |
| `POST /api/songs/import-lmms?name=` | run-tools | an LMMS project (`.mmp` or `.mmpz` bytes as the body) saved as a new song: instrument tracks become notes tracks (beat and bassline tracks unrolled onto the timeline), with a `sampler` from their sample (`{src, orig, path, base, amp, loop, start, end, lstart, reverse, detune, step, env?, filter?}`, LMMS's sample player) or, for instruments the browser cannot play (soundfonts, ZynAddSubFX, LMMS's synths), `{keys: {"<pitch>": src}, baked: true}` from LMMS playing each used key once (cached); `chord` and `arp` as settings; `effects` (`{id, type, on, wet, params}`: LMMS's built-in effects and the closest match for LADSPA ones, others kept for LMMS as type `lmms`) and `automation` (`gain`, `pan`: points `{t, v, c: step|linear|smooth}`); sample tracks become audio tracks; `lmms` keeps the original project so it can be written back. Returns the song plus `warnings` and `missing` (`[{orig, tracks, blocked?}]`: samples not found; `blocked` = there but macOS refuses to let ForgeHorde read it) |
| `POST /api/songs/from-sound` | run-tools | `{src, name?, stems?: "4"\|"6", bpm?}`: a finished sound (`job:<job>/<file>` or an upload id) as a new song to edit note by note: the stem split tool splits it, the To notes tool turns each stem into notes (Dettato; the drum pass for drums) and cuts a sample of the stem's own sound (one clean note, or one hit per drum) that plays them; each stem stays on its track as `stem` (off), the whole sound as a muted audio track. Tempo: `bpm`, else the Music tool's own for its sounds, else the drums'. Returns a task (`GET /api/lmms/tasks/{id}`) whose result is `{song, name, tracks, bpm, stems_job, notes_jobs}` |
| `GET /api/drumkits` | read-outputs | drum banks for the Audio editor's drum machine: `{roles, banks: [{id, name, from, sounds: {role: [{key, name}]}, default: {role: key}}]}`. LMMS's factory drums as four kits (Standard, Acoustic, Hip-hop, Electro) and every pack in the sample folders (`GET /api/lmms`) holding at least a kick, a snare and a hat, sorted by file name into kick, snare, clap, closed and open hat, low and high tom, ride, rim, percussion; loops and files over 4 s left out |
| `POST /api/drumkits/load` | run-tools | `{keys: [...]}` (at most 64): those bank sounds as uploads, `{key: "upload:<id>"}`; a drum track's slots point at them (`sampler.keys`), with `pick: {key, name}` and the track's `drum.bank` saying where they came from |
| `GET /api/lmms` | read-outputs | LMMS on this machine: `{binary, folders: [{path, from, removable}]}`: where samples are looked for, in order (folders added here, settings `lmms.sample_dirs`, LMMS's own settings in ~/.lmmsrc.xml, its factory samples, ~/Documents/lmms/samples); settings `lmms.binary` points at another LMMS |
| `POST /api/lmms/folders` | admin | `{place, path}`: add a folder (in a save place) to look for samples in |
| `DELETE /api/lmms/folders` | admin | `{path}`: stop looking in an added folder |
| `POST /api/songs/{id}/lmms/relink` | run-tools | `{place?, path?}`: look again for the song's missing samples (sample folders, plus that folder and its sub-folders); returns `{found, missing, rev}` |
| `GET /api/songs/{id}/lmms/export` | read-outputs | the song as an LMMS project (.mmp attachment, samples by full path); a song that came from LMMS is written over its original project, so its instruments, mixer and other automation stay; header `X-Warnings` lists what LMMS will not get |
| `POST /api/songs/{id}/lmms/save` | admin | `{place, path, name, replace}`: the .mmp saved into a folder, samples LMMS would not find copied into "<name> samples" beside it; the song remembers the file; returns `{file, warnings}` |
| `POST /api/songs/{id}/lmms/reload` | run-tools | read the song again from the LMMS file it was saved to (after editing it in LMMS), keeping its id and name; returns the song with `{warnings, missing}` |
| `POST /api/songs/{id}/lmms/render` | run-tools | LMMS renders the song into the Gallery (collection Songs), the .mmp kept beside it; returns a task |
| `POST /api/songs/{id}/lmms/stems` | run-tools | `{tracks?}`: LMMS renders each track on its own; each gets `stem {src, gain, on}`, which the editor plays in place of its notes when `on`; returns a task |
| `GET /api/lmms/tasks/{id}` | read-outputs | a render or stems task: `{what, status: running|done|failed, message, result}` |
| `POST /api/songs/{id}/render` | run-tools | a WAV mix of the song (body) kept in the Gallery as a finished job (collection Songs) with an MP3 copy. No body: the server mixes the stored song as the Audio editor does (its effects and WAM stems included); returns `{job, files}`. The job's result keeps the song's id and `bpm`, so a film can take its tempo |
| `GET /api/films` | read-outputs | Video editor films, newest first: `{id, name, width, height, length, tracks, rev, by, updated}` |
| `GET /api/films/{id}` | read-outputs | one film: `width`, `height`, `fps`, `length` (seconds), `background`, `tracks` (top to bottom, the top visual track in front: `{id, name, kind: visual|audio, hidden, mute, clips}`). Clips: `{id, type, at, length}` in seconds. Visual (`image`, `video`, `text`) also `from`/`to` `{x, y (px from the frame centre), scale, opacity, rotate}`, `ease` (linear, in, out, in-out), `fade_in`, `fade_out`; `image`/`video` `src` and `fit` (cover, contain, none); `video` `offset`, `loop`, `rate`; `text` `text`, `font`, `size`, `weight`, `colour`, `align`, `spacing`, `shadow`, `box` (`{colour, pad, radius}`: a band behind the words); `image`/`video` `panel` (`{x, y, w, h}` in frame pixels from the top left, `border` (default 8, 0 for none), `colour`, `fill`, `pop` (seconds it takes to spring in)): the picture fits that box instead of the frame and is clipped to it, `from`/`to` moving and zooming it inside, for comic-book layouts; `effect` `plugin` (an ISF filter or generator id from `GET /api/plugins/isf`) and `params`, applied to every track below it, opacity as its strength, `sound` (the sound track an effect with sound inputs listens to; none: all). Picture, video and text clips take `blend` (normal, multiply, screen...). `gif` on the film (a width in pixels, films up to 30 s) adds a GIF to its renders. `transition` clips (`plugin` an ISF transition, `params`) span a cut on the tracks below: the picture before the clip's middle into the one after it over the clip's length. Effect and transition clips may animate their settings with `keys`: `[{t (seconds into the clip), params, ease: linear\|in\|out\|in-out\|hold}]` sorted by `t`, at most 64; numbers, colours and points move from key to key along the earlier key's ease, on/off and choices switch at the next key, and `params` holds whatever no key sets. Audio clips: `src`, `offset`, `gain`, `fade_in`, `fade_out`. `src` is `job:<job>/<file>` (parallax layers included) or `upload:<id>` |
| `PUT /api/films` | run-tools | `{film, base_rev?}`: create (no `id`) or replace; a stale `base_rev` is refused with 409. When an effect layer, or anything under one, changed, the effects are baked before this returns (as the editor's Save; a few seconds each) and the answer's `rev` and `baked` say so; `?bake=false` skips it. A film may carry a tempo, `bpm` (20-300) and `beat0` (the first beat, s), for beat lines, snapping and beat modulators. An effect or transition clip may carry `mods` (at most 8; js/fx/mods.js), each moving one number setting on top of its keys by `depth` (-1 to 1, a share of the setting's range): `{param, source: "beat", shape: pulse/saw/sine/square, every: beats 0.25-8, release: beats, depth}` or `{param, source: "sound", track: <sound track id>, band: all/low/mid/high, depth}` (the track's loudness in that band) |
| `POST /api/designs/{id}/bake` | run-tools | bakes every effect layer whose picture is missing or out of date; returns `{baked, rev}` |
| `POST /api/films/{id}/render` | run-tools | a WebM recording of the film (body) kept in the Gallery as a finished job (collection Films) with an H.264 MP4 copy; the provenance lists every source; returns `{job, files}`. The Video editor's "Render to Gallery" draws it frame by frame (WebCodecs: VP9 and Opus, faster than real time for pictures, about real time for films full of video; real-time recording only where WebCodecs is missing) and brings the sound to the film's loudness target (`master.lufs`), a true-peak limiter holding it at -1 dBTP. No body: the server renders the stored film the same way. Every render is checked with ffmpeg (frame count, black stretches, two seconds or more of silence where a sound clip plays, loudness against the target, how hard the limiter worked) and the answer carries `checks: [{check, ok, said}]`; a film with a caption track (a visual track with `captions: true`, its text clips) also gets `.srt` and `.vtt` subtitles. A sound track may duck under another: `duck: {under, amount, threshold, release}` |
| `POST /api/films/{id}/from-design` | run-tools | `{base_rev?}`: a film made from a design brought up to date with it; changed layers are drawn again and the film's own movement stays; returns `{film, notes}` |
| `POST /api/films/{id}/frames` | run-tools | frames of the film as PNGs plus a contact sheet (every frame with its time in a grid), drawn as the render draws them, kept in the Gallery (collection Films): `{times: [s...]}` or `{count: n}` (default 12, spread over the film; at most 48); returns `{job, files}` (the sheet first) |
| `GET /api/films/{id}/versions` | read-outputs | every earlier save of the film, newest first: `[{rev, by, updated, name, length, clips}]` (200 kept per film) |
| `GET /api/films/{id}/versions/{rev}` | read-outputs | one earlier save as it was; to restore it, PUT it to `/api/films` with `base_rev` = the current rev |
| `DELETE /api/films/{id}` | run-tools | delete a film |
| `GET /api/design-presets` | read-outputs | page sizes for new designs (`presets`: `{id, group, name, width, height, print}` in points; screen sizes are pixels), `bleed` (8.504 pt = 3 mm), `dpi` (300) and export `formats` |
| `GET /api/designs` | read-outputs | Design editor designs, newest first: `{id, name, description, set, tags, pages, rev, by, updated}` |
| `GET /api/designs/sets` | read-outputs | the sets designs are grouped in: `[{set, designs}]` |
| `GET /api/designs/{id}` | read-outputs | one design: `pages` (`{id, name, width, height (points), print, bleed, background, layers}`), `colours` (brand swatches). Layers bottom to top, each `{id, type, name, hidden, locked, x, y, w, h, rotate, opacity, blend, effects}`; `image` adds `src` (`job:<job>/<file>` or `upload:<id>`), `fit` (fill, cover, contain), `flip`; `text` adds `text`, `font` (PostScript name, see `/api/fonts`), `size`, `fill`, `align` (left, centre, right), `line`, `spacing`; `shape` adds `shape` (rect, ellipse, line, path), `fill`, `stroke`, `stroke_width`, `radius`, `d` + `view` for paths; `vector` adds `paths` (`[{d, fill}]`) and `view`; `group` adds `layers` (page coordinates); `effect` (top level only) adds `plugin` (an ISF filter or generator), `params`, `time` (the moment shown) and covers the page: it filters everything under it. Effects are drawn in the browser, so exports use `baked` (the picture the editor saves of the page with the effect, `baked_key` naming what it was made from); the print check warns when an effect has none. A fill is a colour (`#rrggbb` or `#rrggbbaa`) or `{type: linear|radial, angle, stops: [[0-1, colour]...]}`; effects `{type: shadow|glow|blur, colour, size, x, y, opacity}`; blends are CSS's 16 |
| `PUT /api/designs` | run-tools | `{design, base_rev?}`: create (no `id`) or replace (`description`, `set` and `tags` are kept with it); a stale `base_rev` is refused with 409. When an effect layer, or anything under one, changed, the effects are baked before this returns (as the editor's Save; a few seconds each) and the answer's `rev` and `baked` say so; `?bake=false` skips it |
| `POST /api/designs/{id}/bake` | run-tools | bakes every effect layer whose picture is missing or out of date; returns `{baked, rev}` |
| `DELETE /api/designs/{id}` | run-tools | delete a design |
| `GET /api/designs/{id}/export?format=&page=&scale=&dpi=&marks=&all=` | read-outputs | the file: `png`, `jpeg`, `webp` (scale pixels per point; print pages default to 300 dpi), `pdf` (vectors and text kept, screen colours), `print` (PDF/X-4, CMYK with the print profile, bleed, TrimBox/BleedBox, crop marks unless `marks=false`; transparent parts flattened at 300 dpi, text and shapes stay vector), `svg` (one page, fonts subset inline, effects as SVG filters), `psd` (one page, a pixel layer per layer with its opacity, blend and name). `all=true` puts every page in one PDF; `below=<layer id>` draws only the layers under that one (what an effect sees). Header `X-Forge-Notes` lists what will differ |
| `POST /api/designs/{id}/keep` | run-tools | `{format, page?, scale?, dpi?, marks?, all?}`: the export kept in the Gallery (tool `design-editor`; collection: the design's `set`, else Designs; title, description and tags from the design, still in the inbox); PDF, SVG and PSD carry a PNG preview. Returns `{job, files, notes}` |
| `POST /api/designs/{id}/film` | run-tools | `{page?, seconds?}`: the page as a new film, one clip per layer in place (`layer`, `home`), ISF effect layers as effect clips; returns the film. MCP: `animate_design` |
| `GET /api/scripts/{id}/plan` | read-outputs | a comic script read as pages, panels and lines, with the designs built from it |
| `POST /api/scripts/{id}/pages` | run-tools | the script's pages as a new design, lettered and linked: `{id, rev, notes}` |
| `POST /api/designs/{id}/script` | run-tools | `{script?}`: bring a comic design and its script together line by line, both ways; `script` links a design that has none. Returns `{notes, design_rev, script_rev, script_id}` |
| `GET /api/designs/{id}/proof?page=&scale=` | read-outputs | PNG of the page through the print profile and back (how CMYK printing will show it) |
| `GET /api/designs/{id}/check` | read-outputs | `[{page, layer, name, level: bad|warn|note, message}]`: pictures under 150/300 dpi on print pages, stretched pictures, missing or non-embeddable fonts, effects that become pictures in print |
| `POST /api/designs/import?name=` | run-tools | a Photoshop file (PSD bytes as the body, up to 400 MB) as a new design: pixel, shape and smart-object layers as pictures, groups, opacity, blends and visibility kept; type layers as text when the font is installed (else a picture). 150 dpi or more becomes a print page. Returns `{id, rev, warnings}` |
| `POST /api/designs/from-job/{job}` | run-tools | a finished Picture to layers job (tool `design-layers`) as a new design named after the job's label: background and subject as picture layers, each paragraph a text layer whose font is chosen by comparing letters drawn in about 30 installed families with the picture's own; size, colour, alignment, line spacing and glow matched. Returns `{id, rev, notes}` (the font per paragraph and how much its letters overlap) |
| `POST /api/designs/trace` | run-tools | body `{layer, detail}` (a picture layer as it is in the design; detail low, medium or high): the picture traced into a vector layer (VTracer) in the same place. Returns `{layer, shapes}`; nothing is saved |
| `GET /api/plugins/isf` | read-outputs | ISF effects for the Video and Design editors (`plugins/isf/<pack>`; see `plugins/README.md`): `[{id, name, pack, author, licence, source, description, categories, inputs, kind: filter\|generator\|transition, persistent, audio, imports}]`. Effects listed in a pack's `browser.json` skip list are left out |
| `GET /api/plugins/isf/{pack}/{name}.{fs,vs,png,jpg}` | read-outputs | an effect's shader source, or a picture it ships with |
| `GET /api/plugins/wam` | read-outputs | WAM instruments for the Audio editor (`plugins/wam/catalogue.json`): `[{id, name, api: wam1\|wam2, about, author, licence, source, installed, frame}]`; install with `plugins/wam/install.py`. The instruments are served to sandboxed frames from `/wam/` (no key, no API access) |
| `GET /api/designs/templates` | read-outputs | starter templates (social card, square post, story, A3 poster, A5 flyer) and designs saved with `"template": true`: `[{id, name, starter, about, pages}]` |
| `POST /api/designs/from-template` | run-tools | body `{template, brand?, name?}`: a new design from a template, restyled with a brand kit when given. Returns `{id, rev, notes}` |
| `GET /api/brands` | read-outputs | brand kits: `{id, name, colours: {primary, secondary, accent, background, text}, extra, heading_font, body_font, logos, rev}` |
| `PUT /api/brands` | run-tools | body `{kit, base_rev?}`: create (no id) or replace a kit; 409 on a stale base_rev, 400 on a missing colour or font |
| `DELETE /api/brands/{id}` | run-tools | delete a kit (designs that used it keep their colours and fonts) |
| `POST /api/brands/suggest` | read-outputs | body `{design}`: a kit drafted from what the design shows (rendered colours, glow colours as the accent, its largest and smallest fonts); not saved |
| `POST /api/brands/{id}/apply` | read-outputs | body `{design}`: the design restyled by the kit (fonts by role or size, role colours, the logo slot). Returns `{design, notes}`; not saved |
| `GET /api/fonts` | read-outputs | fonts on this machine: `{ps, family, style, weight, italic, variable, embed}`; `POST /api/fonts/refresh` looks again; `GET /api/fonts/{ps}/file` the font file (static instance for variable fonts) |
| `GET /api/song-notes?src=job:<job>/<file>` | read-outputs | the notes the audio notes tool found in that sound (its newest run on it): `{job, notes: [{start, end, pitch, velocity}]}` in seconds; 404 when it has not been run |
| `GET /api/jobs` | read-outputs | latest jobs |
| `GET /api/jobs/{id}` | read-outputs | status (`queued`, `running`, `done`, `failed`, `cancelled`), log, result, `memory` (peaks while it ran) |
| `GET /api/outputs/{job}/{file}` | read-outputs | a job's file (model-made pages, such as the GLB coder's, come with a sandboxing Content-Security-Policy) |
| `GET /pages/{job}/{token}/{file}` | none (token) | a model-made page (Gallery kind `scene`, url from `/api/gallery`), sandboxed: opaque origin, scripts only inline or from `/pages/lib/three/` (three.js, `plugins/three/install.py`) |
| `GET /api/gallery` | read-outputs | every picture, sound and video from finished tool jobs: file, tool, model, prompt, seed, seconds, memory peak, licence, collection, label and the inputs that make it again |
| `GET /api/thumbs/{job}/{file}` | read-outputs | a 480 px JPEG of an output picture (made once, kept in `data/thumbs`) |
| `PUT /api/jobs/{id}` | run-tools | change a queued tool run before it starts: `{inputs, collection, label}` as for a run, checked the same way; it keeps its place and priority; 400 once it has started |
| `POST /api/jobs/{id}/cancel` | run-tools | cancel a queued job (skipped when its turn comes) or a running one (its engine is stopped); it ends as `cancelled` |
| `DELETE /api/jobs/{id}` | run-tools | delete a finished job and its files |
| `GET /api/bench/tasks` | any | coding tasks with prompts and tests |
| `POST /api/bench/run` | run-tools | `{task, models: [...], run_tests: true, think: false}` -> job; `task: "all"` runs every task and the job's result is a scoreboard |
| `GET /api/bench/suites` | read-outputs | every-task runs: per model, tests passed, tok/s, time, failed tasks |
| `GET /api/bench/runs` | read-outputs | past runs, summarised |
| `GET /api/bench/runs/{id}` | read-outputs | a run with every answer and test output |
| `GET /api/ladder` | read-outputs | the steps towards a model on Moddable's own data, each done or not, with its evidence (shown on the Evals page) |
| `GET /api/corpus` | read-outputs | corpora: sources and the last build's manifest (documents, characters, repositories, licences, flags) |
| `GET /api/corpus/{name}/search?q=&repo=&kind=&flagged=&limit=` | read-outputs | documents containing every word of `q`, with a snippet |
| `GET /api/corpus/{name}/doc?id=` | read-outputs | one document: text, licence, attribution, commit |
| `GET /api/evals` | read-outputs | evaluation sets: check result, each model's latest score per mode, and `compare` (closed book vs retrieval, gain, time taken) |
| `GET /api/evals/{name}` | read-outputs | every question with each model's latest reply |
| `POST /api/evals/{name}/run` | run-tools | `{models: [...], retrieval: false, search: "words"}` -> a job asking each model every question: closed book, or with the top corpus passages from word search (BM25) or `hybrid` (BM25 and embeddings) |
| `POST /api/corpus/{name}/embed` | run-tools | queue the embedding index for hybrid search (heavy job) |
| `GET /api/reviews` | read-outputs | things waiting on the owner and decisions made (`?open=true`: waiting only) |
| `POST /api/reviews` | run-tools | `{title, question, links: [{label, href}]}` -> ask the owner to review or decide something (links inside ForgeHorde) |
| `POST /api/reviews/{id}` | admin | `{status: approved\|changes, note}`: the owner's decision; no agent key can make it |
| `GET /api/keys` | admin | keys (names, scopes, dates; never hashes) |
| `POST /api/keys` | admin | `{name, scopes}` -> `{key}` once |
| `DELETE /api/keys/{name}` | admin | revoke (also removes it from the Keychain) |
| `GET /api/audit?limit=200` | admin | latest audit entries (calls) |
| `GET /api/logs?limit=300&level=error` | admin | latest events: jobs queued, started, done, failed (with detail), chat, MCP and server errors |

## Chat

```
POST /api/chat
{"model": "ollama:qwen3.5:9b", "message": "Hello", "system": "Be brief.",
 "conversation_id": null, "think": false, "options": {"temperature": 0.7}, "save": true}
```

The response is one JSON object per line:

```
{"conversation": "20261112-4cb3abc0"}
{"thinking": "..."}            (only when thinking is on)
{"delta": "Hel"}
{"delta": "lo"}
{"done": {"tokens": 12, "prompt_tokens": 20, "seconds": 0.9, "tokens_per_s": 31.5}}
```

To answer from a project's own files, add `"corpus": "rpgjs"` (any built corpus; `"passages": 6` by default, up to 12). The question is searched first (meaning and words when the corpus's embedding index is current, else words), the passages go to the model with this question only, and the stream starts with `{"sources": [{doc, n, text, score}], "search": "hybrid", "corpus": "rpgjs"}` after the conversation id.

Add `"cast": true` to put the characters on the People page (looks, rules, pronouns, personality) in the system prompt with this question; the Chat page's Knows the People box sends it.

Add `"tools": true` (the Chat page's Uses ForgeHorde box) and the model guides and acts in ForgeHorde itself: it can look things up, list tools, read a tool's inputs, queue runs (at most 3 a message, with the key's run-tools scope; a person from People is checked against their rules), check jobs and read People, Scripts and Designs (`server/forge/assistant.py`). Only Ollama models whose capabilities include tools can; with any other model the stream ends with an error piece. The stream adds `{"step": {name, args, result}}` after each action; the saved answer keeps them as `steps`.

Two rarer pieces: `{"replace": {"content", "thinking"}}` resets the answer so far (see below), and `{"error", "code"}` ends it (`code: "not_downloaded"` for an MLX model not on disk yet).

Some models think whatever the switch says (Qwen3 "Thinking" editions such as `qwen3:4b` open a think block on every reply). With thinking off, ForgeHorde moves their reasoning into `thinking` pieces and marks `done.thinks_regardless: true`.

Pass the returned conversation id to continue. `save: false` keeps nothing. `options` go to the model (`temperature`, `top_p`, `num_predict`, `num_ctx`).

## Jobs

Tool and bench runs are jobs on one queue: one heavy job runs at a time. Poll `GET /api/jobs/{id}` until `done` or `failed`; `result.files` lists the files to fetch from `/api/outputs/{id}/{file}`.

```
curl -H @<(printf 'Authorization: Bearer %s\n' "$KEY") -H 'content-type: application/json' \
  -d '{"inputs": {"text": "Mind the trains.", "voice": "bf_emma", "treatment": "pa"}}' \
  http://127.0.0.1:8765/api/tools/kokoro-voices/run
```

## OpenAI-compatible endpoint

Tools that speak the OpenAI API (Aider, Continue, Codex, Open WebUI, the `openai` Python package) use the local models through `http://127.0.0.1:8765/v1`. The API key is a ForgeHorde key with the `chat` scope; model names are ForgeHorde ids from `GET /v1/models`.

| Route | Scope | Does |
|---|---|---|
| `GET /v1/models` | chat | every downloaded model, OpenAI list format |
| `POST /v1/chat/completions` | chat | messages (system, developer, user, assistant; text parts), `stream`, `temperature`, `top_p`, `max_tokens` / `max_completion_tokens`, `stop`, `seed` |

```
KEY="$(security find-generic-password -s forge-agent-<name> -w)"
curl -H @<(printf 'Authorization: Bearer %s\n' "$KEY") -H 'content-type: application/json' http://127.0.0.1:8765/v1/chat/completions \
  -d '{"model": "ollama:qwen3.5:9b", "messages": [{"role": "user", "content": "Hello"}]}'
```

With an OpenAI client: `OPENAI_API_BASE=http://127.0.0.1:8765/v1` (or `base_url=`), `OPENAI_API_KEY` read from the Keychain at launch, model `openai/ollama:qwen3.5:9b` for clients (such as Aider) that want a provider prefix.

A thinking model's reasoning is sent apart, as `reasoning_content`, never inside `content`. Not supported yet: tools and function calling, image parts, `n` above 1, logprobs. A request using them gets a 400 naming the field. Calls are audited like every other call.

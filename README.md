# ForgeHorde

A local console for open models and the tools built on them: chat with local LLMs, compare coding models on the same task, run model tools (voices first, images and audio next), and give agents the same access through a REST API and an MCP server, with scoped keys and an audit log.

Built to run on a 16 GB Apple Silicon laptop first, and to move to a server later with nothing but a settings change.

## Quick start

```
brew install ollama && brew services start ollama
ollama pull qwen3.5:9b
python3.12 -m venv .venv && .venv/bin/pip install -r server/requirements.txt
bin/forge
```

Open http://127.0.0.1:8765. The browser on the same machine is signed in as the owner; agents use keys (`bin/forge-key new <name> chat,read-outputs`).

The Design editor's print PDF needs Ghostscript (`brew install ghostscript`); everything else in it runs without. The Picture to layers tool reads text with macOS's Vision framework, which its Python needs as `pyobjc-framework-Vision`.

## What is in it

- **Compare** one prompt across several models, side by side.
- **Chat** with any Ollama or MLX model: system prompts (and saved ones), thinking on or off, saved conversations, model switching mid-chat, tokens per second on every answer.
- **Coding bench**: 20 tasks from our own tools; one task or all of them to several models in turn, answers side by side, the task's tests run on each answer, and a scoreboard per suite.
- **Tools** as plug-ins (`tools/<id>/tool.json` + `run.py`), each in the Python environment that already has its model. Kokoro voices with radio, PA, vocoder and other treatments; SAM 2.1 cut-outs from clicks on an image; Stable Audio Open ambience loops checked by CLAP.
- **Jobs**: one heavy job at a time, so models never fight over memory.
- **Research cards** for repos and datasets under consideration (licence, what it does, fit, effort), only ones that run fully on your own machine with no paid service, and a **roadmap**.
- **REST API** (`/api`, live reference at `/api/docs`) and **MCP** (`/mcp`), both behind per-agent keys with scopes `chat`, `run-tools`, `read-outputs`, `admin`. Keys live in the macOS Keychain; ForgeHorde stores only hashes. Every call is logged.

## Docs

- [Getting started](docs/START.md)
- [REST API](docs/API.md)
- [MCP](docs/MCP.md)
- [Writing a tool](docs/PLUGINS.md)

## Layout

| Path | What |
|---|---|
| `server/forge/` | FastAPI server: config, auth, keys, audit, jobs, backends (Ollama, MLX), conversations, tools, bench, corpus, evals, overview, routes, MCP |
| `index.html`, `css/`, `js/` | The UI: plain HTML, CSS and ES modules, no build step |
| `tools/` | Tool plug-ins |
| `catalog/` | Research cards, roadmap, bench tasks, saved prompts (JSON) |
| `docs/` | The guides above, also shown in the UI |
| `bin/` | `forge` (start), `forge-key` (keys), `forge-mcp-headers` (agent key from the Keychain), `corpus-build.py` (text corpus with licences), `eval-check.py` and `eval-run.py` (evaluation sets), `bench-check.py`, `roadmap-format.py` |
| `data/` | Conversations, outputs, jobs, audit log, key hashes (not in git) |

## Changelog

#### 2026-11-20
- Tidy-up (about 55 GB freed): Wan 2.1, Qwen-Image 2.1 and its Turbo, MiMo-V2.6 9B and Gemma 4 E4B removed, with an old ACE-Step copy, a second TripoSR and install caches. Video tool keeps Wan 2.2 TI2V 5B (it made the hero's cloak loop); image tool keeps FLUX.2 Klein and Z-Image-Turbo, and loses the Leave out box only Qwen-Image used
- Eval and Workbench scoreboards mark models no longer on this machine as removed, keeping their scores
- Sound tool (now Ambience and sound effects): MOSS-SoundEffect v2.0 beside Stable Audio Open, or both from the same prompt and seed. In a blind test MOSS sounded cleaner on hums, crowds and bells; Stable Audio was more varied and better at one-off events
- Sound check tool: CLAP's score and pass, MOSS-Audio's notes on what it hears and what differs from the words, or both; the sound tool can add the same notes
- Click picker (SAM cut-out, parallax): the dots now sit where the picture was clicked. The click box stretched wider than a wide picture, so dots were drawn too far right (the clicks themselves were always read correctly)
- Audio editor: automation lanes for effect settings (cutoffs, gains, delay time, feedback, wet/dry and more) and for a WAM 2 instrument's settings, picked from "Other settings..." beside Volume and Pan. Effect lanes play live; instrument lanes go into the track's render
- Films refuse movement points at or past a clip's end, which the editor would ignore (the range check written by a local model through Aider, then reviewed)
- Video editor: movement can pass through points between a clip's start and end, each with its own ease. Keys and points show as diamonds on the timeline and drag along it, and can be copied and pasted at the play head or onto another clip
- Sprite editor: moves stay listed and can be changed or taken out later, the frames going back exactly as they were. Save to Gallery also writes the Sprite sheet tool's set (sheet with one row per tag, manifest.json, a GIF per tag)
- Parallax: Klein can paint the hidden part of every layer, not just the one behind the front; each fill starts from the previous one, which keeps Klein to small holes
- Audio editor: a track's effects now apply to its WAM render (before, a rendered track skipped them, so effects on a WAM track could not be heard), and changing effects no longer marks the render out of date
- Audio editor: Play uses a new WAM render or newly recorded keys straight away. It had kept the sounds loaded when the song was opened, so a changed instrument still played the old sound
- WAM instruments work in Firefox: Record keys and Render the track play the notes through the instrument in real time and record them (Firefox cannot pause an offline render, which the fast way needs). The panel says what the track plays now, and a picked preset gets a Use ... on the track button
- Turn an object: one picture of an object redrawn from a new angle (turn and camera height picked from a list), in the original's style or as a photo, to make references at exactly the angle another model needs. TripoSR draws the object turned, then FLUX.2 Klein redraws that view; the angle holds across seeds
- Roadmap and research brought up to date: the editors, sandboxed tool pages and WAM marked done; TripoSR, the GLB coder, MOSS-TTS-Nano, pixelfx and four candidates (Z-Image ControlNet, MOSS-SoundEffect, MOSS-Audio, Qwen-Image-Layered) added with their licences
- 3D model as code: a small local model writes a Three.js page that builds the model you describe (optionally from a reference picture), with an Export GLB button. The Gallery shows the page live, to turn, zoom and export, in a sandboxed frame with three.js served locally
- Sprite editor effects: 244 pixel-art effects from pixelfx (fire, sparks, rain, magic, critters...) previewed live and added as a layer over an animation, or opened as a sprite of their own, in their own colours or the sprite's palette
- Sprite editor motion: move or fade the current layer across a run of frames along an ease, whole pixels only, so a coin can fly up and vanish or an effect can drift while it plays
- Gallery 3D scenes show a still of the scene on their tile
- Sprite editor: a long frame strip scrolls on its own and follows the current frame, instead of widening the editor past the window
- Voice from a voice: a few seconds of speech and a new line give that line in a voice close to the reference but not the same, a different one per take (MOSS-TTS-Nano). Every sound in the Gallery offers New voice from this

#### 2026-11-19
- Video editor: an effect's or transition's settings can change over the clip. Animate settings puts keys at its start and end; changing a setting anywhere else adds a key there, and each key says how it moves on to the next (steady, speed up, slow down, smooth or a jump). Keys show as diamonds on the clip and survive splitting it
- Effects are marked by kind wherever they are chosen or shown: FX filters change the picture under them, GEN generators draw their own, TR transitions go from one shot to the next
- Example films: Rooftop C11 now has transitions at both cuts and three animated effects (a focus pull, neon bloom waking up, a colour shudder at the end); a new Transitions sampler shows seven transitions between District 42 scenes, each named as it plays
- WAM instruments in the Audio editor: OB-Xd, Dexed, webDX7, TAL-NoiseMaker, Yoshimi and Synth-101 play a notes track. Each runs sealed off in its own frame with its presets (or settings) and a keyboard to try it; Record keys keeps one sample per pitch for the sampler (notes stay editable), Render the track keeps the whole part as its stem. The plug-ins are downloaded by `plugins/wam/install.py`, never bundled
- Design editor (Studio): posters, social cards and other graphics as layers of pictures, real text, shapes and traced vectors, with opacity, 16 blend modes, shadows, glows and blur. Pages in screen sizes (social card, Instagram, story, thumbnail, banner) and print sizes (A5 to A2, letter, poster, business card) with 3 mm bleed; one design can hold several sizes, a new page bringing the layers along resized
- The editor and every export draw with the same engine (Skia: CanvasKit in the page, skia-python on the server), so what is seen is what is exported; the two match to within a fraction of a level per pixel
- Exports: PNG, JPEG, WebP, PDF with text and shapes kept as vectors, a print PDF (PDF/X-4 in CMYK, bleed, crop marks, transparent parts flattened at 300 dpi so blends and glows print as seen), SVG with its fonts inside, and PSD with one layer per layer; any export can be kept in the Gallery
- Photoshop files open as designs: layers, groups, blends and visibility kept, text layers editable when their font is installed; when the file's own saved picture differs from what can be redrawn, it is added as a hidden layer to compare
- Print check lists pictures too small for 300 dpi, stretched pictures, missing fonts and fonts whose licence forbids embedding; Print colours shows the page as CMYK printing will show it
- Pictures in the Gallery open in the Design editor; agents create, export and check designs through the API and MCP, and an open editor follows their saves
- Picture to layers tool: a flat poster, card or generated picture taken apart into a design. Text is read by the Mac's own text recognition and lifted off as real, editable text, its font picked by drawing about 30 installed families and comparing the letters, with size, colour, line spacing, alignment and glow matched; the main subject is cut out as its own layer; the background is filled where they were (a smooth colour surface on flat backgrounds, Klein where there is detail). On a test card the fonts, sizes and positions came back exactly
- Trace to vector: any picture layer becomes real paths in one click, sharp at any size in SVG and print (best for logos, icons and flat illustration; the picture stays hidden underneath to compare)
- Print upscale tool: a picture enlarged 2 to 4 times with new fine detail from SDXL and ControlNet Tile, its colours and shapes held to the original; from the editor it swaps into the layer when done, and the print check now points to it for pictures under 300 dpi
- Brand kits and templates: a kit holds five role colours, a heading and a body font, and logos; five starter templates (social card, square post, story, A3 poster, A5 flyer) come out in the chosen kit, any design can be restyled by one or saved as a template, and a kit can be drafted from an existing design's colours and fonts
- Design editor fixes: selecting a layer no longer freezes the canvas (hidden layers and new pictures now show at once), and every row in the layers list has its own delete button
- Video editor: a title's words show in its Words box again
- Effect plug-ins in the open ISF shader format, in the Video and Design editors: 289 effects offered, from our own Rain, Snow and Fog and the whole MIT-licensed VIDVOX collection (filters, generators and 68 transitions). An effect clip filters every track below it; a transition clip spans a cut; in a design an effect layer filters the page and is saved as a picture for every export. A pack is a folder of `.fs` files, so any ISF effect can be added
- Multi-pass ISF effects (blurs, glows, bloom) draw in a single frame: each pass now hands its result to the next straight away; 34 VIDVOX effects written in desktop-only GLSL are listed as not running in the browser and left out
- The inspectors keep the Words box and other fields at their full height instead of squashing them in long panels

#### 2026-11-18
- Audio editor tracks show what plays them: a notes track that plays a sample draws the sample's waveform inside each note, LMMS instruments and the synth show as note bars, and each track is labelled Sample, LMMS synth, Synth, Audio or Missing
- Missing samples stay silent and show in red (they used to play the synth, a loud buzz); the LMMS dialog shows where the project expected each file and takes a whole folder chosen in the browser, finding every missing sample in it by name (also folders macOS keeps ForgeHorde out of, such as the Desktop)
- Audio editor and LMMS both ways: a song opened from LMMS saves back over its own project (download, or into a folder with the samples beside it), keeping everything only LMMS has; after editing it in LMMS, Reload brings the changes in. New songs become new LMMS projects
- LMMS projects open whole: beat and bassline patterns unrolled onto the timeline, chords and arpeggios kept as settings, LMMS's sample player settings (start, end, loop, reverse, envelope, filter), every instrument the browser cannot play (soundfonts, ZynAddSubFX, LMMS's own synths) sampled by LMMS once per key, and all 110 projects in the LMMS folder open
- Audio editor effects as a chain per track, matching LMMS's: reverb, delay, flanger, chorus, compressor, distortion, amplifier, bass boost, filters and EQ, with LMMS's wet/dry; volume and pan automation drawn and edited on lanes under the piano roll
- Songs sound the same here as in LMMS: levels, panning and beat steps follow LMMS's own code, and its reverb was measured (response to a click and to noise) and matched; Angels Falling's mix now sits within 0.2 dB of LMMS's own render throughout. "Make stems" has LMMS render each track, which can play in place of the editor's version
- Missing samples: looked for in LMMS's own sample folders and settings, its factory samples and folders added in the LMMS dialog; still missing ones can be found in a chosen folder or picked one by one, and play on the synth until then
- Gallery details can keep a file: Download it, download the whole run with its parts and provenance as a zip, or save it into a folder on this machine (Web projects, Desktop, Downloads, Documents; pick the folder by clicking through, or make a new one), with its provenance beside it and existing files never overwritten unless asked
- Sprite editor grown to replace Pixelorama, which is removed: selections (rectangle, lasso, magic wand; Shift adds, Alt takes away) with copy, cut, paste (also pictures pasted from other programs), moving and clearing, and drawing kept inside the selection
- Sprite editor transforms: flip and turn the selection or layer; resize the canvas from an anchor, scale by nearest pixel, crop to the selection, trim empty edges, turn the whole sprite; every change to layers, frames and size can be undone
- Sprite editor drawing: ellipse, filled shapes, round brush, mirror drawing left-right and up-down, checkerboard dither, a shade tool that lightens or darkens
- Sprite editor animation: each frame can have its own time, named tags (walk, idle) to play or export on their own; palette files in and out (.gpl, .hex) and replacing a colour across frames
- Sprite editor exports: animated GIF (own encoder, also at 4x), sheet PNG, frame PNG, sheet import cut by columns and rows; Save to Gallery keeps the GIF and sheet as a finished job in the Sprites collection
- Agents can list, read and save sprites, songs and films over MCP (with the same revision check as the page) and import LMMS projects
- Video editor in Studio, our own (OpenFilm and OpenCut as references): media from the Gallery, a preview where a click picks a clip and a drag moves it, an inspector, and a timeline of visual and audio tracks with snapping, trims, split and undo. Pictures, videos and titles move, scale and fade over each clip; a parallax scene comes in as one track per depth layer, each panning at its own depth, so the camera move stays editable
- Films saved on the server like sprites and songs, so agents build and change the same film through the API; "Render to Gallery" records the film and keeps it as MP4 and WebM with the sources it was cut from, ready for other tools
- Audio editor "Render to Gallery": the mix kept as MP3 (with the WAV) in a Songs collection, with download links; film renders show in the Gallery as one MP4 item with the WebM beside it, and the Gallery offers "Show everything" when its remembered filters hide items
- Audio editor opens LMMS projects (.mmp, .mmpz): soundfont instruments play from samples LMMS renders once per key (cached and shared between songs), sample instruments from their own sample; sound files from disk can be added too
- Audio editor in Studio, our own small DAW beside the Sprite editor: audio tracks with waveforms (Gallery sounds, moved and trimmed on a bar grid), notes tracks with a piano roll and a simple synth, mute, solo, volume and pan, loop, undo, a WAV mix; songs saved on the server so the page and agents edit the same song
- Audio editor finds the notes in an audio track's sound (the audio notes tool runs if it has not yet) and lays them under it as a notes track; Gallery sounds open in it
- Video models: Wan 2.1 FLF2V 14B (start and end picture) tried and removed: about 3 hours for 33 frames, and neither a city loop nor a walking figure came out usable. LingBot-Video removed (never used)

#### 2026-11-17
- Parallax tool, "ground at the bottom" cut for rooftop, ledge and street scenes: ground, middle and sky split by a flat skyline, so far towers stay whole
- Parallax tool can have FLUX.2 Klein paint what the foreground hides (sharp city under a moving rooftop instead of a soft smear); such runs wait for the heavy lane
- Parallax tool stands a character in the scene from a green-screen clip: keyed, looped forwards and back, shadowed and reflected, moving with the ground
- Parallax web pages play the weather and the moving figure too
- Tools can ask for the heavy lane only for some inputs (`heavy_when`)
- Parallax weather tool: any finished parallax scene with every weather (or a chosen few, or mixes such as storm rain with night fog), one MP4 each in about 40 seconds, drawn again from the scene's saved layers so fog stays behind the ground and the figure
- Weather: fog lies thickest where the ground starts instead of behind the foreground; snow, ash, leaves, petals and sand easier to see; mixes of presets in videos and on the web page
- Parallax ledge cut keeps the clouds round a big moon with the sky, so they no longer slide across its face
- City lights on the parallax middle layer, from the picture's own pixels: most neon signs breathe, a few stutter, buzz or die out for a moment, some windows switch off, every rhythm looping with the video (Parallax weather, City life: Lights)

#### 2026-11-16
- WFC district layouts tool: new layouts learnt from a District 42 char-grid map, each checked for walkability (ground joined up, pockets cut off, map edges reached) and ranked
- Stem split tool: a song into drums, bass, vocals and the rest (or six parts) with Demucs
- Audio to notes tool: a sound into a MIDI file and a note list with Basic Pitch; checked against one of our own song plans (48 of 49 bass notes right)
- Tools take sounds as inputs: upload a WAV, MP3, FLAC or Ogg, or send any sound from the Gallery to the stem split or the notes tool
- Roadmap section 7, one studio for every asset: generated work stays editable, pixel, music and video editors in ForgeHorde's look, tools callable from the editors; research cards for Piskel, openDAW, OpenCut and Pixels-T
- Depth map tool: a picture's depth (Depth Anything V2 Small) and the picture cut into near-to-far transparent layers for parallax
- The voice check compares Japanese and Chinese by how they are read (kana, pinyin), so a word written in kanji in the script and kana by Whisper no longer counts as a mistake
- Parallax tool: one picture into a moving depth scene, as a looping MP4 (camera drift, orbit, push or rise) and a web page that follows the pointer or a phone's tilt; what each layer hides is painted in, and depth edges are sharpened so outlines move as one piece
- Every picture in the Gallery can be made into a parallax scene
- Studio section with our own Sprite editor: layers, frames, onion skin and playback, saved on the server so the page and agents (REST) edit the same sprite; Gallery pictures open in it at their own pixel size
- Sprite sheet tool takes videos too (frames taken evenly from a clip), splits figures drawn touching on a board, and drops cast shadows on the key colour; tools accept MP4 and WebM inputs. Trial record: docs/trials/sprite-animation.md (Klein boards hold a character far better than single views; Wan animates a medic's walk but not a long-robed knight)
- Sprite sheet tool: a character picture or a board of frames into a sprite sheet, GIFs and a manifest, at the art's own pixel size on one palette; with no model it animates a front view (idle, walk, hop, hurt) as the baseline for comparing animation tools. "Make a sprite sheet" on Gallery pictures
- Overview brought up to date: Neon Knights lists all its tools, its research and its repo question set; new cards for "One studio for every asset" and ForgeHorde itself, so every roadmap section belongs to a project; steps marked todo or parked are counted instead of disappearing
- Chat can answer from a project's own files: pick "Answer from rpgjs" (or moddable) and each question goes to the model with the best-matching passages, listed under the answer as Sources
- The Neon Knights repository is a corpus (tools, game source and project notes; 237 files) with a 12-question set: Qwen3.5 9B goes from 0 of 12 on its own to 10 of 12 with the repo's passages
- Music sketch tool: a song or loop from a description, instrumental or with lyrics, made here by ACE-Step 1.5 (MIT), its planner choosing tempo, key and structure; about two minutes for 30 seconds
- Stem split timed with nothing else running: 10 seconds for a minute of music
- The Gallery shows each run's end results only: a parallax run is its videos, with the depth layers and the web page under Parts in the details (tools name their results)
- Videos in the Gallery's details view stay in their column instead of covering the details; labelled tiles also show the file name, so four stems from one split can be told apart
- OpenFilm tried: the parallax page doubles as an OpenFilm page and renders the same frames three times faster than our own renderer
- Research cards: ACE-Step 1.5, YuE2, SkyReels V2, PH3 Image, MiniMax Music 3, Kokon, OpenFilm, GLM-5.2 and the TAEHV tiny decoders

#### 2026-11-15
- Gallery: every picture and sound the tools have made, filtered by collection, model, tool and words in the prompt; a collection laid out as prompts against models with each model's typical time; a picture opens with its prompt, seed, time, memory, licence and references, and can be run again or used as a reference for a new one
- Tool runs take an optional gallery collection and label (form, REST, MCP)
- Image models tool: FLUX.2 Klein 4B and 9B and Z-Image-Turbo (mflux on MLX) and Qwen-Image 2.1 (stable-diffusion.cpp on Metal), with reference images for Klein and Qwen-Image; every engine runs sandboxed with no network
- The image trial's pictures brought in as jobs with the inputs that make them again (bin/gallery-import.py); trial record and research cards for mflux and stable-diffusion.cpp
- A tool's page lists several sources as separate links
- Qwen-Image 2.1 Turbo in the image models tool (8 steps, no guidance pass)
- Files a tool writes in sub-folders (the art check's repaired sheets) open from the Jobs and Gallery pages and can feed another tool; the Gallery hides check outputs unless asked
- Jobs can be cancelled, queued or running (Jobs page, REST); a cancelled job ends as cancelled, not failed
- Every Gallery item names its model (and the voice, style or decoder where a tool has several)
- Video models tool: short clips from a prompt or a start picture (Wan 2.2 TI2V 5B, Wan 2.1 T2V 1.3B, LingBot-Video 1.3B) through stable-diffusion.cpp, sandboxed; clips play on the Jobs and Gallery pages; a tiny decoder (TAEHV, MIT) by default, since the full Wan decoder needs more GPU memory than 16 GB allows and falls back to half-hour tiles
- Engines never outlive ForgeHorde: each tool run and the colibri server run as their own process group, stopped when ForgeHorde stops, and anything a hard kill leaves behind is stopped at the next start (noted in the log)

#### 2026-11-13
- Evals page: a tab per question set (rulebook questions, engine issues), replies shown one mode at a time, long reasoning folded under each answer, issue text folded, the run form folded away
- Eval runs keep a backend's separate reasoning apart from the answer
- Engine-issue scoring reads only a reply's final answer: files named while thinking aloud (or inside think tags) no longer earn credit
- Engine-issue replies get 4000 tokens (rulebook answers keep 1500), so reasoning models can finish; each result records the limit it ran under, so older runs keep their verdicts
- colibri backend: Qwen3.6-35B-A3B (a 35B mixture-of-experts model, 22 GB) on the 16 GB laptop in under 3 GB of memory, about 2 tokens a second; in Chat, Compare and the eval runs, its server started on first use (sandboxed, local network only) and stopped after 5 idle minutes
- Research: colibri trial record (download, three timed runs, verdict)
- Search everything from the top bar (research, trial records, roadmap, tools, bench, evals, jobs, reviews, conversations, docs); press / to jump to it
- Navigation in six sections: Chat (opens first), Tools, Jobs, Tests, Notes (Overview, Roadmap, Research, Corpus) and Admin, each with a second row of one-word tabs: Tools by type (Image, Audio), Jobs by filter (Active, Tools, Evals, Bench, Downloads, Failed); the coding bench is now Workbench
- A count beside the logo of things waiting on you, linking to them
- Downloads: one job kind for Ollama pulls, MLX models and any Hugging Face repo (or chosen files from it), in the heavy or light lane, with progress in the job log

#### 2026-11-12
- Waiting on you: reviews and decisions agents ask for show first on the Overview with Approve / Needs changes and a note; only the owner can decide
- Evals score partial credit: a two-part answer with one part right earns half a point, an engine issue the share of fix files named; points lead the board, charts and history
- art-check fix mode writes before/after pages with a 4x close-up of each piece's busiest repairs; #jobs/<id> opens one job
- Aider trial record readable on its research card
- Evals page: quality against time per mode (right answers against time for the set, tokens read and written on hover), token counts recorded per answer
- Eval scoring accepts an answer's key terms in any order (a number must stand by the word it counts); Baristasaurus answer corrected to "up to 2" from the rulebook
- Aider trial: fixed a two-bug function through the /v1 endpoint on qwen3.5:9b, tests passing after its own retry
- Word and meaning search: a local embedding model (Qwen3-Embedding 0.6B) ranks corpus passages beside the word search, the two merged; a third eval mode, and a button to build the index
- Engine-issues evaluation: 40 closed moddable-engine issues, each answered by the files its fix changed (from the commits citing it); issues that name their own files, sweep more than six files or touch since-moved files are left out
- OpenAI-compatible endpoint at /v1 (chat completions with streaming, models) behind the same keys, so Aider, Continue, Codex and Open WebUI can use the local models; reasoning is sent apart from the answer
- AGENTS.md and llms.txt for agents, served at /AGENTS.md and /llms.txt
- Provenance file beside every tool output (tool, model, licence, inputs, job); bin/forge-copy copies an output into a project with it
- Score history on the Overview: every eval and bench score by date, re-scored with the current rules, plus corpus size per build
- Eval scoring fixed: answers match as whole words ("no" was found inside "know"), replies that say they do not know or are reasoning cut off before an answer count as wrong, and every saved run is re-scored on reading; Qwen3 4B gets 1500 tokens since it reasons whatever the switch says
- Evals compare closed book with retrieval: each question can go to the model with the four corpus passages a word search (BM25) ranks top; the board shows both scores per model, the gain, total and median time per answer, and for open-book runs how often the answer was in the passages and still missed
- Vision tool: a local Qwen2.5-VL 7B looks at an image (caption, check against its prompt, or a question) in about 18 s
- Moddable evaluation, re-scored strictly (whole words; "I do not know" and cut-off reasoning never count): closed book MiMo-V2.6 9B 6 of 50, Qwen2.5-Coder 7B 6, Qwen3.5 9B 5, Qwen3 4B 1 (all public games or guesses); with retrieval MiMo 44, Qwen2.5-Coder 42, Qwen3.5 41 (the word search puts the answer in the top four passages for 48 of 50)
- Jobs page refreshes only the cards that changed: open details, scrolled reports and audio players are no longer reset every 3 seconds while a job runs
- First voice check: 180 intros in 4 minutes, 16 flagged; names said wrong (Khepri heard as "can't bring", Amunet as "I'm a net") are the real finds; British spellings no longer count against a line
- The Mac no longer idle-sleeps while a job runs (a sleep paused a bench model for half an hour); the display still sleeps and the lid still closes it
- Bench scoreboard, 20 tasks with tests: Qwen3.5 9B 10 (Ollama 26 tok/s, MLX 33 tok/s), MiMo-V2.6 9B 8, Qwen2.5-Coder 7B 5, Qwen3 4B 1
- Compare runs carry on when another page is opened and are there on return; each column counts the seconds until a model's first word, and a notice says when a heavy job holds the machine
- Voice check tool: Whisper listens to every scripted Neon Knights line (intros, crowd, scenes, tables, conversations, Neon, announcements: 744) and ranks them by word error rate against the script, numbers and titles spelled out first, native lines against their own text
- Art check tool: finds key colour, pink or dark-magenta rims, grey and white fringes, small holes and soft alpha on transparent art, ranks a whole folder and writes repaired copies beside it (sources untouched)
- BiRefNet cut-out tool: foreground cut with no clicks; tried first in a sandbox with no network, then compared with the normaliser on a ChatGPT source
- Light jobs (image checks, small models) run in their own lane beside the heavy one instead of waiting behind a bench or SDXL
- Job results show their lists as tables and Markdown reports in place
- Long pages scroll instead of squashing their lower panels (the bench page showed its scoreboard and past runs as empty slivers on shorter windows)
- Roadmap: Whisper voice checks, BiRefNet cut-outs, art clean-up tools and a local vision model; retrieval with a local embedding model and engine issues as an evaluation next; an OpenAI-compatible endpoint so any agent can use the models
- Named ForgeHorde (folder, package, `forge-agent-*` Keychain services and `FORGE_*` settings keep their short name, so existing keys and agent configs still work)
- SDXL images tool: prompt to PNG with the base model, the pixel-art LoRA or pixel-party, in plain, seamless (wraps at the edges, 2 x 2 check beside it) or structure mode (ControlNet Tile repaints a small layout image), with an optional cut to true 8 px pixels; weights only from the local cache
- Bench fix: the answer path passed the whole reply where the code text belonged, so every model scored 0; the bench check now runs a reference answer through that path too
- Optional image and number fields left empty no longer fail a tool's input check
- Overview page (now the home page): every project (Neon Knights, the Moddable model, The House, closing engine issues) with its tools, trials, open roadmap steps, evaluation scores and open GitHub issues; the Moddable model's progress as six steps
- Corpus page (build summary, licences, flags, search with a reader) and Evals page (scoreboard, run form, every question with each model's reply); evaluation runs are queued jobs
- Research cards show their trial comparison images; `FORGE_DATA_DIR` and `FORGE_PORT` run a second copy beside a running one
- Moddable evaluation set: 50 questions on the rulebooks, engine, tools and site, each answer backed by a quote checked word for word against the corpus; a runner scores a model closed book
- Corpus builder: Moddable's rulebooks, engine, tools and site as 1,304 documents, each with its source, commit, repository visibility and licence (per game for third-party rulebooks), secrets checked, non-commercial sources flagged
- Pixelbolt trial (sandboxed): its fluid steam is hard-edged pixel art that clashes with painted buildings; our building-fx steam stays
- unfake.js trial (sandboxed): its grid detection does not suit ChatGPT building art, but its dominant-colour downscale keeps neon sharper than our area-average; comparison image in `docs/trials/`
- Research cards keep only tools that run fully locally: the three that need a paid image, video or agent service are gone
- Agents connect to ForgeHorde's MCP with a key read from the Keychain at each connection (a header helper, or an environment variable at launch), never written into their config; `forge-key new --quiet` makes a key without printing it
- Coding bench grows to 20 tasks drawn from our own tools, each with a reference solution that must pass its tests (`bin/bench-check.py`); "Every task" runs a suite and keeps a scoreboard per model; models are released between bench models so two never share the machine
- Ambience beds tool: Stable Audio Open makes a seamless loop from a description, CLAP scores it against other everyday sounds; each tool shows what its last run cost in time and memory
- Image inputs for tools (upload in the form, by API or MCP, or another job's output) and click points on the image; SAM cut-out as the first image tool (transparent PNG, mask, check image)
- Redesign across every page: a live memory gauge in the header (held models as segments, hotter near full), three distinct surfaces (page, panels, inset fields), self-hosted Instrument Sans, sentence-case labels; Chat gets a model toolbar and a fold-away system prompt, Tools a form beside the tool's details, Jobs status-striped rows, the roadmap a status column with counts, Docs a side index
- Memory readout: footer shows memory in use, swap and models held; every job records its peak (machine, ForgeHorde and tools, Ollama, MLX, swap growth)
- MLX against Ollama on Qwen3.5 9B 4-bit: MLX about 30% faster (33.6 against 25.8 tok/s) with a lower memory peak and no swap growth; MLX now unloads after 5 idle minutes like Ollama
- Save as prompt on Chat and Compare: keep a system prompt under a name (`data/prompts.json`), listed under Yours, deletable; shipped prompts stay read-only
- Compare page: one prompt to several models side by side, with a Markdown digest to copy; Copy and Compare on every chat message
- Models that think regardless of the switch (Qwen3 Thinking editions) have their reasoning folded into Thinking instead of the answer
- MLX models download only on request, as a job with progress, never silently from chat
- Logs page: job, chat, MCP and server events with full detail, and the call audit; tool pages keep a short message
- First version: FastAPI server, static UI, chat over Ollama and MLX with saved conversations, coding bench with four tested tasks, tool plug-ins with Kokoro voices as the first, one-at-a-time job queue
- Agent access through REST and MCP with per-agent scoped keys kept in the Keychain and an audit log of every call
- Research cards for eleven pixel-art, sprite, map and 3D repos and datasets, licences read from each source; roadmap through local coding assistants, a model on Moddable's own data and a server install

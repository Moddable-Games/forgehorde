# Roadmap

What ForgeHorde has built, section by section. Open work lives in GitHub issues, labelled `next`, `later`, `idea` or `parked` and by area: [all open issues](https://github.com/Moddable-Games/forgehorde/issues).

## 1. Foundations

One console, one queue, one audit log, so every model and tool after this is a plug-in, not a project.

Done:

- FastAPI server, static UI, REST API with live reference at /api/docs
- Scoped agent keys (chat, run-tools, read-outputs, admin) kept in the Keychain; every call audited
- MCP server at /mcp with the same keys and scopes
- One-at-a-time heavy-job queue (16 GB machine)
- Tool plug-in pattern (tool.json + run.py, any Python runtime); Kokoro voices as the first tool
- ForgeHorde's MCP registered in the rpgjs project, one key per agent, so the game's tooling uses it. Result: a scoped agent key (chat, run-tools, read-outputs), read from the Keychain at each connection by bin/forge-mcp-headers; no key is stored in any config file.
- Memory and GPU readout per job (peak RAM, which model is loaded) so heavy jobs can be planned Result: Footer: memory in use, swap and models held (Ollama /api/ps, the MLX model); every job records its peak (machine, ForgeHorde and tools, Ollama, MLX, swap growth). MLX now unloads after 5 idle minutes like Ollama.
- Private GitHub repo msmalley/forgehorde (moved to Moddable-Games/forgehorde on 2026-12-08), set up so work can start from ForgeHorde's own folder
- AGENTS.md and llms.txt at the root (also served at /AGENTS.md and /llms.txt) so any agent (Codex, Aider, Continue and others) finds the API, MCP, OpenAI endpoint and plug-in docs
- Provenance beside every output: <file>.provenance.json with tool, model, licence, inputs, seed and job; bin/forge-copy carries it into a project (and rebuilds one for older jobs)
- Score history: every bench and eval score by date (re-scored with today's rules), corpus size per build, charted on the Overview with a table view

- Overnight window: jobs queued as overnight run only between 23:00 and 07:00 (settings `overnight_window`), and a morning summary of what ran, what failed and what still waits goes to the event log and the Jobs page Result: 2026-12-05.

Open: [#37](https://github.com/Moddable-Games/forgehorde/issues/37)

## 2. Local chat and coding assistants

Know what open models can do on this laptop before paying for anything bigger.

Done:

- Ollama chat: Qwen3.5 9B (general), Qwen2.5-Coder 7B and MiMo-V2.6 9B (coding) Result: 2026-11-20: MiMo-V2.6 9B and Gemma 4 E4B removed (beaten by Qwen3.5 9B on every board); their scores stay on the boards, marked removed.
- MLX chat beside Ollama on the same model (Qwen3.5 9B 4-bit) to compare speed and memory Result: 2026-11-12, same prompts, thinking off: MLX 33.6 tok/s against Ollama 25.8 (about 30% faster), first token 0.37 s against 0.8 s warm, peak machine memory 14.2 GB against 16.1 GB, and Ollama pushed 4.5 GB into swap where MLX added none. MLX is the faster way to run a model ForgeHorde holds itself.
- Coding bench: 20 tasks with tests, side by side, from our own repos (walk-grid, bump.sh, autotiles, cars, building-fx, the job pipeline, docs rules), each with a reference solution checked by bin/bench-check.py; "Every task" runs a suite with a scoreboard
- Agentic coding test: Aider (Apache 2.0, sandboxed) on qwen3.5:9b through /v1 fixed a two-bug function on a throwaway branch, tests passing after its own test-and-retry loop Result: Licence check, 2026-11-12: Aider Apache-2.0 (last release v0.86.0, August 2025), Continue Apache-2.0 (active), OpenHands MIT (now an Electron app plus Docker sandbox). Aider is the lightest fit. Trial 2026-11-12: two commits, all tests passing, about 9 minutes, 2.1k tokens sent and 1.4k received; the record is on its Research card.
- colibri trial: Qwen3.6-35B-A3B (21 GB, more than this machine's memory) streamed from the SSD, CPU only; timed cold and warm, then a backend through its OpenAI-style server if usable Result: 2026-11-13: about 2 tok/s on the CPU in 2.8 GB of memory (cold 47.8 s, warm 43.4 s for a 75-token answer, no swap). Added as the colibri backend for chat and one full eval run, queued last (docs/trials/colibri-qwen36.md). Evals 2026-11-14/15 (about 14 hours for five runs): rulebook 9 of 50 closed book, 43 with search; engine issues 0 closed, 6 word search, 4 hybrid: no better than the 4-9B models on either set.
- Four newer small models on the eval board: Gemma 4 E4B, Qwen3.5 4B, Ministral 3 8B, Phi-4 mini (all Apache 2.0 or MIT); closed book and word search on both sets Result: 2026-11-14 (rerun after a power cut): rulebook with word search 40-43 of 50 (Phi-4 mini 43, Gemma 4 40); engine issues with search 8-12 of 40 (Ministral 12 hybrid); Workbench 9-11 of 20 for Gemma 4, Qwen3.5 4B and Ministral, Phi-4 mini 3. None beats qwen3.5:9b overall.
- Repo question answering: index a project (rpgjs, moddable) and ask a local model about it with retrieval (2026-11-16: corpus rpgjs, 237 files, 2,404 passages with embeddings; Chat has "Answer from <corpus>", passages shown under each answer. Set "Neon Knights repo questions", 12 quoted answers, Qwen3.5 9B: 0 of 12 closed book, 10 of 12 with word or hybrid search; both misses were passages the search did not find.)
- OpenAI-compatible endpoint served by ForgeHorde (/v1/chat/completions and /v1/models behind the agent keys, streaming, reasoning kept apart), so Aider, Continue, Codex and Open WebUI use the local models
- Inkling 2 Mini (Thinking Machines, 2026-11-20, Apache 2.0; 26.4B MoE, 3.4B active, reads images): after the comic tests, a 2-bit GGUF (unsloth UD-IQ2_XXS 8.5 GB or UD-Q2_K_XL 9.1 GB, plus the 0.6 GB vision file) on the bench and as the comic planner (script to panels, captions, page checks); its own guide asks for 32 GB, so expect swap on 16 GB and test the quality loss against Qwen Result: Tried 2026-11-21: out of GPU memory twice on 16 GB, parked (docs/trials/inkling-2-mini.md).
- Chat as the guide to ForgeHorde: with Uses ForgeHorde on, the model looks up the docs and records, lists the tools, reads a tool's inputs, queues runs (a person from People attached and their rules checked), checks jobs, and reads People, Scripts and Designs, through Ollama's own tool calling; each step shows under the answer Result: 2026-12-05, Qwen3.5 9B: answered how-to questions with the right tool, and queued a correct pixel-art run of The Knight after the guards sent it back for their People entry and the hidden-face sentence. At most 8 steps and 3 runs a message; Ollama models that call tools only.

Open: [#7](https://github.com/Moddable-Games/forgehorde/issues/7), [#8](https://github.com/Moddable-Games/forgehorde/issues/8), [#9](https://github.com/Moddable-Games/forgehorde/issues/9)

## 3. A model on Moddable's own data

The route to becoming a better AI engineer: own the data, the training and the evaluation.

Done:

- Gather and clean a corpus: Moddable docs, engine code, game rules (the rules corpus behind the board tables), issues; licence and privacy check per source Result: bin/corpus-build.py with catalog/corpus/moddable.json (sources chosen by Mark, 2026-11-12): moddable-rules, moddable-engine, moddable-tools and moddable-web, git-tracked files only, agent notes, auth files and build output left out, secret patterns checked (none found). 1,304 documents, 11.3 M characters: 570 rulebook pages, 710 code files, 24 docs. Licence per document: Moddable's own rulebooks CC BY-SA 4.0 (traditional games' rules public domain); third-party RPG systems by their folder's own licence line (CC BY 4.0, CC BY 3.0, OGL 1.0a, BRP OGL, CC BY-SA 4.0); engine, tools and web have no licence file (Moddable-Games, all rights reserved); moddable-tools is private, so anything trained on it stays private. Flagged: three mahjong files (riichi, zung-jung) restate a CC BY-NC-SA source; leave them out of any model used commercially. Output data/corpus/moddable/ (docs.jsonl + manifest.json, not committed).
- An evaluation set first: 50 questions with checked answers, run through the bench before any training Result: catalog/eval/moddable.json: 50 questions, each answer quoted from the corpus and checked word for word; approved by Mark 2026-11-12. Closed-book runs queue from the Evals page.
- Retrieval baseline: word search (BM25) and word plus meaning search (Qwen3-Embedding 0.6B, rank fusion) over the corpus, feeding local chat models; scored on the same 50 questions. Word search puts the answer in front of the model for 48 of 50; meaning search added nothing yet (47)
- Engine issues as an evaluation: 40 closed moddable-engine issues, answer key from the commits citing each (bin/engine-issues-set.py); closed book, word search and hybrid runs

Open: [#10](https://github.com/Moddable-Games/forgehorde/issues/10), [#11](https://github.com/Moddable-Games/forgehorde/issues/11)

## 4. Existing local models as tools

Models already on this machine (27 GB in the Hugging Face cache) become buttons and MCP calls instead of one-off scripts.

Done:

- Image models against SDXL on our pixel-art prompts: Z-Image-Turbo and FLUX.2 Klein 4B (Apache 2.0, 4-bit mflux copies, 10.5 GB together); time, memory and the pictures side by side Result: Trial 2026-11-14 (docs/trials/image-models.md): FLUX.2 Klein 4B about 1 min an image in 9 GB, Klein 9B 2 min, Z-Image-Turbo 3.2 min, SDXL 2 min in 17 GB with swap. Title screens: Klein with the hero illustration as reference keeps the actual hero; SDXL weakest. Signs are gibberish, magenta backgrounds come out pink, no model tiles a ground. Wrapped as the image-models tool.
- Image models tool: Z-Image-Turbo, FLUX.2 Klein 4B/9B (mflux) and Qwen-Image 2.1 (stable-diffusion.cpp), reference images for Klein and Qwen, every engine sandboxed Result: 2026-11-15: one tool, a model per run; the trial's 27 script-made pictures brought in as jobs (bin/gallery-import.py) with the inputs that make them again. 2026-11-20: Qwen-Image 2.1 and its Turbo removed from the tool and the machine (15 GB): dark, 20-25x slower than Klein, non-commercial.
- Gallery page: every picture and sound the tools made, filtered by collection, model, tool and prompt words; a collection as prompts against models; Run again and Use as reference Result: 2026-11-15: replaces the one-off comparison page made for the image trial. Tool runs take a collection and a label (form, REST, MCP).
- Qwen-Image 2.1 (Qwen research licence, non-commercial) on the trial's ten prompts through stable-diffusion.cpp (done 2026-11-16: 23-29 min a picture, 9-15 GB; dark on our prompts, black ground; good hero with a reference. Not adopted: Klein 4B is faster and Apache 2.0. docs/trials/image-models.md) Result: Built 2026-11-15 (Metal, sandboxed, no network). First picture: 768 px vending machine in 12.7 min, 5.4 GB; the ten trial pictures queued in the trial's collection.
- Kokoro voices with the Neon Knights treatments
- Stable Audio Open ambience beds, checked by CLAP Result: Ambience beds tool: seamless loop or one-shot up to 44 s, then CLAP ranks the prompt against 12 everyday sounds. A 12 s rain-and-traffic bed took 76 s at 40 steps; it peaked at 16.9 of 17.2 GB and grew swap by 8 GB, so run it with nothing else loaded. 2026-11-20: MOSS-SoundEffect added as a model choice (or both from one prompt); MOSS-Audio's notes as an optional check, and a Sound check tool for any sound.
- ACE-Step 1.5 music sketches (MIT, MLX on Mac); MusicGen dropped (CC BY-NC weights); YuE2 for comparison (CC BY-NC) (music-sketch tool, 2026-11-16: 2B turbo + 1.7B MLX planner, sandboxed; 30 s of trip hop in 136 s, 75 s of it loading; asked for D minor, 143 of 144 notes Basic Pitch heard are in D minor. YuE2 left out: weights CC BY-NC.)
- Stable Audio 3 Medium (downloaded to ~/ai/stable-audio-3-medium, Stability AI Community Licence) against ACE-Step 1.5 on the same music prompts: keep the better one, remove the other's files Result: Both kept (2026-11-25): Stable Audio 3 sounds more polished and is about 15 times faster; ACE-Step keeps lyrics, vocals and the planner. The Music tool has an engine choice (docs/trials/stable-audio-3.md).
- SAM 2.1 cut-outs (click points in the UI, mask out) Result: SAM cut-out tool: transparent PNG, mask and a check image; about 2-4 s per cut on the M1 Pro, 13.5 GB machine peak. One click took a whole building; a keep click on its neon sign plus a leave-out click on the roof took the sign alone.
- Depth Anything V2 depth maps for parallax and elevation tests (depth-map tool, 2026-11-16: Small, Apache 2.0, 3.4 s for 1344 x 768 on MPS; depth layers cut at natural breaks as transparent PNGs)
- SDXL + pixel-art-xl and controlnet-tile image generation (heavy: queue only) Result: Wrapped as the sdxl-image tool (image, seamless, structure; base, pixel LoRA, pixel-party): 768 px pixel-art test in 28 s load + 51 s on MPS, offline from the local cache.
- Image tools need an image input field in tool.json (upload, then path to run.py) Result: image and points input types: upload in the form (or POST /api/uploads, MCP upload_image), or another job's file as job:<id>/<file>; points are clicks on the image, shift-click to leave out.
- Whisper voice check (whisper-large-v3-turbo, MIT): transcribe each voiced line and compare it with its script, as CLAP checks the beds Result: voice-check tool: every scripted line (744) mapped to its recording; word error rate after spelling out numbers, titles and British spellings. First run 2026-11-12: 180 intros in 4 min, 16 flagged, none missing; real finds include names said wrong (Khepri, Amunet, Kwame, Corvin) and the shrine priest's 神主 heard as 看護師.
- BiRefNet cut-outs (MIT) beside SAM 2.1: whole-object background removal without clicks, compared on the same art Result: birefnet-cutout tool, sandboxed first; clean edge where normalise.mjs left a grey fringe (docs/trials/birefnet-vs-normalise.png).
- Art clean-up tools from rpgjs normalise.mjs and check-art.mjs: find magenta left in, white fringes round complex shapes and holes cut into textures, then re-cut; first on the early buildings and noodle bars Result: art-check tool: key colour, pink and dark-magenta rim, grey or white fringe, small holes, soft alpha; folder scans ranked, repaired copies beside. Scan 2026-11-12: 32 of 35 buildings-v001, all four noodle bars, 19 of 30 landmarks-v001 worth repairing; v003 mostly clean.
- Local vision model (Qwen2.5-VL 7B through Ollama): caption the art library, check generated images against their prompt, describe rooms for the interiors directory Result: vision tool (Qwen2.5-VL 7B, Apache 2.0, through Ollama): caption, check against a prompt, or ask; about 18 s an answer. On the SDXL noodle stall its caption was right (a market stall with fruit and bottles) but its prompt check still said 'close' to a noodle stall: captions good, checks need a second look.
- Demucs stem separation (MIT): drums, bass and the rest from library samples for LMMS song plans (stem-split tool, 2026-11-16: HTDemucs 4 or 6 stems on MPS)
- Basic Pitch audio to MIDI (Apache 2.0): melodies from samples or a hum into notes for lmms-song.py (audio-notes tool, 2026-11-16: ONNX on the CPU; bass stem of APARTMENT_01 checked against its song plan, 48 of 49 notes right)
- Apply art-check repairs to the in-game buildings: review the repaired copies, then rebuild and upload the master sheets (pieces keep their Studio settings) Result: 2026-11-13: 67 repaired buildings (4 noodle bars, 35 v001 buildings, 28 landmarks) copied in with provenance, originals kept in art/_backup/2026-11-13-before-art-check. Six sheets changed (shops, services, homes, towers, hazed, landmarks), every piece the same size and place; uploaded to the same Studio ids, hand-set hitboxes kept.
- Voice check for Japanese and Chinese by reading, not spelling (a kana reading for both sides, e.g. fugashi + UniDic), so kanji against kana stops counting as an error (2026-11-16: Japanese as UniDic pronunciation kana, Chinese as toneless pinyin)
- Re-record the lines the voice check flags (names spelt for the voice, e.g. Kepri for Khepri), then check again Result: 2026-11-12: rpgjs speak-intros.py reads an optional say field (Kokoro inline phonemes, kana for misread kanji). Nine intros re-recorded and uploaded to Studio (36 placements); flagged intros 16 -> 10, the rest Whisper's own spelling (Toby, Brand), the cyborg treatment (Corbin) or kanji against kana.
- 3D model as code: a local 4B model writes a three.js page that builds a described model, with a GLB export; the Gallery shows it live and sandboxed, with a still on its tile Result: 2026-11-20, glb-coder tool (Qwen3.5-4B GLB-3D-Coder in Ollama, about 15 min per model).
- Voice from a voice: a few seconds of speech give new lines in a voice close to it but not the same, a different voice per take Result: 2026-11-20, voice-clone tool (MOSS-TTS-Nano, about 15 s a take); Gallery sounds offer New voice from this.
- Turn an object: one picture of an object redrawn from a new angle (TripoSR's turned view, then Klein in the original's style or as a photo), to make references at exactly the angle another model needs Result: 2026-11-20, turn-object tool. Stable when the prompt names the turned view as the thing to redraw and also says the angle in words (three seeds each, collection Re-angled references).
- Redraw as vector: a picture redrawn as a small SVG whose shapes are grouped and named by part, each drawn whole, for recolouring, print and rig parts Result: 2026-12-04, unlimited-svg tool (Unlimited-SVG, MLX 8-bit, heavy lane, about 3 minutes a try). Preparation left open (transparency colour, crop to subject, margin, smooth or hard-pixel scaling, padding) with tries per run by seed or temperature sweep, a part sheet per try and settings.json beside the results, until we know what suits each kind of picture.

## 5. Sprite and map pipeline research

The repos on the Research page, tried one at a time, kept only if they beat what we have.

Done:

- unfake.js against normalise.mjs on the same ChatGPT art Result: Run sandboxed, 2026-11-12 (CLI built from the repository, writes limited to a trial folder). Grid detection is no help on ChatGPT building art: it returns a scale for anything (8, 12, 10, 10 on the four noodle-bar sheets, the weak peaks of a grid test that finds no real grid), right on a hard 5x grid, double (9) on a soft 4.5x one; at those scales a 108 px door would shrink to about 11 px against our 88-96 px contract. Its dominant-colour downscale is better than our area-average at our own scale: neon lines stay sharp and colours flat where area-averaging smears glow into mud (docs/trials/unfake-vs-normalise.png); awnings get a little speckle. Ported 2026-11-12 as rpgjs normalise.mjs `sample: "dominant"` (our own code after unfake's method, credited; no GPL code): default output unchanged byte for byte on all four noodle bars; on NOODLE_BAR_04 (scale 0.85) neon and vines come out crisper (docs/trials/normalise-dominant-option.png). Most of the gain is simply not averaging: nearest-neighbour looks almost the same; dominant falls back to the average on noisy cells. Committed art not replaced.
- Pixelbolt effects against building-fx.py steam and neon Result: Run sandboxed, 2026-11-12 (v0.15.0, no dependencies; compile + gif in under half a second). Its steam-vent recipe is a real fluid simulation, but drawn as opaque three-tone blobs with hard edges and its own pipe: clean pixel art, out of place on the painted ChatGPT buildings, where building-fx.py's steam (soft, see-through wisps from the building's own pixels) blends in (docs/trials/pixelbolt-vs-building-fx.png). It has no neon flicker to compare; ours already reads each sign's own pixels. Not adopted for building effects; worth keeping for a native low-resolution pixel-art set, where its recipes and MCP server would fit.
- WaveFunctionCollapse on a district char-grid plan, checked for walkability (wfc-layout tool, 2026-11-16: 4 x 4 patterns, ranked by joined ground, edges reached and closeness to the example's mix)
- Atelier for agent pixel touch-ups over MCP (2026-11-16: works sandboxed; draws from scratch only, cannot edit an existing PNG, so trialled, not adopted)
- Sprite sheet tool (2026-11-16): a character picture or a board of frames into sheet.png, GIFs and manifest.json, on one palette at the art's own pixel size; the no-model baseline animates one front view (idle, walk, hop, hurt) from its own pixels. Klein medic: 5.5 px grid found, 85 x 170 cells, under a second; Klein hero: the long robe shows a step at the hip in the walk (the puppet limit). Board split round-trips a walk row frame for frame.

Open: [#12](https://github.com/Moddable-Games/forgehorde/issues/12), [#42](https://github.com/Moddable-Games/forgehorde/issues/42)

## 6. Beyond this laptop

ForgeHorde should install elsewhere unchanged; only settings differ.

Done:

- Settings file (forge.json): host, port, data folder, runtimes, model lists
- Remote backend: any OpenAI-style server (self-hosted vLLM, llama.cpp, a GPU box) listed under `remote_servers` appears as models beside the local ones, its key read from the Keychain Result: 2026-12-05, checked against Ollama's own /v1 as a stand-in server: models listed, answers streamed with thinking kept apart, speed measured, a server that does not answer lists nothing.

Open: [#13](https://github.com/Moddable-Games/forgehorde/issues/13), [#15](https://github.com/Moddable-Games/forgehorde/issues/15), [#16](https://github.com/Moddable-Games/forgehorde/issues/16)

## 7. One studio for every asset

Long term, ForgeHorde becomes a single studio for every asset. Everything a tool generates stays editable (layers, tracks, frames, keyframes rather than flattened files, as OpenFilm keeps a film as editable pages), and people working in the editors can call any tool from them: cut out, upscale, recolour, voice, stem-split, extend a clip. Editors: fork permissive open-source ones and restyle them where the licence allows; build our own lighter versions where it does not, or where a fork would never feel like ForgeHorde. The tools under test now become studio features.

Done:

- Parallax scenes: one picture into a moving depth scene, as video and as a web page that is also an OpenFilm page (parallax tool, 2026-11-16).
- Pixel editor: Piskel (Apache 2.0) vendored and restyled, opening Gallery pictures and saving new job outputs; Atelier (MIT) for agent edits over MCP Result: Not needed: our own Sprite editor in Studio does this (opens Gallery pictures, saves back, agents edit sprites over MCP). Pixelorama was tried first and removed in 0.4.0.
- DAW: openDAW (AGPL-3.0) tried locally, then fork or our own arranger for stems, notes and sketches Result: Our own Audio editor instead (0.5.0): tracks, stems, notes, LMMS projects both ways, WAM instruments (0.7.0); openDAW's AGPL kept it as reference only.
- Video editor: OpenCut (MIT) tried locally; its timeline in a ForgeHorde page for cutting video-tool clips with voices and music Result: Our own Video editor instead: clips, voices, music, ISF effects and transitions with animated settings (0.7.1).
- One look across all three: our tokens, fonts and panels over the forks, or our own editors with theirs as reference Result: All four Studio editors are our own, on ForgeHorde's tokens and panels.
- Pages a tool writes (parallax.html) are served from ForgeHorde's own origin with the owner's cookie: fine for our own templates, but before any tool writes a page from outside content, serve outputs from a separate origin or sandbox them. Result: 2026-11-20: tool pages (the GLB coder's scenes) are served from /pages/<job>/<token>/ with a sandbox CSP (opaque origin, no cookie, no API), shown in a sandboxed frame in the Gallery; plug-ins (WAM, pixelfx) run the same way from their own routes.
- Parallax layers filled by Klein (trial 2026-11-16, docs/trials/parallax-layers.md): for each depth band from the front, paint it magenta on the picture behind and ask Klein to fill it; clean plate and far city worked on the rooftop title, full frame, no shift. Next: a 'layers by fill' option in the parallax tool Result: 2026-11-20: the parallax tool's "Drawn by Klein for every layer behind the front" choice. The fills are chained (each starts from the one before and paints only the next band): one fill of everything nearer at once came back a flat mauve wash. Four layers of the rooftop title: the city behind the monorail drawn whole, about 2 minutes a layer.
- Studio section in the top nav; first tab Pixel editor: Pixelorama's web build served locally (bin/get-pixelorama). Next: send a Gallery picture straight into it and save back to the Gallery Result: Pixelorama was removed in 0.4.0 once our own Sprite editor covered it.
- Sprite editor (alpha), our own pixel editor in Studio: tools, layers, frames, onion skin, playback; sprites saved on the server (/api/sprites) with revision checks so the page and agents edit the same files; Gallery pictures open at their own pixel size
- Sprite editor next: editable movement keys (change a move after applying it, as in the Video editor), shape tweens between key frames, export to the Sprite sheet tool's formats Result: Done: moves stay listed and can be changed or taken out later (frames put back exactly; painting since is noticed), and Save to Gallery also writes the Sprite sheet tool's set (sheet.png with one row per tag, manifest.json, a GIF per tag, preview.gif), 2026-11-20. Earlier: selections with copy, cut and paste; MCP tools; Motion; Effects (pixelfx); long frame strips scroll. Shape tweens between key frames done 2026-12-05 (Motion's third choice: the start frame's shape turns into the end frame's along signed distance fields, travelling with its centre of mass, in the sprite's own colours).

Open: [#17](https://github.com/Moddable-Games/forgehorde/issues/17), [#18](https://github.com/Moddable-Games/forgehorde/issues/18), [#19](https://github.com/Moddable-Games/forgehorde/issues/19), [#20](https://github.com/Moddable-Games/forgehorde/issues/20), [#40](https://github.com/Moddable-Games/forgehorde/issues/40), [#41](https://github.com/Moddable-Games/forgehorde/issues/41)

## 8. Plug-ins from anyone

The editors take effects and instruments in open formats, ours and other people's, so the studio grows without us writing every piece.

Done:

- ISF effects in the Video and Design editors: filters, generators and transitions; our weather pack plus the VIDVOX collection; a browser check that lists what runs
- Animated effect settings in the Video editor: keys along an effect or transition clip, each setting moving from key to key with an ease (steady, speed up, slow down, smooth, jump); shared code in js/fx/keys.js for the other editors
- Effect kinds named and marked everywhere: filter (changes the picture under it), generator (draws its own), transition (one picture into the next)
- pixelfx (MIT) pixel effects in the Sprite editor: 244 effects previewed in a sandboxed frame, added as a layer over an animation or opened as a sprite, in their own colours or the sprite's palette Result: 2026-11-20, plugins/pixelfx (install.py pins the commit).
- Video: drag keys along the timeline, copy and paste them, and the same keys for movement (paths with more than a start and an end) Result: 2026-11-20: a clip's movement has points between its start and end (each with its own ease; Add point here, change it, delete it); effect keys and movement points are diamonds on the clip that drag along the timeline (kept in order, snapping to edges and the play head); Copy and Paste here for one key or point, Copy all and Paste all onto another clip. Split and trimming keep them where they are in the film.
- Audio editor: automation lanes for WAM instrument settings (WAM 2 takes timed automation natively) and for effect settings, beside the volume and pan lanes Result: 2026-11-20: "Other settings..." beside Volume and Pan lists every effect setting with a live control (41 across the 10 effects, plus wet/dry for each) and every WAM 2 instrument parameter (Synth-101: 25). Effect lanes play live and in exports; WAM lanes are played into the instrument's render as timed parameter events (ramps in 0.1 s steps). Checked: an Amplifier volume lane fades as predicted; a Synth-101 filter lane moves the render's brightness from 932 to 2945 Hz across two bars. Not lanes: settings that rebuild a buffer or curve (reverb size and colour, distortion drive, filter types, LFO depths of the flanger and delay); WAM 1 instruments.
- WAM instruments and effects in the Audio editor, each in a sandboxed frame on its own origin (third-party code must not reach the API): WAM 2 community plug-ins (Synth-101, Spectrum Modal, DRM-16, reverbs, amps) and the legacy WAM 1 synths (OB-Xd, Dexed, DX7, TAL-NoiseMaker, Yoshimi), all tested and sounding in Chrome Result: 0.7.0: five WAM 1 synths and WAM 2 Synth-101 and Spectrum Modal in the Audio editor, each in a sandboxed frame from /wam/; Record keys or Render the track.

- ISF packs installed from a URL (a GitHub repository, a .zip or one .fs file) for local use only, with the licence found recorded in pack.json and the folder kept out of the repository Result: 2026-12-05, plugins/isf/install.py; tried on nwhetsell/isf-shaders (29 effects, no repository licence, so recorded as "none found: do not redistribute") and a single VIDVOX file, both then removed.

Open: [#21](https://github.com/Moddable-Games/forgehorde/issues/21), [#22](https://github.com/Moddable-Games/forgehorde/issues/22), [#24](https://github.com/Moddable-Games/forgehorde/issues/24)

## 9. Characters, stories and connected work

ForgeHorde's strength is a private studio where your own characters, art and models connect: a character, its approved pictures, voice and LoRA are known to every tool, every result can be kept or rejected, and chat can drive the tools. Comics and manga are the first real test (rpgjs's District 42 issue #1).

Done:

- Queue control (2026-11-21): urgent, normal and overnight priorities; move a waiting job to the top, up, down or to the bottom; pause and resume each lane (the running job finishes; the pause holds across restarts); cancel every waiting job of a collection; estimated start and run times from past runs; waiting jobs survive a restart and an interrupted job runs again once; idle Ollama models are unloaded before a heavy job. On the Jobs page, REST and MCP
- Talking portraits: a faceset and a voiced line as a talking head, for animatics and in-game dialogue Result: Talking head tool (Ampixa talkinghead, Apache 2.0, Core ML), 2026-11-30. Follow-up in issue #3.
- Compare board: one tool's settings run across ticked models and the values of one other setting (seed, strength, a style), all in one collection laid out in the Gallery as a table, a row per value and a column per model Result: 2026-12-05, on every tool form (24 runs at most).
- People known to every tool: Generate, Redraw, SDXL, Anima, RD Flow and video forms have a Person box (pick someone and a kept pose: their tags, words, Avoid list and kept picture fill the form), the run records the person, and runs that break their rules are refused (gendered words for a neutral character, a hidden face not guarded); Chat's Knows the People puts the cast in the system prompt; Gallery files go to a person in one click, a music theme is a kind of sound they keep Result: 2026-12-05. The person's LoRA waits for LoRA training ([#27](https://github.com/Moddable-Games/forgehorde/issues/27)).
- Approvals on any Gallery picture or sound: keep or archive with a note, file kept media with a person (reference, pose, game, scene; voice, line, theme) or a place; a person's own media are kept or rejected with a note on the People page Result: 2026-11-23, closed 2026-12-05. A panel's version follows the story editor ([#29](https://github.com/Moddable-Games/forgehorde/issues/29)), a LoRA set LoRA training ([#27](https://github.com/Moddable-Games/forgehorde/issues/27)).

Open: [#2](https://github.com/Moddable-Games/forgehorde/issues/2), [#3](https://github.com/Moddable-Games/forgehorde/issues/3), [#27](https://github.com/Moddable-Games/forgehorde/issues/27), [#29](https://github.com/Moddable-Games/forgehorde/issues/29), [#30](https://github.com/Moddable-Games/forgehorde/issues/30), [#31](https://github.com/Moddable-Games/forgehorde/issues/31), [#32](https://github.com/Moddable-Games/forgehorde/issues/32), [#33](https://github.com/Moddable-Games/forgehorde/issues/33), [#34](https://github.com/Moddable-Games/forgehorde/issues/34), [#35](https://github.com/Moddable-Games/forgehorde/issues/35), [#36](https://github.com/Moddable-Games/forgehorde/issues/36)

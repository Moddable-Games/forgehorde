# Blog notes: ForgeHorde

Raw material for posts on smalley.my and for the CVs, gathered while the work happened. Facts only, each with where it can be checked (changelog date, trial record, file). The writing itself happens in the smalley-website project, in Mark's voice.

Not yet public: ForgeHorde has no homepage and the repo (Moddable-Games/forgehorde) is private; its homepage is https://forge.moddable.games. Decide before publishing: a homepage, an open or closed repo, and how to word the FLUX.2 Klein 9B licence (FLUX Non-Commercial License v2.1: §2(d) lets outputs be used commercially, but running the model is limited to testing and non-production R&D, and §4(a) bars "data produced by the FLUX Model" for commercial or production purposes; decided 2026-12-09: pictures we make on our own machine are used publicly under 2(d), and the model is never offered to anyone else. Read 2026-12-09 from huggingface.co/black-forest-labs/FLUX.2-klein-9B/blob/main/LICENSE.md).

## What it is, in one paragraph

A private studio that runs open models on a 16 GB Apple Silicon laptop: chat and coding models, image, video, voice, music and sound models, each wrapped as a tool with a form, a REST call and an MCP call, behind scoped agent keys kept in the macOS Keychain and an audit log of every call. Around the tools sit editors (sprite, audio, video, design), a gallery that works as an inbox, and a cast and places hub that keeps a story's characters and locations with their approved pictures, voices and rules. No cloud service, no credits, no ComfyUI: every model runs through its own engine, sandboxed with no network.

## The arc (12 to 30 November 2026)

- 12 Nov: started as a model console for a game project (Neon Knights): chat over Ollama and MLX, a coding bench built from the project's own tools, one-at-a-time job queue, REST + MCP with Keychain keys. Named ForgeHorde the same day.
- 12-13 Nov: evaluations on Moddable's own data. A 1,304-document corpus with licences per source, 50 rulebook questions with answers checked word for word, 40 closed engine issues scored by the files their fixes changed. Retrieval took the best small model from 6 of 50 to 44 of 50.
- 15-17 Nov: image, video and audio tools (FLUX.2 Klein, Wan 2.2, Stable Audio Open, ACE-Step, Demucs, Basic Pitch, Depth Anything), parallax scenes with weather and city lights, a Gallery.
- 16-19 Nov: "one studio for every asset": own Sprite, Audio and Video editors (Pixelorama removed once the Sprite editor covered it), LMMS projects both ways, WAM synths and ISF shader effects as plug-ins in sandboxed frames, a Design editor that exports print PDF in CMYK.
- 20-22 Nov: comics. Cast and Places as first-class objects, comic pages built from a Markdown script with lettered balloons, panels drawn with character references and redrawn by anime models, the Anima model added.
- 23-24 Nov: curation and control. Gallery as an inbox, queue priorities and pausing, editing a waiting job, failed jobs that explain themselves, a pixel art LoRA trial.

- 25-29 Nov: 3D. A Scene editor with PBR materials (PBRify picked after a four-way model test), path-traced pictures, and Make realistic: a low-poly model photographed from four sides, redrawn by Klein and projected back onto the model as its texture.
- 30 Nov: talking characters. A Talking head tool (Ampixa, Apache 2.0, Core ML), an Expressive speech tool with five voice models on Apple's MLX (VoxCPM2 the default after a blind listen), 290 procedural shader studies as an effect pack, and See-through layer splitting made to run on the Mac. The roadmap and research pages moved out of the app into docs/ and 41 GitHub issues.

Size by 30 Nov: 36 tools, five editors (sprite, audio, video, design, scene), 41 open issues for what comes next.

## Numbers worth quoting (each checked)

| Claim | Source |
|---|---|
| MLX about 30% faster than Ollama on Qwen3.5 9B 4-bit (33.6 against 25.8 tok/s), lower memory peak, no swap growth | changelog 2026-11-12 |
| Retrieval: Moddable questions 6 of 50 closed book to 44 of 50 with four corpus passages (MiMo-V2.6 9B) | changelog 2026-11-12 |
| Neon Knights repo questions: Qwen3.5 9B 0 of 12 alone, 10 of 12 with the repo's passages | changelog 2026-11-16 |
| A 35B mixture-of-experts model (Qwen3.6-35B-A3B, 22 GB) running in under 3 GB of memory at about 2 tokens a second | changelog 2026-11-13, colibri trial |
| Tiny video decoders turned a 3 hour decode into minutes | docs/trials (video), changelog 2026-11-15 |
| Wan 2.1 FLF2V 14B: about 3 hours for 33 frames, nothing usable, removed | changelog 2026-11-18 |
| Audio editor mix within 0.2 dB of LMMS's own render | changelog 2026-11-18 |
| Voice check: Whisper over 744 scripted game lines; the real finds were names said wrong ("Amunet" heard as "I'm a net") | changelog 2026-11-12 |
| Pixel art LoRA trial: the kept one (adirik, Apache 2.0) at 65-76 s a picture against 120-137 s for the SDXL route, cleaner outlines; it painted its own trigger word onto signs until the word was dropped | docs/trials/pixel-loras.md |
| About 55 GB freed in one tidy-up after trials | changelog 2026-11-20 |
| Six acted lines (calm, angry, sad, whispered, laughing, excited) through six voice models, every take checked by Whisper against the script: Kokoro, Chatterbox and both Qwen3-TTS modes word-perfect on all six; Dia garbled one line and looped "bye-bye" for 17 s on another; VoxCPM2 read its acting instructions aloud until the cloning prompt was dropped, then word-perfect | docs/RESEARCH.md (latest round), collection "Expressive speech 2026-11-30" |
| VoxCPM2 (Apache 2.0, 3.2 GB at 8 bits) clones a voice and acts to a written instruction in one call, about 13 s a line on an M1 Pro | docs/RESEARCH.md |
| Talking heads at about 70 ms a frame on an M1 Pro (Core ML on the GPU; Apple's Neural Engine failed the model's own quality check) | docs/RESEARCH.md |
| See-through: a CUDA-only layer splitter running on a Mac after changing 8 device lines; 67 min and a 21 GB peak at 768 px on 16 GB | docs/RESEARCH.md, tools/see-through |
| 290 shader studies packed as an effect library, 284 usable; the slowest take 2.4 s a frame | docs/RESEARCH.md |

## Design choices that make it more than a model launcher

- **Local only, by rule.** No third-party APIs, no credits, offline weights. Every research card records the licence read from the source; tools that needed a paid service were dropped.
- **Outside code runs sandboxed first.** Cloned repos and engines run under a macOS sandbox-exec profile: no network, writes only in their own folder, no reads of keys, SSH, cloud credentials or private projects (`tools/image-models/engine.sb`).
- **Agents are first-class users.** Same tools over REST and MCP, per-agent keys with scopes (chat, run-tools, read-outputs, admin), only hashes stored, every call audited. An agent can ask for a review; only the owner can approve it.
- **One heavy job at a time.** A 16 GB machine cannot hold two big models. The queue has a heavy and a light lane, priorities, pausing that survives restarts, and records each job's memory peak and swap growth. When macOS itself stops a job under memory pressure (exit code -15), the job card now says so in plain words.
- **No ComfyUI.** Each model gets a direct engine (mflux, stable-diffusion.cpp, diffusers, llama.cpp), so nothing depends on a node graph or its plug-in manager.
- **Provenance on every output.** A file beside each result names tool, model, licence, inputs and job, so a picture can be traced and made again ("Run again").
- **Editors keep work editable.** Sprites, songs, films and designs are saved on the server, so the page and an agent edit the same object; what the editor shows and what it exports are drawn by the same engine (Skia in both).
- **Story objects, not just files.** Cast and Places hold a character's or location's rules (the game's hero never shows a face, skin or gender), approved references and voice, which the drawing tools read.

## Lessons that make good paragraphs

- Klein follows the first reference picture's pose and ignores a pose drawn in the second; boards of several views hold a character far better than asking for one view (docs/trials/sprite-animation.md).
- Video models move a figure only if the start picture is already in motion: Wan 2.2 held a standing hero still and walked one drawn mid-stride.
- A LoRA's trigger word can end up painted on the picture; the style survived without it.
- Speed numbers from model cards do not transfer: "a few seconds on an M4" for Stable Audio 3 Medium was on CUDA; the Mac path is a separate MLX build with its own weights.
- Memory pressure, not bad prompts, explains most "failed" generation jobs on a 16 GB laptop; the fix was in the queue and in telling the user, not in the model.
- Small local models are weak closed book and strong with retrieval over your own data: the case for owning the corpus and the evaluation before any fine-tune.
- Check speech with a transcriber, not your ears alone: Whisper caught a model reading its stage directions aloud ("Furious, shouting, hey!") on all six lines, a wrapper bug rather than a model fault.
- Settings that sound expressive may do little: the talking head's emotion choice barely changed the face; choosing the matching expression from a faceset did far more.
- Memory pressure outlives the job that caused it: after a 21 GB run, the next image job crawled through swap and was stopped by macOS at 11 of 12 pictures. One heavy job at a time is not enough; the machine needs time to settle between them.
- Higher-resolution sources win under scrutiny: the same talking-head model looked far better on a 1024 px photorealistic portrait than on a 341 px faceset cell.

## Possible posts

1. **A private AI studio on a 16 GB laptop.** The tour: what runs, how fast, what it cost (nothing but time and disk), what did not fit. Needs: screenshots of Gallery, Jobs, an editor, the memory gauge; a short screen recording.
2. **Your own data beats a bigger model.** The Moddable evaluation: corpus with licences, word-checked answers, 6 to 44 of 50 with retrieval. Fits the CTO and DevRel CVs. Needs: the scoreboard chart from the Overview.
3. **Agents as users, safely.** Scoped Keychain keys, MCP and REST over the same tools, audit log, reviews only the owner can decide, sandboxed engines. Fits the CTO and RegTech angle (governance, audit trails). Needs: a diagram of key scopes and the review flow.
4. **From game art to comics with open models.** Neon Knights: script to lettered pages, the hidden-identity hero, cast references, what Klein can and cannot do. Needs: Mark's approval of Issue 1 pages first.
5. **Acted voices on a laptop.** Six lines, six models, one character's voice: what laughs, what whispers, what breaks, checked by a transcriber. A listening reel and the Whisper table. Fits DevRel. Needs: the reel published with each model named, and the licence column.
6. **A face that talks, from one picture.** Faceset to talking head, then layers for a rig: the same game character as an anime faceset, a photo portrait and a layered puppet. Needs: the photo facesets, the See-through results and a rig test.
7. **Trial notes as a habit.** Every model tried gets a record (licence, timings, verdict, removed or kept). The pixel art LoRA trial or the sprite animation trial as the worked example.

## For the CVs (issues 13 to 15 on msmalley/smalley-website)

- CTO: designed and built a local AI platform end to end (API, MCP, auth, queue, editors), evaluation-first model selection, licence and provenance tracking.
- RegTech: audit log of every call, scoped keys, sandboxing third-party code, licence checks on generated assets (commercial vs non-commercial models).
- DevRel: plug-in format for tools (tool.json + run.py), OpenAI-compatible endpoint so existing agents connect, docs served to agents (AGENTS.md, llms.txt), trial write-ups.

## Still to gather before writing

- Results still running: photo facesets for the whole cast, See-through on four pictures (full body, close-up, photograph, scene crop), the rig test in Anime2.5DRig.
- The next sprite animation round (issue #12).
- Screenshots in both themes; a short video of the parallax and weather tools.
- Whether to name the models' makers' claims (benchmarks) or only our own measurements. Default: only our own.

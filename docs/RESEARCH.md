# Research

Every model, repository and dataset ForgeHorde has looked at: what it is, its licence, how well it fits (1 to 5), what it took, and the verdict. Trials not yet run are tracked in the open issues: music in [#58](https://github.com/Moddable-Games/forgehorde/issues/58), 3D in [#40](https://github.com/Moddable-Games/forgehorde/issues/40), sprites in [#12](https://github.com/Moddable-Games/forgehorde/issues/12); write-ups of runs are in `docs/trials/`.

Licences were checked on the date given; check again before shipping anything built on them.

## Latest round (2026-12-29): music, 3D and effects

Licences read from each repository or model card on the day. "To try" means tracked in an issue, nothing run yet.

| Name | Licence | Result |
|---|---|---|
| [ACE-Step 1.5](https://github.com/ACE-Music/ACE-Step-1.5) | MIT | Already installed; upstream has only a README change since our commit. LoRA training supports Apple GPUs, but its guide asks for 16 GB of GPU memory and typically uses 17 |
| [ACE Music v1 Flash](https://github.com/ACE-Music/ACE-Music-V1-Flash) | Code Apache 2.0; weights under the ACE Music v1 Flash Community License: commercial use under USD 500,000 a year, an "ACE Music" link in any public product that uses it, no imitating a real singer without consent, outputs may not train other models | Works: backing voices of a finished song, about 7 minutes a song, best at sharing lines between voices (`trials/destinations-unknown.md`). Not a tool yet (#58) |
| [Dettato](https://github.com/kobimusic/dettato) | Apache 2.0 (code and weights) | In use: default of the To notes tool. Note F1 0.82 to 0.99 on three of our songs, Basic Pitch 0.26 to 0.64 (`trials/dettato-stem-fission.md`) |
| [Stem Fission](https://github.com/facebookresearch/stem-fission) | MIT (code and weights) | In use: default of the Stems tool, 5 to 12 dB cleaner than Demucs on our test song. Its reverb remover for vocals is untried (#58) |
| [YuE2-RS-FTW 4.6B](https://huggingface.co/goldhub/YuE2-RS-FTW-4.6B_v2) | CC BY-NC-SA 4.0; individuals may sell their songs | To try (#58) |
| [Neume Singer Flash](https://github.com/neumosys/neume-singer-flash) | Code GPL 3.0, weights CC BY-NC 4.0 | To try (#58), private use: a melody and lyrics in a chosen voice |
| [Overtone](https://github.com/fakerybakery/overtone) | Apache 2.0 | To try (#58): bandwidth back from low-bitrate audio; experimental |
| [DeFormer](https://github.com/facebookresearch/DeFormer) | CC BY-NC 4.0 | Rejected: non-commercial, set up for CUDA only |
| [GNM Body](https://github.com/google/GNM) | Apache 2.0 | To try (#33): a poseable human with 64 joints |
| [Mazat](https://github.com/maravillalabs/mazat) | MIT | To try (#33): rigged VRM characters, MCP server |
| [ProceduralBuildingsThreeJS](https://github.com/achrefelouafi/ProceduralBuildingsThreeJS), [citygen](https://github.com/hxtnv/citygen) | MIT | To try (#40): city scenes |
| [PBR Surface Library](https://github.com/corysimmons/pbr) | MIT | To try (#40): 667 tileable materials |
| [cozywater](https://github.com/LeanEntropy/cozywater), [Facade Crafter](https://github.com/achrefelouafi/Facade-crafter-threejs), [hypbr](https://github.com/wrong-nebula/hypbr), [Bloodshot](https://github.com/anomalyco/bloodshot) | MIT | Optional extras (#40) |
| [slashfx](https://github.com/KanghyuckMoon/slashfx), [pixelfx-extended](https://github.com/hanhandi-git/pixelfx-extended) | MIT | To try (#12): sprite effects |
| [xsheet-studio](https://github.com/lovemage/xsheet-studio) | MIT | To try (#36): layered stills animated to a voice |
| [vfx-forge](https://github.com/kevintngo/vfx-forge) | MIT | Optional: 15 heavy WebGL2 effect scenes, possible video plates |
| [llama.cpp MoE cache](https://llama.app/docs/moe-cache) | MIT (llama.cpp) | To try (#46): models bigger than memory, experts streamed from disk |
| [FLiTo](https://huggingface.co/apple/FLiTo) | Apple ML Research licence | Rejected: runs on Apple silicon, but research only, no product use |
| [ActionMeshV2](https://huggingface.co/facebook/ActionMeshV2) | FAIR non-commercial research | Rejected: also needs NVIDIA |
| [SUPRA-Tex](https://github.com/Supra-3D/SUPRA-Tex) | MIT | Rejected: Linux and NVIDIA only |
| [Qwen-SVG](https://github.com/QwenLM/Qwen-SVG) | None stated | Nothing to run: paper only, no weights |
| [img2threejs](https://github.com/img2threejs/img2threejs) | Apache 2.0 | Rejected again at 2.6.0: it needs a hosted coding agent |
| [comfy-sprite-lab](https://github.com/themessie/comfy-sprite-lab) | MIT code | Rejected as a tool (needs ComfyUI); its clean-up rules are noted in #12 |
| [Patinel](https://github.com/egenbearo1986/patinel-shader) | GPL 3.0 | Rejected: its release targets Windows |
| [MikuDanceStudio](https://github.com/jstzwj/MikuDanceStudio) | MIT | Rejected: Windows and DirectX only |

## Round of 2026-11-30: talking heads, expressive speech, layers

Asked for: talking heads that run locally, and speech that can laugh, whisper and act in the same voice. Licences read from each repository's LICENSE file and model card on the day.

| Name | Licence | Result |
|---|---|---|
| [Ampixa talkinghead](https://github.com/Ampixa/talkinghead) | Apache 2.0 (LivePortrait parts MIT, MediaPipe Apache) | **Adopted**: Talking head tool. About 70 ms a frame on an M1 Pro (Core ML on the GPU; the Neural Engine failed its quality check). Good lip sync on anime facesets and photographs; high-resolution photorealistic portraits look best. Its emotion setting barely shows. Fails when the mouth is hidden |
| [Ditto talkinghead](https://huggingface.co/digital-avatar/ditto-talkinghead) | Weights licence not stated | Not tried: needs CUDA and TensorRT. Ampixa is a small fast copy of it |
| [VoxCPM2](https://github.com/OpenBMB/VoxCPM) | Apache 2.0 (code and weights) | **Adopted, the default** in Expressive speech: clones a voice and acts to an instruction in one call, 30 languages. 8-bit MLX build, 3.2 GB, about 13 s a line. Sounded best in the comparison. Gotcha: with prompt text as well as an instruction, mlx-audio reads the instruction aloud, so the tool clones from the recording alone when instructing |
| [Chatterbox multilingual v3](https://huggingface.co/mlx-community/chatterbox-multilingual-v3) | MIT | **Adopted** (Expressive speech): every word right, fast, one acting-strength dial |
| [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS) 1.7B Base and CustomVoice | Apache 2.0 | **Adopted** (Expressive speech): Base clones, CustomVoice has nine voices of its own that take instructions; never both at once |
| [Dia 1.6B](https://huggingface.co/mlx-community/Dia-1.6B-fp16) | Apache 2.0 | **Adopted** (Expressive speech) with care: `(laughs)` and other cues work, but it garbled one line and looped on a leading `(sighs)` |
| [mlx-audio](https://github.com/Blaizzy/mlx-audio) 0.6.8 | MIT | The engine for all of the above on Apple's MLX |
| [Higgs Audio v3](https://huggingface.co/bosonai) | Research and non-commercial; creator grant with credit | Held: the best controls seen, about 10 GB. In issue #42 |
| [Fish Speech (Drama 3 weights)](https://github.com/fishaudio/fish-speech) | Fish Audio community licence (commercial use under US$500k revenue, no hosted service) | Rejected for now: 23.8 GB even at 4 bits |
| [Orpheus 3B](https://huggingface.co/canopylabs/orpheus-3b-0.1-ft) | Apache 2.0, gated | Rejected: 56.7 GB repository, not in mlx-audio |
| [VibeVoice](https://github.com/microsoft/VibeVoice) | Research only | Rejected: the speech generation code was taken down |
| [MiniMax Speech](https://www.minimax.io/audio) | Hosted service | Rejected: not local |
| [glsl-studies](https://github.com/gokayfem/glsl-studies) | MIT | **Adopted**: 290 procedural material studies as an ISF pack (`bin/glsl-studies-pack.py`, WebGL2 runner in `js/fx/isf.js`); 284 listed, 6 that draw black left out. Terrain studies take up to 2.4 s a frame, so stills rather than video |
| [See-through](https://github.com/shitagaki-lab/see-through) | Code Apache 2.0; weights CreativeML OpenRAIL++-M | **Adopted** as Layers for animation: one anime character to a PSD of up to 23 named, inpainted layers with depth. Runs on the Mac GPU after a small patch (`device='cuda'` to MPS); 67 min and about 21 GB at 768 px on 16 GB, so it runs alone. Its README points to Anime2.5DRig, which rigs the PSD as a live avatar (issue #3) |
| [Light-A-Video](https://github.com/bcmi/Light-A-Video) | Code Apache 2.0; IC-Light weights CreativeML OpenRAIL-M | Not tried: needs SD 1.5 with AnimateDiff, Wan 2.1 1.3B or CogVideoX-2b, no Mac notes |
| [Universal LPC Spritesheet Generator](https://github.com/liberatedpixelcup/Universal-LPC-Spritesheet-Character-Generator) | GPL code; art CC-BY-SA, GPL and OGA-BY | Rejected: 64 px sprites and share-alike art do not fit the game |
| [Comfyui-H3Anim](https://github.com/Ercelcan/Comfyui-H3Anim) | Weights licence unknown | Rejected: ComfyUI only |

## Adopted

### [ACE-Step 1.5](https://github.com/ACE-Step/ACE-Step-1.5)

- Area: music. Fit 5 of 5, effort 2 of 5.
- What: Open music generation: full songs with or without vocals from tags and lyrics, plus remix and repaint. macOS runs its language model on MLX; community 4-bit and 8-bit MLX builds exist.
- Licence: MIT (repository and the ACE-Step/Ace-Step1.5 weights on Hugging Face)
- Fit: Roadmap 4 (music sketches): building tracks are made in LMMS today; ACE-Step can sketch a theme to compare, and is MIT so its output can ship.
- Effort: Official macOS launch path; one ForgeHorde tool like the image tool. Needs: About 10 GB of weights; MLX on Apple Silicon (MPS for the rest, which earlier versions found noisy outside float32).
- Next: Done: music-sketch tool. Next: lyrics and vocals, longer pieces, and its cover and repaint modes (an existing track as the start).
- Checked: 2026-11-16: installed from source (commit ca1e85f) in its own venv, weights 10.1 GB; run sandboxed. Fixes needed: ACE-Step rewrites model code in its checkpoint folder on load (we pre-build a checkpoint folder of links plus the source's code), and its Mac profile holds two copies of the music model (out of memory; use_mlx_dit=False). 30 s in 136 s, peak 25 GB with swap.

### [Aider](https://github.com/Aider-AI/aider)

- Area: agentic coding. Fit 4 of 5, effort 1 of 5.
- What: A terminal coding agent that edits files in a git repository, commits each change and can run a test command after every edit, feeding failures back to the model. Talks to any OpenAI-compatible endpoint.
- Licence: Apache 2.0 (aider-chat 0.86.2, from the package metadata)
- Fit: Driving qwen3.5:9b through ForgeHorde's /v1 endpoint, it fixed a two-bug whole_tiles function on a throwaway branch: one edit, the test run failed, a second edit, all tests passed. Two commits, about 9 minutes, 2.1k tokens sent and 1.4k received.
- Effort: pip install in a Python 3.12 venv; no ForgeHorde code needed beyond the /v1 endpoint. Needs: A ForgeHorde key with the chat scope (OPENAI_API_KEY read from the Keychain at launch), OPENAI_API_BASE=http://127.0.0.1:8765/v1, model openai/<forge model id>. Whole-file edit format suits small local models. Fully offline with LITELLM_LOCAL_MODEL_COST_MAP=True (else it downloads a public model price list once a day) and outgoing network blocked except localhost (verified 2026-11-20). Install: ~/.local/share/forge/aider-venv (Python 3.12).
- Next: Real issue done 2026-11-20 (films.py path points): qwen3.5:9b passed first time with a small change that still needed review; qwen2.5-coder:7b rewrote the file and the test. Next: --edit-format diff with qwen3.5:9b and the test passed with --read so the model cannot change it.
- Checked: 2026-11-12: licence from the installed package's metadata (Apache Software License, LICENSE.txt); installed and run under sandbox-exec with writes limited to the trial folder and private folders, the Keychain and ~/.ssh unreadable; analytics and update checks off; 2026-11-20: network use read from the installed source (aider/models.py ModelInfoManager, litellm get_model_cost_map)
- Trials: `aider-whole-tiles.md`, `aider-film-path.md`

### [Basic Pitch](https://github.com/spotify/basic-pitch)

- Area: music. Fit 5 of 5, effort 1 of 5.
- What: Spotify's audio-to-MIDI model: polyphonic notes with pitch bends from any instrument; ships TensorFlow, CoreML, TFLite and ONNX copies of one small model.
- Licence: Apache 2.0 (GitHub API)
- Fit: Notes from samples, stems or a hum into lmms-song.py plans and a future DAW.
- Effort: basic-pitch 0.4.0 installed without its TensorFlow pin (no build for Python 3.12 on macOS) and run on onnxruntime; needs setuptools<81 for resampy. Needs: The music venv.
- Next: Done: audio-notes tool, the quick choice since Dettato became its default (2026-12-29). Checked: the bass stem of APARTMENT_01 against MUS_APT_01, 48 of 49 notes the chord root or fifth.
- Checked: 2026-11-16: licence from the GitHub API; used

### [BiRefNet](https://huggingface.co/ZhengPeng7/BiRefNet)

- Area: background removal. Fit 4 of 5, effort 1 of 5.
- What: Whole-image foreground segmentation at 1024 px with no clicks or prompts; known for fine detail (hair, cables, railings). Ships its model code with the weights (trust_remote_code).
- Licence: MIT (code and weights)
- Fit: On NOODLE_BAR_01's ChatGPT source (checker background) it cut a clean outline where normalise.mjs left a grey fringe down the left side, with no clicks. 3 s to load, 5 s per image, about 570 MB.
- Effort: Wrapped as the birefnet-cutout tool; timm, einops and kornia added to the audio runtime. Needs: Weights in the local Hugging Face cache (about 900 MB); runs offline.
- Next: Use it as the first cut for new art on any background, then the art check; compare with SAM cut-out on scenes with several objects.
- Checked: 2026-11-12: licence from the model card; birefnet.py read (no network, files or subprocesses; one eval picks a backbone class by name); first run in a sandbox with network and private folders denied
- Trials: `birefnet-vs-normalise.png`

### [colibri](https://github.com/JustVugg/colibri)

- Area: local inference. Fit 3 of 5, effort 2 of 5.
- What: A C engine for large mixture-of-experts models: the always-used parts stay in RAM, routed experts are read from the SSD when the router asks for them, through a cache that learns which experts the work uses. Reads GGUF files in place and serves an OpenAI-compatible API (coli serve).
- Licence: Apache 2.0 (LICENSE in the repository, read 2026-11-13); each model keeps its own licence
- Fit: Could put a 35B mixture-of-experts model (Qwen3.6-35B-A3B, 3B active) on a 16 GB laptop, a rung above our 4-9B models. Its Metal backend covers only some engines (GLM, Inkling, Kimi), not Qwen3.6, so here it runs on the CPU; published figures are 6.0 tok/s on a Ryzen CPU, none for a Mac. The giant models (GLM-5.2: 0.05-0.1 tok/s on a 25 GB laptop) are out of reach.
- Effort: make in c/ (no Python at run time), a 22 GB GGUF from unsloth, coli import; a ForgeHorde backend would talk to coli serve like any OpenAI-style server. Needs: About 22 GB of disk for Qwen3.6-35B-A3B UD-Q4_K_M and an 8 GB RAM budget; Ollama models unloaded while it runs (heavy lane).
- Next: Adopted 2026-11-13 as the colibri backend: about 2 tok/s on the CPU in 2.8 GB of memory (three timed runs, trial record). One run of both eval sets (closed book, word and hybrid search) queued after the small models. Later: a Metal build once colibri's GPU path covers Qwen3.6; other big MoE models it supports.
- Checked: 2026-11-13: repository cloned at 0a5504a (2026-10-31); Makefile and launcher read before building (no downloads in the build); model from unsloth/Qwen3.6-35B-A3B-GGUF (Apache 2.0, the base model's licence too); the setup script, which downloads a prebuilt engine, is not used
- Trials: `colibri-qwen36.md`

### [Demucs](https://github.com/adefossez/demucs)

- Area: music. Fit 5 of 5, effort 1 of 5.
- What: Music source separation: drums, bass, vocals and the rest (HTDemucs), or six stems with guitar and piano.
- Licence: MIT (GitHub API); the weights repositories on Hugging Face (adefossez/HTDemucs, HTDemucs-6s) state none of their own
- Fit: Stems are the editable form of a mix: our renders, library samples and generated songs split for LMMS or a DAW, and single instruments for Basic Pitch.
- Effort: pip install demucs 4.1.0 in the music venv; weights fetched once. Needs: ~/.local/share/forge/music-venv (torch 2.15, MPS).
- Next: Done: stem-split tool, used for six parts and quick runs since Stem Fission became its default (2026-12-29). Time a full song through the queue (a direct test beside a 15 GB image job took 469 s for 30 s of audio).
- Checked: 2026-11-16: licence from the GitHub API; used

### [Depth Anything V2](https://github.com/DepthAnything/Depth-Anything-V2)

- Area: images. Fit 4 of 5, effort 1 of 5.
- What: Monocular depth estimation: relative depth for every pixel of one picture.
- Licence: Small: Apache 2.0; Base and Large: CC BY-NC 4.0 (Hugging Face licence tags)
- Fit: Parallax layers for title screens and backgrounds, and elevation tests from flat art.
- Effort: transformers pipeline in the audio venv; Small is about 100 MB. Needs: Nothing new.
- Next: Done: depth-map tool. Try layers from a street map render for an elevation test.
- Checked: 2026-11-16: licences from the Hugging Face tags; used (3.4 s for 1344 x 768 on MPS)

### [mflux](https://github.com/mflux-community/mflux)

- Area: image generation. Fit 4 of 5, effort 1 of 5.
- What: Image models ported to Apple's MLX: FLUX.2 Klein (with reference images through flux2-edit), Z-Image-Turbo and others, with 4-bit community copies of the weights. Command-line tools per model.
- Licence: MIT (licence text in the mflux 0.24.0 package on PyPI, read 2026-11-15); each model keeps its own licence
- Fit: FLUX.2 Klein 4B (Apache 2.0) draws in about a minute in 9 GB on this laptop, half SDXL's time in half its memory, and keeps a character from a reference image: the best of the image trial for game art.
- Effort: pip install into its own venv; weights from the mflux-community 4-bit repos; one command per picture. Needs: Python 3.10+ venv (~/.local/share/forge/mflux-venv), about 4-6 GB per model in the Hugging Face cache, 9-12 GB of memory while it runs.
- Next: Adopted 2026-11-15 in the image-models tool (sandboxed by tools/image-models/engine.sb). Later: LoRAs for pixel art on Klein 4B.
- Checked: 2026-11-15: mflux 0.24.0 from PyPI, licence text read from the package metadata; model licences read from each Hugging Face model card
- Trials: `image-models.md`

### [MOSS-TTS-Nano](https://huggingface.co/OpenMOSS-Team/MOSS-TTS-Nano-100M)

- Area: audio. Fit 4 of 5, effort 2 of 5.
- What: A 0.1B text-to-speech model that clones a voice from a few seconds of speech, in 20 languages.
- Licence: Apache 2.0 (model card)
- Fit: Each take is a new voice close to the reference, not a copy: one recording seeds a family of characters. About 15 s a take; Whisper heard every word.
- Effort: Own venv (moss-nano, torch 2.7), WeTextProcessing left out; loads remote code from OpenMOSS's repo once, then offline. Needs: Weights and the audio tokenizer in the Hugging Face cache.
- Next: Done: voice-clone tool and New voice from this in the Gallery. Next: new District 42 voices from our Kokoro voices.
- Checked: 2026-11-20: licence read on the Hugging Face model card

### [Pixel Art Studio (velteyn)](https://github.com/velteyn/pixel-art-studio)

- Area: sprite animation. Fit 3 of 5, effort 3 of 5.
- What: PyQt desktop app driving AUTOMATIC1111 or ComfyUI: text -> pixel-art anchor -> pixel snap -> north/east/west variants -> per-action pose frames (OpenPose + Depth ControlNet, frames 2+ add a Reference unit from frame 1) -> frames recovered by chroma mask -> aligned on a foot baseline in 256 px cells -> palette quantised -> packed into a sheet with manifest.json and a GIF. Nine action presets (idle 10, walk 8, run 8, attack 8, hurt 6, jump 6, death 10, shoot 6, slash 8) and a bundled OpenPose/depth pose library.
- Licence: GPL-3.0 (GitHub API)
- Fit: The flow is the one we want for characters (anchor, directions, actions, sheet), and its last three steps are plain image code we could write ourselves. The generation half needs ComfyUI or A1111, SD1.5 ControlNet and an NVIDIA GPU; its checkpoints are Civitai models with mixed licences; the 'pixelate last' experiment has a protocol but no recorded results.
- Effort: Ideas only (GPL-3.0: no code copied). Our own frame tool is small; pose-guided frames on this Mac need a FLUX.2 Klein reference test first. Needs: Nothing to install for the ideas.
- Next: Its flow lives in our Sprite sheet tool (2026-11-16): frame recovery, foot alignment, one palette, sheet, manifest and GIF. Still to try: its idea of identity from frame 1 for model-made frames (Klein reference).
- Checked: 2026-11-16: licence from the GitHub API, README, CONTEXT.md and the animation, pose-splitter, mixel-fix and frame-alignment specs read

### [pixelfx](https://github.com/patch-gg/pixelfx)

- Area: sprites. Fit 4 of 5, effort 1 of 5.
- What: 244 procedural pixel-art effects (fire, sparks, rain, magic, critters) in plain JavaScript.
- Licence: MIT (GitHub licence file)
- Fit: Effects drop straight into sprite animations at our pixel scale, in the sprite's palette.
- Effort: Pinned commit installed by plugins/pixelfx/install.py; runs in a sandboxed frame. Needs: python3 plugins/pixelfx/install.py
- Next: Done: Sprite editor Effects (2026-11-20).
- Checked: 2026-11-20: licence read on GitHub (MIT)

### [Qwen3.5-4B GLB-3D-Coder](https://huggingface.co/ccore/Qwen3.5-4B-GLB-3D-Coder)

- Area: 3d. Fit 3 of 5, effort 1 of 5.
- What: A small model that writes a three.js page building the model you describe, with a GLB export.
- Licence: Apache 2.0 (model card)
- Fit: Every part asked for is there and the page is interactive, but it is slow (about 15 min, 17k tokens at 20 tok/s) and blocky.
- Effort: Q8 GGUF in Ollama (5.2 GB); pages served sandboxed from /pages with three.js local. Needs: hf.co/ccore/Qwen3.5-4B-GLB-3D-Coder:Q8_0 pulled in Ollama.
- Next: Done: glb-coder tool. Next: ask for better lighting in its pages (RoomEnvironment, ACES tone mapping, soft shadows).
- Checked: 2026-11-20: licence read on the Hugging Face model card

### [stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp)

- Area: image generation. Fit 3 of 5, effort 2 of 5.
- What: Image (and video) models in plain C/C++ on ggml, with a Metal backend: SD, SDXL, FLUX.1/2/3, Z-Image, Qwen-Image 2.1 and its edit mode, reading GGUF quantised weights. One command-line program, sd-cli.
- Licence: MIT (GitHub licence field and LICENSE, read 2026-11-15); each model keeps its own licence
- Fit: The only local route found for Qwen-Image 2.1, and a second engine for models mflux lacks. Slow here: Qwen-Image 2.1 at 768 px took 12.7 minutes (about 36 s a step), in 5.4 GB.
- Effort: cmake build (cmake and ninja from pip into a build-only venv); the Command Line Tools need the SDK's libc++ headers passed by hand; only the sd-cli target, since the web UI target installs packages. Needs: About 10 GB for Qwen-Image 2.1 (Q4_K_M model, VAE, Qwen3-VL-8B text encoder, plus 1.2 GB vision projector for reference images).
- Next: Adopted 2026-11-15 for Qwen-Image 2.1 in the image-models tool. Worth trying: Qwen-Image 2.1 Turbo (8 steps, no guidance pass: about 5 times faster), FLUX.2 Klein through it to compare with mflux.
- Checked: 2026-11-15: cloned at 532d2c1 (2026-11-15); built under a sandbox profile with no network; docs/models/qwen_image_2.1.md read for the model files and options
- Trials: `image-models.md`

### [TAEHV tiny video decoders](https://github.com/madebyollin/taehv)

- Area: video. Fit 5 of 5, effort 1 of 5.
- What: Tiny autoencoders for Wan 2.1, Wan 2.2 5B, Qwen-Image and others: decode a video's latents in seconds.
- Licence: MIT (LICENSE read)
- Fit: The full Wan decoder needs 13-16 GB of GPU memory and fell back to half-hour tiles on this Mac; TAEHV decoded a 49-frame clip in 9.5 s.
- Effort: stable-diffusion.cpp takes it with --taesd. Needs: taew2_1 and taew2_2 in ~/.local/share/forge/tae.
- Next: Done: default decoder in the video models tool. LingBot crashes with taew2_1 (shape assert), so it keeps the full decoder.
- Checked: 2026-11-16: LICENSE read on GitHub (MIT); used since 2026-11-15

### [TripoSR](https://huggingface.co/stabilityai/TripoSR)

- Area: 3d. Fit 3 of 5, effort 2 of 5.
- What: A 3D model from one picture in about 20 s on the CPU, as a mesh or as views drawn from its own 3D representation.
- Licence: MIT (model card)
- Fit: Its meshes are too rough to use as they are (tested on 13 props, cars and characters, 2026-11-20), but its turned views give another model the exact angle: the Turn an object tool.
- Effort: Own venv (.cache/envs/triposr, Python 3.12, CPU torch); PyMCubes instead of torchmcubes; meshes are Z-up and need turning upright for glTF viewers. Needs: About 1.7 GB of weights in the Hugging Face cache.
- Next: Done: turn-object tool. Its mesh output is not worth a tool; --bake-texture came out dark and took 3-5 min.
- Checked: 2026-11-20: licence read on the Hugging Face model card

### [unfake.js](https://github.com/jenissimo/unfake.js)

- Area: pixel cleanup. Fit 3 of 5, effort 1 of 5.
- What: Turns AI-made 'pixel art' into real pixel art: detects the true pixel size (including fractional grids), downscales to 1x without new colours, snaps to the grid and quantises the palette (libimagequant in WASM). Also a raster-to-vector mode. Browser tool plus library; a Python port (unfake.py) exists.
- Licence: MIT (links imagequant, GPL-3.0-or-later)
- Fit: Grid recovery does not fit ChatGPT building art (no grid). Its dominant-colour downscale kept neon sharper than our area-average and now lives in normalise.mjs as sample: "dominant".
- Effort: A JS library and a browser tool; wrapping it as a ForgeHorde tool is a Node script. Needs: Node (or the Python port); no model, no key.
- Next: Its method lives on as rpgjs normalise.mjs sample: "dominant"; the tool itself is not needed.
- Checked: 2026-11-12: licence read from the repository's LICENSE (GitHub API), README read; 2026-11-12: imagequant 4.4.1 licence read from crates.io; ChatGPT building sheets measured for a pixel grid (none found)
- Trials: `unfake-vs-normalise.png`, `normalise-dominant-option.png`

### [WaveFunctionCollapse](https://github.com/mxgmn/WaveFunctionCollapse)

- Area: buildings and maps. Fit 4 of 5, effort 2 of 5.
- What: The original WFC: generates bitmaps and tilemaps that locally resemble one small example (overlapping model) or follow tile adjacency rules (simple tiled model). C#; many ports in other languages.
- Licence: MIT (the sample images and tiles are not part of the software)
- Fit: Rule-based street and canal layouts from our char-grid plans (Part 5 of the series: procedural progression); our 47-tile autotile sets are already adjacency rules.
- Effort: Small algorithm; a Python port or our own version over the char-grid layouts is a day's work. Needs: Nothing: our own Python version (numpy).
- Next: Done 2026-11-16: the wfc-layout tool (our own overlapping model in Python) learns from a District 42 layout and checks walkability; next, feed a chosen layout to fill-ground.mjs as a test map.
- Checked: 2026-11-12: licence read from the repository's LICENSE (GitHub API), README read; 2026-11-16: our own version written and run

## In use as a tool

### [MOSS-Audio 4B Thinking](https://huggingface.co/OpenMOSS-Team/MOSS-Audio-4B-Thinking)

- Area: audio. Fit 3 of 5, effort 2 of 5.
- What: An audio understanding model: describes and answers questions about sounds and music.
- Licence: Weights Apache 2.0 (model card). The inference code names a LICENSE file missing from its repository (2026-11-20): local use only, kept in .cache.
- Fit: Says what a sound contains and what differs from its words, where CLAP only scores. Its yes/no is useless (it said no to all 12 library sounds tested) and it mishears some (arcade bleeps as bells, broth as crickets then fire), so it gives notes beside CLAP's score, not a verdict.
- Effort: Own environment .cache/envs/moss-audio (torch 2.9.1, transformers 4.57.1) with the code from github.com/OpenMOSS/MOSS-Audio; transformers' one-block GPU reservation (9.7 GB) is switched off for the Mac. Needs: 19 GB in the Hugging Face cache (float32), loaded in bfloat16. About 1 min per sound for two questions after an 11 s load.
- Next: Try on music (the Audio editor's renders) and the 8B model if 16 GB allows.
- Checked: 2026-11-20: run and compared; Sound check tool and the sound tool's Check with option
- Trials: `2026-11-20: 12 library sounds against their prompts, beside CLAP. Right where CLAP passed: single siren for several, hum with no crackle, a steady tone for a repeating beep, one chime for a two-tone ding-dong (Mark heard the same). Agreed with CLAP on rain heard outdoors, not on a window. Wrong: arcade bleeps as a bell, broth as crickets and then fire, doors-open chime as a passing train.`

### [MOSS-SoundEffect v2.0](https://huggingface.co/OpenMOSS-Team/MOSS-SoundEffect-v2.0)

- Area: audio. Fit 4 of 5, effort 2 of 5.
- What: Sound effects from a text description.
- Licence: Apache 2.0 (model card)
- Fit: Cleaner and more realistic than Stable Audio Open on steady sounds (hums, crowds, bells), steadier and more repetitive; Stable Audio stays better at varied and one-off events. Both kept, as a model choice.
- Effort: Own environment .cache/envs/moss-sfx (Python 3.12, torch 2.9); three runtime patches for the Mac's GPU (float64 time embedding on the CPU, complex64 rotary table, DiT read into bfloat16 so loading fits 16 GB). Needs: 21 GB in the Hugging Face cache (weights stored in float32). About 4.5 min per sound at 50 steps: it always denoises a 30 s latent, whatever the length asked for. Up to 30 s.
- Next: Try max_inference_seconds = the length asked for (may be about 3x faster for short effects; check quality).
- Checked: 2026-11-20: run and compared; in the Ambience and sound effects tool
- Trials: `2026-11-20: 8 library prompts against the library's Stable Audio takes, blind and loudness-matched (scratchpad page): Mark picked MOSS 3 (neon hum, indoor crowd, temple bell), Stable Audio 2 (door chime, siren), about the same 3. Notes: MOSS clearer and more realistic but repeats; Stable Audio more varied, single-use events, follows the request. CLAP: MOSS's own prompt ranked first 6 of 8 (Stable Audio 4 of 8); MOSS missed the kitchen sizzle (heard as soldering). MOSS's sparks came out very quiet (-54 dB RMS).`

## Trialled

### [Atelier](https://github.com/marmikshah/atelier)

- Area: sprites and animation. Fit 4 of 5, effort 2 of 5.
- What: Offline, headless pixel-art editor for command-line tools and agents (Rust): layered sprites and animations, pixel inspection, export to PNG, sprite sheets, GIF, APNG and pixel fonts. Same tools over a CLI and MCP; its installer registers itself with coding agents.
- Licence: MIT
- Fit: Lets an agent touch up sprites pixel by pixel (fix a hand, recolour a sign) instead of regenerating them.
- Effort: One install script; note it edits PATH and registers itself with coding agents globally, so install deliberately (ATELIER_NO_MODIFY_PATH=1). Needs: Nothing beyond the binary (v0.2.0, aarch64 release, SHA-256 checked against SHA256SUMS) in ~/.local/share/forge/atelier. Never run `install` or `connect` (a background daemon, and a global registration with coding agents); its HTTP server defaults to port 8765, ForgeHorde's own.
- Next: Only if we want agents drawing small sprites from nothing (icons, UI marks, pixel fonts): wrap `atelier call` as a ForgeHorde tool or a scoped MCP. It cannot open an existing PNG for editing (a picture can only be a reference to compare against), so it does not replace our scripts for touching up generated art.
- Checked: 2026-11-16: run in the engine sandbox (no network, writes only in a temp folder) with `atelier call ... --home <temp>`: 27 tools; drew a 16 x 24 lamp, doc_components found the one stray pixel planted, exported an RGBA sheet at 8x. Export needs op sheet/anim/font (format is only gif/apng).

### [OpenFilm](https://github.com/openfilm/openfilm)

- Area: video. Fit 3 of 5, effort 2 of 5.
- What: Video made as web pages by a coding agent: a film is a folder with film.html cutting animated pages, footage, images and sound on tracks, rendered with headless Chromium and ffmpeg; generated media comes from services you connect.
- Licence: MIT (format, CLI, Studio, desktop app); name and logo trademarked
- Fit: Trailers and devlog clips for Neon Knights from our own art, with our local video, voice and music tools as the media source.
- Effort: Node 22 and ffmpeg; an agent skill. Needs: Node 22.2+, ffmpeg and ffprobe (Homebrew ffmpeg 9.0.2, installed 2026-11-16), Playwright's headless Chromium shell. Installed as npm openfilm 0.3.2 (one dependency, playwright-core; no install scripts) in ~/.local/share/forge/openfilm.
- Next: Use it as the video project format (roadmap 7): trailers cut from parallax scenes, clips and voice lines. Every run with OPENFILM_NO_BROWSER=1: render starts Studio, which opens the browser after 15 s if no page connects.
- Checked: 2026-11-16: installed and used. The parallax tool's web page given a window.film.frame(t) mode and rendered as an OpenFilm film: 180 frames at 1344 x 768 in 3.8 s (3 browsers, VideoToolbox H.264), against 11.5 s for our own numpy render of the same loop; frames match ours at 34-37 dB PSNR once both used the same crop. The comparison found a 5 % vertical stretch in our renderer, now fixed.

## Ideas not yet tried

### [Kokon](https://github.com/gabrielelozupone/kokon)

- Area: images. Fit 2 of 5, effort 2 of 5.
- What: Desktop app (Tauri) for editing photos by sentence: inpainting, outpainting, layers, upscaling, LUTs, with an MCP server for agents. Its own stable-diffusion.cpp fork with a Metal engine; Mac support in beta (16 GB minimum).
- Licence: AGPL-3.0-only (app); default model Qwen-Image 2.1 under the Qwen research licence (non-commercial)
- Fit: Same engine and model we already run in the image tool; its editing features (masks, outpainting) are ideas for ours.
- Effort: An app install; nothing to integrate. Needs: macOS 15, about 12 GB of models.
- Next: Borrow: brushed inpainting and outpainting in the image tool (sd-cli already supports masks).
- Checked: 2026-11-16: README read on GitHub

### [mono-pix (Snap)](https://github.com/handsupmin/mono-pix)

- Area: pixel cleanup. Fit 3 of 5, effort 2 of 5.
- What: Browser tool that detects the pixel grid in AI art and rebuilds each cell in one clean colour, keeping transparency. Its README says ChatGPT 'pixel art' is often a poor input and recommends models that keep a true low-resolution grid.
- Licence: None stated (no LICENSE file): all rights reserved; look, don't copy
- Fit: Same job as unfake.js; useful as a second opinion on hard images.
- Effort: Node 18 app; no licence means we may only try it locally, never ship or adapt its code. Needs: Node 18+; no model.
- Next: Only compare outputs with unfake.js on the same images; do not build on it unless a licence is added.
- Checked: 2026-11-12: licence read from the repository's LICENSE (GitHub API), README read

### [Parametric top-down pixel architecture](https://github.com/Zengkailin/parametric-topdown-pixel-architecture)

- Area: buildings and maps. Fit 3 of 5, effort 2 of 5.
- What: Renders parametric 3D buildings into 2D top-down pixel art in a zero-dependency web page, plus a Node CLI for agents (render, batch, schema). Ten built-in material atlases; exports a recipe.json to rebuild a building exactly.
- Licence: MIT, with a note: it ports the Godot plugin hd2d_scene_tools (whose licence also applies) and its atlas art may be third-party; check before shipping any art
- Fit: Parametric buildings could fill District 42's gaps, but its top-down angle and styles (forest, jiangnan) are not our front-on neon look.
- Effort: Node 18, no install; the CLI is made for agents. Needs: Node 18+.
- Next: Render one building at a size near our 4x shops and see whether a neon atlas could be added; treat bundled atlases as unlicensed.
- Checked: 2026-11-12: licence read from the repository's LICENSE (GitHub API), README read

### [Pixel Art Atlas 1.4M (dataset)](https://huggingface.co/datasets/Angais/pixel-art-atlas-1.4m)

- Area: datasets. Fit 2 of 5, effort 2 of 5.
- What: 1,409,404 synthetic sprites, each a native 16 x 16 RGBA image with an English caption and subject (6,194 subjects), made with Krea 2 Turbo and a pixel-art LoRA. Parquet, about 435 MB; captions are not systematically checked against images.
- Licence: CC0 1.0 (dataset card)
- Fit: Good for training or testing a small sprite model or a captioner; 16 x 16 is far below our 79 px characters.
- Effort: Streams with the datasets library; 435 MB download. Needs: datasets (Python); disk.
- Next: Use as a first fine-tuning exercise (tiny model, CC0 data) before training on Moddable's own data.
- Checked: 2026-11-12: licence and counts read from the Hugging Face dataset card and datasets-server size API

### [SkyReels V2](https://github.com/SkyworkAI/SkyReels-V2)

- Area: video. Fit 3 of 5, effort 3 of 5.
- What: Video models built on Wan (1.3B, 5B, 14B); Diffusion Forcing models extend a clip without a length limit.
- Licence: Skywork Community Licence (LICENSE.txt: commercial use allowed without a further application; full terms in a linked PDF, not yet read)
- Fit: Longer clips than Wan's few seconds; the 1.3B fits our memory (about 14.7 GB on a GPU at 540p by its card).
- Effort: Wan architecture, but stable-diffusion.cpp support for its Diffusion Forcing is unknown. Needs: Read the PDF licence terms; check sd.cpp support.
- Next: Check whether sd-cli loads the DF 1.3B weights; else park.
- Checked: 2026-11-16: LICENSE.txt read on GitHub; repository licence 'other' (GitHub API)

### [YuE2](https://huggingface.co/m-a-p/YuE2-3B)

- Area: music. Fit 3 of 5, effort 3 of 5.
- What: Lyrics-to-song model (3.6B) with an editable score; GGUF builds exist (audio-cpp).
- Licence: Code Apache 2.0 (multimodal-art-projection/YuE); weights CC BY-NC 4.0 (m-a-p/YuE2-3B and its VAE): non-commercial for companies; individuals may publish and sell their songs (MODEL_LICENSE, 2026-09-16)
- Fit: A second opinion beside ACE-Step for songs with vocals; non-commercial weights, so comparison only.
- Effort: Several models (MERT2, SheetSage2, VAE) in the pipeline; Mac support unconfirmed. Needs: A runtime for the GGUF build or PyTorch on MPS.
- Result: 2026-12-04, yue2-infer 0.1.6 in PyTorch on MPS with --low-vram: the same lyrics as the ACE-Step test sung word for word (Whisper check), 137 s of song in about 13 minutes at 8.5 GB peak (ACE-Step: 60 s in under 3 minutes at 25 GB). Mark rated it exceptional, so it became the Song tool (tools/yue2-song), non-commercial like Anima.
- Checked: 2026-11-16: weights licence read from the Hugging Face tags (cc-by-nc-4.0); code licence from the GitHub API (Apache 2.0). 2026-12-04: MODEL_LICENSE in the repository read (CC BY-NC 4.0). 2026-12-29: read again; since 2026-09-16 it also lets individual creators publish and sell the songs they make, while companies need a commercial licence

### [Z-Image-Turbo Fun ControlNet Union 2.1](https://huggingface.co/alibaba-pai/Z-Image-Turbo-Fun-Controlnet-Union-2.1)

- Area: image. Fit 3 of 5, effort 2 of 5.
- What: ControlNet for Z-Image-Turbo (depth, edges, pose and more); mflux already runs it.
- Licence: Apache 2.0 (model card)
- Fit: A depth map of a TripoSR model would pin an angle exactly, if the Turn an object tool ever drifts; also poses for characters.
- Effort: mflux-generate-z-image-controlnet exists, but it wants the full Z-Image-Turbo weights. Needs: About 33 GB for Z-Image-Turbo plus a 2-6.7 GB ControlNet file.
- Next: Only if Turn an object needs more than words and a turned view; ask before downloading.
- Checked: 2026-11-20: licence read on the Hugging Face model card

## Superseded by our own work

### [OpenCut](https://github.com/OpenCut-app/OpenCut)

- Area: video. Fit 4 of 5, effort 4 of 5.
- What: Open-source CapCut-style web video editor: timeline, multiple tracks, text, export in the browser.
- Licence: MIT (GitHub API)
- Fit: A video editor in ForgeHorde to cut the clips from the video tool with voices and music; MIT, so it can be forked and restyled.
- Effort: A full Next.js app with its own stack; embedding means a separate build or borrowing its timeline and export code. Needs: Node; ffmpeg.wasm or our own ffmpeg for export.
- Next: Superseded by our own Video editor.
- Checked: 2026-11-16: licence from the GitHub API

### [openDAW](https://github.com/andremichelle/openDAW)

- Area: music. Fit 4 of 5, effort 4 of 5.
- What: Web-based digital audio workstation (TypeScript): tracks, devices, sequencing, in the browser.
- Licence: AGPL-3.0 (GitHub API): a modified copy offered to others over a network must share its source
- Fit: A DAW in ForgeHorde for arranging stems (Demucs), notes (Basic Pitch) and generated sketches (ACE-Step) beside our LMMS route.
- Effort: Big app; AGPL means a restyled fork stays open if ForgeHorde ever serves it to others (roadmap 6). Needs: A decision on AGPL before forking; else learn from it for our own simpler arranger.
- Next: Superseded by our own Audio editor (WAM plug-ins, LMMS both ways).
- Checked: 2026-11-16: licence from the GitHub API

### [Piskel](https://github.com/piskelapp/piskel)

- Area: sprites and animation. Fit 5 of 5, effort 3 of 5.
- What: Web-based sprite and pixel-art editor: frames, layers, onion skin, preview, export to PNG sheets and GIF. Plain JavaScript, runs fully in the browser.
- Licence: Apache-2.0 (GitHub API)
- Fit: The pixel editor for ForgeHorde: permissive licence, browser-only, so it can be forked and restyled with our tokens and fed images from jobs and the Gallery.
- Effort: Large old codebase; theming means replacing its CSS and some chrome; load and save need hooks to our job files. Needs: A fork vendored into ForgeHorde (static files).
- Next: Superseded by our own Sprite editor (Pixelorama was tried and removed in 0.4.0).
- Checked: 2026-11-16: licence from the GitHub API

## Parked

### [GLM-5.2](https://huggingface.co/zai-org/GLM-5.2)

- Area: text. Fit 2 of 5, effort 5 of 5.
- What: Z.ai's open-weight coding model: mixture of experts, about 744-753B total, 40B active, 1M token context.
- Licence: MIT (reported by several sources; model card not yet read)
- Fit: Strong coder, but far beyond 16 GB.
- Effort: Needs a multi-GPU server. Needs: Roadmap 2 and 6: a remote GPU box behind the same API.
- Next: Revisit with a GPU server.
- Checked: 2026-11-16: news coverage only; read the model card before relying on the licence

### [MiniMax Music 3](https://github.com/minimax-ai/minimax-music3)

- Area: music. Fit 2 of 5, effort 5 of 5.
- What: Songs up to five minutes with vocals from lyrics and a description, 32 kHz stereo.
- Licence: MiniMax-Music3 Community Licence: free use; commercial products show 'MiniMax-Music3'; over 20M USD yearly revenue needs written authorisation
- Fit: Good output by its demos, but its docs say inference needs two CUDA GPUs.
- Effort: No Apple Silicon path. Needs: Two NVIDIA GPUs (roadmap 6, remote box).
- Next: Revisit with a GPU server.
- Checked: 2026-11-16: README and LICENSE read (GitHub, Hugging Face)

### [PH3 Image (Pruna AI)](https://huggingface.co/PrunaAI/P-H3-Image)

- Area: images. Fit 1 of 5, effort 5 of 5.
- What: Image generation and editing adapted from the MiniMax H3 video model: 8 steps, no guidance. 33B transformer; about 100 GB in bf16, int8/4-bit ComfyUI builds in about 21 GB.
- Licence: MiniMax H3 Community Licence: excludes the European Union, the United Kingdom, Korea and the United States unless separately licensed; products must show 'Powered by MiniMax H3'
- Fit: Territory exclusions and size: does not fit this machine or these licence rules.
- Effort: 21 GB minimum is above our 16 GB. Needs: A separate licence and a bigger GPU.
- Next: None.
- Checked: 2026-11-16: model card read on Hugging Face (licence and memory figures)

### [Pixelbolt](https://github.com/skulitom/Pixelbolt)

- Area: sprites and animation. Fit 2 of 5, effort 1 of 5.
- What: Agent-first pixel art: editable JSON recipes render to PNG, APNG and sprite atlases through a CLI, an MCP server and a local studio. Effects (fire, smoke, steam, water, slime) come from a real fluid simulation baked to palette pixels. Zero dependencies, no key, no network.
- Licence: MIT
- Fit: Trial 2026-11-12: its fluid effects are hard-edged three-tone pixel art and clash with our painted buildings; building-fx.py's steam fits them better. Good for a native pixel-art set.
- Effort: npx, Node 20+, nothing else; has its own MCP server, which ForgeHorde could list as a tool. Needs: Node 20+.
- Next: Revisit only for art drawn natively at low resolution.
- Checked: 2026-11-12: licence read from the repository's LICENSE (GitHub API), README read; licence rechecked 2026-11-12 (MIT, pushed that day)
- Trials: `pixelbolt-vs-building-fx.png`

### [pixelmon](https://github.com/grymmjack/pixelmon)

- Area: image generation. Fit 4 of 5, effort 3 of 5.
- What: One-command pixel-art sprite generator: ComfyUI + SDXL + Pixel Art XL, auto-detecting CUDA, ROCm, Mac MPS or CPU. True downscale to the asked size, 56 palettes (or an old sprite's own colours), despeckle, 1 px outlines, grid snapping.
- Licence: MIT
- Fit: We already hold SDXL base and pixel-art-xl locally; this adds the palette and cleanup steps around them.
- Effort: Brings in ComfyUI; heavy on 16 GB (SDXL), so one job at a time through ForgeHorde's queue. Needs: ComfyUI, SDXL weights (cached), MPS.
- Next: Parked with ComfyUI (Mark, 2026-11-16: be cautious of relying on it). Revisit only if its LoRA or checkpoint can run outside ComfyUI (diffusers or stable-diffusion.cpp), or if a must-have tool exists only as a ComfyUI workflow.
- Checked: 2026-11-12: licence read from the repository's LICENSE (GitHub API), README read

### [Pixels-T](https://github.com/Pixels-T/pixels-t)

- Area: sprites and animation. Fit 2 of 5, effort 5 of 5.
- What: Desktop pixel-art editor (Python, Tkinter): layers, frames, onion skin, symmetry, region-diff undo, PNG/GIF/sheet export.
- Licence: MIT (project page)
- Fit: Desktop only, so not embeddable; its feature list and region-diff undo are a good checklist for our own editor.
- Effort: Would need a rewrite for the web. Needs: Nothing.
- Next: Use as a feature checklist only.
- Checked: 2026-11-16: project page read (pixels-t.github.io)

### [Qwen-Image-Layered](https://huggingface.co/Qwen/Qwen-Image-Layered)

- Area: image. Fit 3 of 5, effort 3 of 5.
- What: Splits a picture into editable RGBA layers.
- Licence: Apache 2.0 (model card)
- Fit: Same job as our picture-to-layers in the Design editor; would be worth a comparison.
- Effort: Every free Hugging Face Space failed (the official one needs more GPU time than the free limit). Needs: About 29 GB locally.
- Next: Revisit with a GPU server.
- Checked: 2026-11-20: licence read on the Hugging Face model card

### [SpriteBrew](https://github.com/GAlbanese09/spritebrew)

- Area: sprite animation. Fit 2 of 5, effort 1 of 5.
- What: Hosted web app (Next.js, PixiJS, Cloudflare): text to sprite in 21 styles and 'Animate my character' (walk, idle, attack, jump, crouch) through the paid Retro Diffusion API; free tools: upload and slice (grid or contour detection), auto-prep (crop, background removal, pixel-perfect resize to 64 x 64), PixiJS preview where arrow keys walk the character in four directions, a small pixel editor (pencil, eraser, picker, palette, 50 undos, onion skin), export to TexturePacker JSON, Aseprite JSON, GameMaker strips, RPG Maker MV/MZ 3 x 4, Godot SpriteFrames .tres and a frames ZIP.
- Licence: AGPL-3.0 (GitHub API)
- Fit: Nothing local to learn about generation (its AI is a paid cloud API). Useful as a feature list for our Sprite sheet tool: the engine export formats and a walk-around preview.
- Effort: Ideas only (AGPL-3.0: no code copied). Needs: Nothing.
- Next: Add engine exports to the Sprite sheet manifest (RPG Maker 3 x 4 matches RPGJS-style 4-direction sheets; Aseprite JSON, Godot SpriteFrames) and a preview page where arrow keys walk the character.
- Checked: 2026-11-16: licence from the GitHub API, README and source layout read

### [Unlimited-SVG](https://huggingface.co/baidu/Unlimited-SVG)

- Area: image (vector). Fit 4 of 5, effort 2 of 5.
- What: Baidu's picture-to-SVG model (DeepSeek-OCR based, 3B parameters, 0.5B active): one image in, one SVG out, redrawn rather than traced, with shapes in groups the model names by part.
- Licence: MIT (model card); MLX conversion Xylolabs/Unlimited-SVG-MLX-8bit, MIT (model card)
- Fit: The PyTorch release is unusable on this Mac (bf16 emulated, 1-3 tokens a second). The MLX 8-bit build with mlx-vlm 0.8.1 runs at about 95 tokens a second: 2-3 minutes a picture, 7-11 GB. Greedy decoding loops ("0 0 0 ..." to the token cap); temperature 0.6 gave a complete SVG on the hero, DJ Neon, NOODLE_BAR_01 and the Shaman photo. 160-344 shapes, 8-17 gradients, parts drawn whole under what covers them (a torso complete under the top, the back hair one shape), so a part can be recoloured, moved or hidden alone. Weak: lettering comes back as invented glyphs; details simplified (a sloped roof drawn flat, a raised hand as a stub).
- Effort: Its own venv (.cache/envs/unlimited-svg-mlx) and the 3.7 GB model in .cache/models. Needs: Nothing more.
- Next: The Redraw as vector tool (2026-12-04) keeps every preparation step as its own setting until we know what suits each kind of picture; try the 4-bit build; a Talking rig from the SVG parts.
- Checked: 2026-12-04: licences read on both model cards; trials in forgehorde #48

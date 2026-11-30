# Stable Audio 3 Medium against ACE-Step 1.5 (2026-11-25)

Which music model should the Music tool use? The same five Neon Knights soundtrack prompts (`art/prompts/music.json` in Neon Knights: title theme, lounge bar, dance club, ramen bar, shrine), 30 seconds, seed 7, through both. ACE-Step ran in ForgeHorde's Music tool (planner on), collection "Music trial: Stable Audio 3 vs ACE-Step"; Stable Audio 3 ran outside ForgeHorde for now. The tracks were judged on a private listening page as blind A/B pairs.

## Setup

- Stable Audio 3 Medium (1.4B, Stability AI Community Licence: free for research and for commercial use under USD 1,000,000 revenue a year; outputs may not train other foundation models). The PyTorch release targets CUDA; on a Mac it runs through Stability's own MLX build (`optimized/mlx` in github.com/Stability-AI/stable-audio-3, commit 790793b), which needs its own converted weights (`stabilityai/stable-audio-3-optimized`, MLX folder: DiT 2.9 GB, SAME-L decoder and encoder 1.7 GB each, T5Gemma 0.6 GB). The 9.7 GB PyTorch download in `~/ai/stable-audio-3-medium` is not used by this route.
- Installed in `~/.local/share/forge/sa3` (venv on Python 3.14 with mlx 0.32.5); every run under `tools/image-models/engine.sb` (no network, writes only in its own folder).
- ACE-Step 1.5 (MIT) as already installed for the Music tool.

## Results

| | Stable Audio 3 Medium | ACE-Step 1.5 |
|---|---|---|
| Time per 30 s track | 8 to 12 s | 124 to 158 s |
| Memory | about 3.2 GB (process peak) | the machine at 16.8 to 17.2 of 17.2 GB, swap growing up to 11.4 GB; the fifth run (shrine) was stopped by macOS (exit code -15) and redone alone |
| CLAP against its own words (Sound check) | 0.387 to 0.467 | 0.276 to 0.357 |

| Track | SA3 CLAP | ACE CLAP |
|---|---|---|
| Title theme | 0.456 | 0.339 |
| Velvet lounge bar | 0.440 | 0.319 |
| Neon dance club | 0.467 | 0.301 |
| Late-night ramen bar | 0.425 | 0.357 |
| Neon shrine | 0.387 | 0.276 |

Every track, from both models, was its own words' best match among CLAP's 13 descriptions. CLAP measures closeness to the words, not musical quality: the verdict waits on Mark's listening.

## So far

Stable Audio 3 Medium is about 15 times faster, uses a fraction of the memory and matches the words more closely on all five prompts. ACE-Step keeps what Stable Audio 3 cannot do: lyrics and vocals, and a planner that picks tempo, key and structure. If the listening agrees, the Music tool gets Stable Audio 3 as its default for instrumental tracks (ACE-Step kept for songs with words), and the 9.7 GB PyTorch copy can go.

## Both kept: the Music tool runs either (2026-11-25, afternoon)

Mark's verdict on the blind pairs: Stable Audio 3 sounds more polished, both have their place. The Music tool now has an engine choice and four modes for both (`tools/music-sketch/run.py`, `sa3.py`): make, vary (ACE-Step's cover task; Stable Audio 3's audio-to-audio), repaint (one stretch made again, the rest kept) and extend (a repaint past the source's end; Stable Audio 3 gets the source padded with silence and the tail inpainted). Lyrics, tempo and the planner stay ACE-Step's. The tool form shows each input only where it applies (`show_when`, docs/PLUGINS.md). Collection "Music trial 2: modes", listening page sections "What else they can do" and "From a sound back to notes".

| Run | Engine | Time | Memory peak (process) |
|---|---|---|---|
| Long track, 180 s | Stable Audio 3 | 31.9 s | 6.5 GB |
| Vary at 0.5 and 0.8 | Stable Audio 3 | 13.5 s, 12.1 s | 7.5 GB |
| Repaint 10 to 20 s | Stable Audio 3 | 14.4 s | 7.5 GB |
| Extend 30 to 60 s | Stable Audio 3 | 17.7 s | 9.1 GB |
| Song with lyrics, 60 s | ACE-Step | 159.1 s | 25.5 GB (swap) |
| Vary at 0.5 | ACE-Step | 137.1 s | 24.8 GB |
| Repaint 10 to 20 s | ACE-Step | 131.7 s | 24.7 GB |
| Extend 30 to 60 s | ACE-Step | 150.1 s | 24.9 GB |

Stable Audio 3's repaint keeps the rest of the sound: outside 10 to 20 s the output differs from the source by 0.01 to 0.02 mean absolute sample value, against 0.15 inside. All lengths came out exact (30, 60, 180 s). Musical judgement waits on Mark's listening.

Not tried yet: Stable Audio 3 LoRA training on the Mac (its MLX build includes `lora_train_mlx.py`; a candidate dataset is the game's own LMMS building tracks), and ACE-Step's base-model tasks (lego, extract, complete: the turbo model refuses them).

## From a sound back to notes

New: `POST /api/songs/from-sound` and the Audio editor's "As a new song" in the Gallery sound picker (`server/forge/song_from_audio.py`). The stem split tool (Demucs, 4 stems) splits the sound; the To notes tool turns each stem into notes and cuts a sample of the stem's own sound to play them (pitched stems: Basic Pitch plus one clean note; drums: a new drum pass, `tools/audio-notes/drums.py`, finding kick, snare and hat in their own bands as General MIDI notes 36, 38 and 42, plus one clean hit of each). Each stem stays on its track as its stem (off), the whole sound as a muted audio track. Stems quieter than -40 dB get no track (the voice stem of an instrumental measured -46 and -55 dB).

| Sound | Tracks | Time (split + notes) |
|---|---|---|
| Title theme, Stable Audio 3 | drums 192 hits, bass 36, other 311 | about 1 min |
| Title theme, ACE-Step | drums 185 hits, bass 57, other 460 | about 1 min |
| Neon, neon (sung), ACE-Step | drums 379 hits, bass 119, vocals 113, other 665 | about 1 min |

Drum pass check on an earlier 90 BPM ACE-Step song: tempo found 89.9 BPM; hits land on a steady grid a quarter beat after the song's start; the snare band also catches some kick beats (tuning to do). The editor showed keyed samplers as LMMS instruments: now a "kit" kind of its own.

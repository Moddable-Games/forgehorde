# Dettato and Stem Fission against Basic Pitch and Demucs (2026-12-29)

Both new models claim to beat what the Audio tools used. Our own LMMS songs settle it, because their notes and stems are known exactly.

## Setup

- Three Neon Knights songs: MUS_APT_01 (trip hop, 94 s), MUS_ARCADE_02 (electronic) and MUS_CLUB_LOUNGE (jazz trio with trumpet), the last two cut to 40 s. Rendered by LMMS with the TimGM6mb soundfont. For MUS_APT_01 each track was also rendered alone; the five add up to the mix within -69 dB.
- [Dettato](https://github.com/kobimusic/dettato) (Apache 2.0, commit 097b0bd) and [Stem Fission](https://github.com/facebookresearch/stem-fission) v1-Small (MIT, commit 68b464e) in `~/.local/share/forge/ears`, on the Mac's GPU, inside the engine sandbox. Mac with 16 GB.
- Notes: F1 score, right pitch and start within 50 ms. Stems: SI-SDR in dB, higher is cleaner.

## Notes from the full mix

| Song | Basic Pitch | Dettato |
|---|---|---|
| MUS_APT_01 | 0.26 | **0.82** |
| MUS_ARCADE_02 | 0.64 | **0.96** |
| MUS_CLUB_LOUNGE | 0.64 | **0.99** |

Dettato also sorts notes by instrument: piano, double bass and trumpet were all named correctly in the lounge song. It takes a little under half the sound's length; Basic Pitch takes seconds.

Weak spots:

- The MUS_APT_01 string part played alone: 31 of 152 notes found (0.34), though Basic Pitch did worse (0.06).
- Closed hi-hats: almost none found in MUS_APT_01 (1 of 204). Its kick and snare were as good as or better than our drum pass there and in the electronic song.

## Stems (MUS_APT_01, 20 to 60 s)

| Stem | Demucs | Stem Fission |
|---|---|---|
| Drums | 13.7 | **25.3** |
| Bass | -0.2 | **9.8** |
| Everything else | 9.1 | **14.5** |

40 s of audio took 33 s. At its default precision the model needs 15 GB of GPU memory and the Mac swapped until the run was stopped; at half precision (bfloat16) it peaks at 7.8 GB.

## Verdict

- Stem Fission is the Stems tool's default for four parts. Demucs stays for six parts and quick runs.
- Dettato is the To notes tool's default for pitched sounds and whole mixes. Basic Pitch stays as the quick choice.
- Our drum pass stays for drums, because of the hats. Taking kick and snare from Dettato and hats from our pass is worth trying.
- These are soundfont renders. Real recordings, with voices and effects, are still to be heard.

# A song sung by local models: "Destinations Unknown" (2026-12-29 to 31)

Can local models write and sing the missing title song of a 2020 album, in the album's own style, and can the result be edited like any other song? Everything ran on a 16 GB M1 Pro. The finished song and its video are at [smalley.my](https://smalley.my/thoughts/destinations-unknown/).

## Models

| Model | Used for | Cost here | Verdict |
|---|---|---|---|
| Stable Audio 3 Medium, LoRA on the album | The album's style | 9.2 GB and 2.5 s a step on short pieces; 11.7 GB and 12.5 s a step on whole songs (up to 241 s) | Dropped. Three runs: the first had wrong lengths in its labels and got worse with more steps; the third (8 whole songs, 400 steps) was no nearer the album than the untrained model |
| Stable Audio 3 Medium, untrained | A solo sitar opening | Seconds | Kept |
| YuE2 3B | Lead voice | About 6 minutes per minute of song | Kept: the most believable singer |
| ACE Music v1 Flash (4-bit, staged) | Backing voices; one album track or several as a style reference | About 7 minutes a song | Kept: best at sharing lines between voices and following a reference. It takes liberties with the tune unless given a score |
| Stem Fission, Dettato, Captions (word times) | Taking a finished song apart | See `dettato-stem-fission.md` | Kept |

## What worked

- One tune for every singer: YuE2's score, edited, given to both models, so their parts fit together.
- Keeping YuE2's own band stem for melodies. Lines replayed from its notes sounded less polished, so notes were used for drums and bass only.
- Backing voices from takes made without a reference song. With one, the separated voices carried music with them.
- Backing lines placed after the lead's lines, not under them.
- Asking ACE Flash for the full length (263 s): left to itself it planned 225 s and dropped the ending.

## Pitfalls

- YuE2 plays at 84.0 beats a minute when its score says 85. Additions must be timed to the measured beat.
- Tracks made from sound came out 7 to 8 dB quieter than their stems and were balanced by hand.
- A laptop that sleeps kills a long render: start it under `caffeinate -i`.
- Glitch effects that change at random every frame can break the limit of three flashes a second. Check the finished video.

## Licences

- YuE2: weights CC BY-NC 4.0. Its MODEL_LICENSE (read again 2026-12-31) lets people acting as individuals publish and sell what they make, credit optional; companies need a licence.
- ACE Music v1 Flash: community licence, read 2026-12-29. See `docs/RESEARCH.md`.
- The video's posters are NASA/JPL-Caltech's "Visions of the Future". JPL's image policy (its text as kept by [SPDX](https://spdx.org/licenses/JPL-image)) asks for the credit "Courtesy NASA/JPL-Caltech" and forbids implying that they endorse anything. JPL's own page refused an automated read.

## Not tried

A LoRA picker in the Music tool (no LoRA was worth keeping), and an ACE-Step 1.5 LoRA (ACE Flash covered the voices). ACE Flash was run by hand and is not a ForgeHorde tool yet.

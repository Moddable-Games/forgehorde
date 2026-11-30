# Animated character sprite sheets: sources compared

2026-11-16. Every result is on the Gallery page, collection "Sprite animation trial". Two characters drawn earlier by FLUX.2 Klein 4B: the hooded knight (the hero, drawn with the Studio hero as reference) and a street medic. Every source is packed by the Sprite sheet tool so they compare in one format: the art's own pixel size, one 32-colour palette, feet on one line, sheet + GIFs + manifest.

## Sources

| Source | What it gave | Time | Verdict |
|---|---|---|---|
| Baseline (Sprite sheet tool, no model) | Front view only: idle breathing, walk, hop, hurt, 8 frames each, from the character's own pixels | under 1 s | Reads clearly for hop and hurt; idle and walk are stiff. The hero's long robe shows a step at the hip in the walk (the body is cut from the legs) |
| Klein 4B, single view with the character as reference | "Side view" and "back view" asked separately | about 2 min each | Fails: the hero came back facing the viewer both times; the medic's side view came back as a three-quarter view, its back view as the front. With one figure the reference wins over the prompt |
| Klein 4B, turnaround board (4 views in a row) | Front, left, back, right | about 2 min | Works for both: consistent costume, colours and size across the four views |
| Klein 4B, walk-cycle board (asked 6 frames) | 5 frames each | about 2 min | Hero: a real cycle, legs and cloak change through the frames. Medic: five near-identical mid-stride poses, not a cycle |
| Klein 4B, attack board (hero, 4 frames) | Wind-up, energy punch, guard, recover | about 2 min | Reads as a sequence; the energy colours the second frame |
| Puppet walk (Neon Knights `puppet-walk.py`) on the Klein turnaround | 8-frame walk in all four directions | seconds | Side views swing the legs, but where the art already shows two legs the copy adds a third boot; front and back as the baseline |
| Wan 2.2 TI2V 5B, a side view as start picture | 33 frames, 512 x 512, cut to 12 by the Sprite sheet tool's video mode | 9 min, 7.4 GB each | Medic: a real walk, the legs step through the clip (mean change 5.6 levels a frame round the legs), but it half-turns to the viewer in the early frames. Hero: almost still (1.5 levels a frame): Wan held the long-robed figure in place |
| Klein 4B, short prompts from a side-view reference ("four frames walking left, well apart") | 4 frames | about 2 min | Worse: Klein mostly copied the reference four times; where a frame changed it drew a different, unhooded person |
| Klein 4B, walk board with every leg position spelled out (medic, 2 seeds) | 5 frames each | about 2 min | More leg variety than the plain prompt, but the facing flips between frames |
| Klein 4B with a pose board or single pose silhouettes (from the Wan medic walk) as second reference | 5-6 frames / 1 each | about 2.5 min each | Silhouettes ignored: every frame copies the reference standing pose. Klein follows the first reference's pose, not the second picture |
| Klein 4B redrawing puppet-walk frames (puppet frame first, hero second), one frame at a time | 1 each | about 2.7 min, 11 GB | The best side view of the hero so far (true profile, two boots, sash and gauntlets kept), but all four in the same mid-stride pose: a key pose, not a sequence |

| Wan 2.2 TI2V 5B from the Klein walking key pose (hero) | 33 frames, cut to 12 | 9 min | Now walks: 5.2 levels a frame round the legs, against 1.5 from the standing turnaround view. The start pose decides whether Wan moves the figure. Cut-out rougher (Klein's pink there was dusty, not flat magenta) |

**So far:** Klein gives clean key poses and turnarounds; real motion came from Wan, once it starts from a pose already in motion. The working chain: Klein turnaround -> Klein redraw of one walking key pose per direction -> Wan clip from it -> Sprite sheet video mode. Frame-by-frame pose following would need pose conditioning (ControlNet-style), which our Klein route does not have.

## What the tools learned

- **Boards, not singles.** Klein holds a character across several figures on one canvas far better than it follows "side view" for one figure. Ask for every view or every frame in one picture, then split it.
- **Board splitting** (`pack.split_board`): figures that touch (overlapping cloaks in the hero's walk) join into one piece. A piece at least 1.6 times as wide as the board's narrowest figure, and wider than 0.75 of its own height, is cut at its thinnest columns. A front view beside side views (about 1.5 times as wide) stays whole.
- **Palette**: k-means over distinct colours weighted by the square root of their area. Median cut by pixel count gave the medic's white coat most of the colours and lost the teal visor and blue jeans.
- **Shadows**: a figure on magenta often gets a darker-magenta shadow; pixels with the key's hue but less light are now background.
- **Video in**: tools take MP4 or WebM inputs; the Sprite sheet tool's video mode takes evenly spaced frames and packs them like a board.
- **Pixel size**: found from the art itself (edge autocorrelation): 5.5 source px for the medic picture, 3.5 for the hero, 3.0 on the Klein boards.

## Still to try

- Klein walk boards with the phases drawn as named poses (contact, passing...) or with a stick-figure pose board as the second reference.
- Layered walks (SAM-cut legs) on the turnaround side views, which avoid the puppet's extra leg.
- Exports for engines (RPG Maker MV/MZ 3 x 4, Aseprite JSON, Godot SpriteFrames), from the SpriteBrew card.

## Round 2 (2026-11-25): Klein 9B, named poses, the pixel art style

Collection "Sprite animation trial 2"; the same two characters and references as round 1. Contact sheets: `sprite-round2/hero.jpg`, `sprite-round2/medic.jpg`, `sprite-round2/wan.jpg`. The hero's prompts now say no face and no skin and use no gendered words.

| Route | What it gave | Time | Verdict |
|---|---|---|---|
| A. Klein 9B turnaround board, seeds 7 and 8 | Front, left side, back, and the back again | about 2.5 min | Cleaner than 4B's (crisper outlines, sash and gauntlets kept, the hood's face stays shadow with red eyes). Both seeds and both characters drew the back view twice in place of the right side: mirror the left side instead. The medic's trousers are black from the front and blue jeans from behind |
| B. Klein 9B walk board, every leg position named, seeds 7 and 8 | 4 to 5 figures (6 asked) | about 2.5 min | Facing now holds (all facing right; 4B flipped between frames). The hero is drawn three-quarter, not in profile. Medic seed 7: five near-identical mid-stride poses, round 1's failure again; seed 8 and the hero's seed 8 vary the legs (passing frames appear) but not in cycle order |
| C. Klein 4B with the Pixel art style (adirik LoRA), named walk, 8 px cut | 5 figures | about 1.5 min | The cleanest pixel look, but figures face left and right in turn on both characters: not usable as a cycle |
| D. Klein 9B walking key pose (round 1's puppet frame as layout), then Wan 2.2, then the Sprite sheet tool | 12 frames | key pose about 2.5 min, Wan about 9 min | The key pose is the best side view yet (stride, both boots, cloak trailing). Wan steps the legs but turns the figure towards the viewer in some frames, and the dusty pink background (not flat magenta) leaves red specks round the cut-out |

**So far, after two rounds:** no model draws a usable walk cycle frame by frame. Klein 9B is the better source for still views (turnarounds, one key pose per direction); motion still has to come from elsewhere. Next to try: the layered walk (`tools/art/layered-walk.py` in Neon Knights: legs cut by SAM and swung, everything else rigid) on Klein 9B's side view and key pose, and Wan from a key pose redrawn on flat magenta so the cut-out is clean.

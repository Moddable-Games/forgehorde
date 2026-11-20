# Parallax layers with Klein

2026-11-16. The scene: the Klein 9B rooftop title from behind (job 20261114-181331-2c1395, 1344 x 768). The question: can the model that drew a scene give its layers whole, so a parallax scene has no gaps where a near layer hid the far one? Gallery collection "Parallax layers trial". FLUX.2 Klein 4B, the scene as reference, each about 2 minutes (3.3 minutes with a second reference).

| Asked for | Result |
|---|---|
| The scene with the figure removed (clean plate) | Works: the figure is gone, rooftop ledge, canal and city painted in. Lines up with the original exactly (no shift by phase correlation; mean difference 7.7 of 255, Klein re-drawing rain and lights) |
| The same with the hero picture as second reference | Fails: the figure is swapped for the hero instead of removed |
| Far city and sky only (rooftop removed) | Fails: comes back as another clean plate, rooftop still there |
| Rooftop only, or figure only, on flat magenta | Fails: the whole scene comes back tinted magenta, nothing isolated (with the hero reference the figure becomes the hero) |
| The clean plate with the rooftop painted flat magenta by a depth mask (Depth Anything V2 Small, depth > 0.5 = 24 % of the picture), "fill the magenta area with the city continuing below" | Works: streets, buildings and lights carry on down past where the rooftop was; a small magenta strip left in one corner. Lines up with the plate (no shift; mean difference about 12, slightly darker grade) |
| The original with the figure painted magenta (difference mask), "fill with what is behind" | Mostly works, with an odd post where the legs were; the plain clean plate is better |

**Method that works:** Klein cannot pick a layer out, but it can paint in what is behind one. Depth (or a cut-out) decides each layer; for each layer from the front, paint it magenta on the picture behind it and ask Klein to fill the magenta: figure -> clean plate; rooftop -> far city. Every result keeps the full 1344 x 768 frame. Use each fill only inside its own mask (Klein re-grades the rest slightly).

## A whole scene from Klein layers (2026-11-16, later)

Four layers, nearest first, rendered with the parallax tool's own renderer and page (`docs/trials/parallax-klein/`, `assemble.py`; open `/trials/parallax-klein/parallax.html` on the server):

1. **Figure**: cut from the original by BiRefNet (the cutout tool now records its crop `box`). A difference mask against the clean plate lost the legs (Klein redrew that area much the same) and a looser threshold took in the background Klein had slightly redrawn.
2. **Rooftop**: the clean plate where depth > 0.5. Moves with the figure, so the feet stay planted (the figure measured 0.72 against the rooftop's average of 0.80: one depth per layer cannot hold both).
3. **City**: the "city continues below" fill where depth > 0.15; its leftover magenta corner painted out by Telea.
4. **Far skyline and sky**: Telea fill behind the city. Klein failed both ways here: a 58 % hole came back still magenta (2 seeds), and a 13 % strip along the skyline came back magenta too, with seed 11 tinting the whole frame pink. **Klein fills solid areas (a figure, the bottom quarter) but not large holes or thin strips.**

Against the tool as it is (Telea for every hidden part, job 20261116-142539-ef61a4) at the far ends of a 3 % drift: the tool leaves a ghost outline and a smudged patch beside the figure; the Klein layers show the canal and monorail cleanly behind it. The far strip is haze, so Telea is enough there.

**Method:** Klein fills for what solid near things hide (figure, foreground), BiRefNet for the figure's edge, Telea for thin strips of haze or sky.

## Clean plate in the parallax tool (2026-11-16)

The tool's own video still had a pink smudge with the hood's outline where the knight stood: Telea paints hidden parts from nearby colours, and the knight's fringe (at an in-between depth) sat in the far layers. Taking the plate's pixels only where it differs from the picture left a faint outline (the fringe was still in the far layers). Mark's suggestion fixed it: **the depth of the scene without the character**. The tool now takes an optional clean plate; the background layers are cut from the plate's own depth and pixels, and the figure (where the picture differs from the plate) is a layer of its own, moving with the plate's depth just under its feet. Job 20261116-145625-46b3cd: no smudge, no outline, legs and reflection kept, 20 s.

## Three layers (2026-11-16, Mark)

Mark still saw a smudge, and asked for three layers only: foreground (rooftop with the character), the city as a whole, the sky (smog, moon). Splitting the city made overlaps. Two causes of the smudge found in the layers themselves: the figure cut (picture against plate) took in a patch round the knight where Klein had redrawn rain and ledge, and that patch travelled with him; and Telea filled the sky behind the city with long streaks pulled from the skyline. Now: `depth.three` (sky = the top rows' depth plus 0.015, so towers lost in smog go with the sky; the rest split into foreground and middle at its natural break); with a plate, every layer is cut from the plate and the figure (picture differs from the plate **and** stands nearer than it) joins the foreground from the original, so it moves with the rooftop; the sky's hidden part is filled with soft haze (normalised blur), not Telea. Three layers are the default. Job 20261116-150245-5b2a6c: no smudge, no patch, no streaks, 17 s.

## Klein fills each layer (2026-11-16, later)

Mark saw smudges in the sky behind buildings, and the city still splitting a little. Two causes: the sky layer behind the city was haze blurred from the towers' colours; and the depth skyline cut faint far towers in two (top in the sky, base in the city), so they ghosted as the layers slid. Rise and fall also showed the frame's bottom edge: the crop was sized for side moves only (`render.crop_for` now crops for the move's own direction).

Each layer now gets a whole picture from Klein, like the clean plate: an **empty sky** (asked to remove the whole city; seed 11 clean, seed 7 kept half the city) behind the city, the **city continued below the rooftop** behind the foreground. The city layer takes everything under a smooth line drawn above the highest towers (a wide envelope of the depth skyline, raised 20 px, soft top edge), so every tower moves whole with the city. Recipe: `parallax-klein/recipe/three-layers.md`; scene on the trial page (drift) plus `parallax-rise.mp4`. No smudge, no ghost towers, both moves. Not yet in the tool: it needs the two extra Klein pictures as inputs (or made by the tool).

## Weather layer (2026-11-16)

Rain in a source picture moves with whichever layer it is in, so pictures are now made dry and weather is drawn over the scene: `tools/parallax/weather.py`, modelled on RPGJS / CanvasEngine weather (@canvasengine/presets, MIT): Studio's preset names and vocabulary (speed, wind, density, colours, sway, spin, flicker, haze). Particles (rain, snow, ash, embers, leaves, petals, fireflies, spores, sand) in two sheets, far and near, each following the camera by its own factor; fog as tileable noise drifting round a small circle, heavier low down, drawn behind the nearest layer. Every motion is a whole number of cycles per clip, so the video loops. The parallax tool has a Weather choice (25 presets). Not yet in the web player.

## Gentler background (2026-11-16)

Mark: the background moved far too much against the foreground, and the city hardly at all. The old pivot (a quarter of the way from far stood still, farther moved the other way) gave the sky -0.33 and the city 0.08. Now every layer moves the same way by depth, from 0.04 (farthest) to 1 (nearest): sky 0.04, city 0.34, rooftop and hero 1.

Then (Mark: "all 3 even more subtle"): default move 2 % of the width instead of 3 %, same ratios.

## Dry by drawing, not by removing (2026-11-16)

Klein's "remove the rain" edits softened the hero (frayed crimson edges, straps and gauntlet detail blurred; seed 11 worst). Drawing the scene dry from the start with the hero reference (the Studio full-size picture, upload 4157c208...) keeps him whole: scenes B and C redrawn from their original prompts with the rain taken out (B jobs 20261116-162437-afe454, C 20261116-162437-e29921, seed 7 each; B seed 11 lost the tattered cloak).

**Next:** a "Layers by fill" option in the parallax tool: depth bands as now, then a Klein fill for each band's hidden area (heavy, about 2 minutes per layer), so the far layers are whole.

## Layers by fill in the tool (2026-11-20)

The parallax tool's "What the foreground hides" now has "Drawn by Klein for every layer behind the front": every layer but the farthest (sky, haze) gets its own Klein fill. Rooftop title, 4 layers by depth, drift, against Telea (Gallery collection "Parallax layers trial"):

- First try, each fill asked for everything nearer at once (rooftop, figure and monorail band): the second fill came back a flat mauve wash, Klein softening the magenta instead of painting (job 20261120-110613-1b69a4). The hole was too large, as on 2026-11-16.
- Chained (job 20261120-111300-c3afd2): each fill starts from the previous one and paints only the next band. The second fill is a whole city: monorail gone, bridge, trees and canal drawn behind it; layer 3's hidden part shows streets where Telea left blur (job 20261120-110613-21907f). Leftover mauve inside the hole is now painted out too.
- A pink stub stays where the figure stood in both fills; it is under the front layer and never seen.

About 2 minutes per Klein fill (heavy lane).

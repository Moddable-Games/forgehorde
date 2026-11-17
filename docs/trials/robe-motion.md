# A moving figure on an empty rooftop

2026-11-16 to 17. The question: can the hero stand in a parallax scene with his cloak moving, while the camera circles? Gallery collections "Robe motion trial" and "Parallax layers trial". Results in `docs/trials/robe-motion/` (open `/trials/robe-motion/page-B7/parallax.html`, steady rain, and `page-C11-fog/parallax.html`, heavy fog, on the server; both with the Klein fill). Night fog barely shows on an already hazy night scene: use heavy fog there.

## The figure

- **Poses**: FLUX.2 Klein 4B with the full-size hero reference, photorealistic, on flat green (front, back, both profiles, three-quarter back, crouching, hand raised). All seven kept the costume.
- **Motion**: Wan 2.2 TI2V 5B from the front and back pictures, 33 frames: "the figure stands still, only the cloak and cloth strips sway in a light wind, lights pulse, the camera and green background stay still". The feet stay put to within 1 px; the outline's centre moves 1 to 4 px with the cloak. The back view moves only the cape and hem; the front also shimmers a little all over.
- **Key**: alpha from how far green beats red and blue. Two kinds of spill: see-through edges (mixed with the screen: unmixed, the screen's share taken out) and green light bounced onto the red cape lining (solid, read olive-amber: green capped toward crimson on warm pixels, as the hero has no yellow). Played forwards then back so the loop never jumps.
- **Speed**: Wan's clips run at 24 frames a second; two thirds of that gave the calmer cloak Mark chose.

## The rooftop

| Tried | Result |
|---|---|
| Klein: "the reference with the hooded figure removed" (4 scenes) | Fails: the figure is still there in all four |
| Klein: the figure painted magenta (BiRefNet mask, dilated), "fill with what is behind it, no person" (3 scenes) | Fails: a pink person-shaped figure drawn where the magenta was |
| Klein text only: the same scenes with "the rooftop is completely empty, a clear open stretch of wet roof edge" (B and C, seeds 7 and 11) | Works: four empty rooftops; Mark chose B seed 7 and C seed 11 |

So the scene is drawn empty and the figure added by us, not removed afterwards.

## The scene

The parallax tool's new "ground at the bottom" cut (`tools/parallax/ledge.py`):

1. **Foreground**: everything below the top edge of the nearest depth band (no holes under a solid roof). The figure is drawn on it each frame, with a contact shadow and a faint reflection in the wet roof, its colours pulled half way toward the scene round its feet: studio light read as pasted on.
2. **Middle**: the picture, and under the roof edge Klein's "city continuing below" (the roof painted magenta), colour-matched over 110 rows and blended over 60. A 70 px Telea band first: Mark saw it blur whenever the circling camera lowered the roof.
3. **Sky**: above a flat skyline (301-column envelope, 30 px up), haze below, the moon kept. The first, 121-column line dipped between towers and cut a faint far tower in B7 in two; its halves moved at different speeds.

Depth Anything Small finds the same roof edge and skyline as Large (within a few px), so the tool stays light; only the Klein fill puts a run in the heavy lane (`heavy_when`). The full job (Klein, figure, steady rain, 8 s circle at 2 %) ran through the queue in 163 s, 122 of them Klein (peak 11.1 GB).

Weather now also plays on the web page (`web/weather.js`, settings from `weather.py` in scene.json; fog as a noise picture behind the foreground), and the figure is an animated WebP layer.

## Weather (2026-11-17, later)

All 24 presets side by side on C11 showed: fog thickest at the frame's bottom, which the rooftop hides (morning, forest and swamp fog differed only in colour); ash dark on a dark night; light snow, leaves and petals too small; dust and sand barely there. Fixes: fog lies thickest where the ground starts (`Fog.floor`), the three faint fogs stronger, ash pale with a little haze, snow, leaves and petals bigger, sand brighter with more haze. Mixes (`+`) draw fog behind the ground and particles in front.

The moon in C11 was split from its clouds: the skyline envelope, pulled up by the tall buildings at both edges, ran across the moon's lower half, so its clouds moved with the city. In the moon's columns the line now drops below the moon unless a building stands in front.

Weather is a render of saved layers, not a whole parallax run: the Parallax weather tool takes a finished job's video and renders any number of weathers from its folder (about 40 s each, light lane). Gallery collection "Parallax weather trial": B7 and C11, every preset and nine mixes.

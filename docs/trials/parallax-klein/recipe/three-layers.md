# Three-layer scene recipe (2026-11-16)

Pictures (Gallery, collection "Parallax layers trial"):
- original: job 20261114-181331-2c1395 (flux2-klein-9b-title-back.png)
- clean plate, person removed: job 20261116-130701-070cdf (flux2-klein-4b-7.png)
- city continued below the rooftop: job 20261116-133620-4f5a7c (magenta corner painted out)
- empty sky, whole city removed: job 20261116-151330-ab059d (seed 11)

Layers:
1. Foreground: the original; mask = rooftop (nearest depth band of the plate) + the figure (differs from the plate and stands nearer).
2. City: the plate, with the "city below" picture under the rooftop; mask = everything under a skyline line with a 28 px soft top, minus the moon.
   Skyline: the plate's Depth Anything Large skyline (first row nearer than the top rows' depth + 0.004), a minimum over 121 columns, smoothed (sigma 25), raised 20 px. So every tower goes whole into the city, faint far ones included; cutting at the depth line split far towers between city and sky (ghosts).
3. Sky: the plate above the line, Klein's empty sky (colour-matched to the 50 px of haze over the line) below it, the plate kept round the moon.

## Scene 7 (full circle, 2026-11-16)

Mark's review of scene 6: the hero carried bits of canal and train (the figure cut by difference with the plate), the two towers by the moon grew as the camera went down, and the strip under the rooftop had a line and another palette.
- Hero: BiRefNet cutout of the original (job 20261116-154359-8cbfd1, mask placed at its box) instead of the difference with the plate.
- Towers by the moon: the sky layer had kept the plate's own pixels round the moon, tower tops included, so a second copy of them slid up behind the city. The sky is now the plate above the city's soft edge (and the moon), with haze grown from that clean sky below it; the empty-sky Klein picture is no longer needed.
- Under the rooftop: Klein's picture matched to the plate (mean and spread per channel over the 110 rows above the roof edge; it was darker and less blue) and blended in over 60 rows.
- Move: new `circle` (side to side and up and down in one loop, equal reach), 8 s: `parallax-circle.mp4`.

Rain painted into the picture moves with whichever layer it is in; the next scene should be drawn dry and get rain as its own layer.

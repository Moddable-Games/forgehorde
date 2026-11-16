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

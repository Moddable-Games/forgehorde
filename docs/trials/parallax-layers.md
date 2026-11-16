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

**Next:** a "Layers by fill" option in the parallax tool: depth bands as now, then a Klein fill for each band's hidden area (heavy, about 2 minutes per layer), so the far layers are whole.

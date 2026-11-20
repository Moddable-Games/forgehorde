# Turn an object: keeping Klein to a new angle

2026-11-20. Gallery collection "Re-angled references". FLUX.2 Klein 4B, three seeds (7, 8, 9) per run unless noted.
Picture 1 is the original pixel taxi (rpgjs `art/props-v001/PROPS/CAR_TAXI_SIDE.png`, side view, front to the right);
picture 2 is a view of it turned by TripoSR, drawn from TripoSR's own 3D representation at 20 degrees up.

## What held the angle

| Run | Picture 2 | Prompt | Angle kept |
|---|---|---|---|
| Pixel three-quarter | turned 45 | "Redraw the taxi from picture 2 at exactly picture 2's angle..., in the pixel-art style of picture 1" | 3 of 3 (seed 7 repeats exactly) |
| Photoreal, first try | turned 45 | "A photorealistic photo of the taxi from picture 1, at picture 2's angle" | 0 of 1: Klein drew its own view |
| Photoreal, picture 2 as subject | turned 45 | "Redraw the taxi from picture 2 ... as a photorealistic studio photo, with the colours of picture 1" + angle in words | 3 of 3 |
| The same, pictures swapped | turned 45 first | same wording with the numbers swapped | 3 of 3: order does not matter |
| Head-on, first try | turned 90 | pixel prompt, no angle words | 0 of 1: fell back to a three-quarter view |
| Head-on, angle in words | turned 90 | + "front bumper, headlights, grille and windscreen face the viewer directly..." | 3 of 3 (either order) |
| Words only, no picture 2 | none | angle in words | broad view right, but the three-quarter is mirrored (front lower left when asked lower right) on 3 of 3, a generic camera height, and a cleaner, more generic taxi |
| Clay render as picture 2 | Blender Workbench render of the TripoSR mesh | "picture 2 is a grey clay model, shape only" | angle kept, but the grey leaks in (plasticine bonnets): rejected |

So: the prompt names picture 2 as the thing to redraw, and says the angle in words. The turned view gives the exact
direction, camera height and the original's look; the words keep unusual views from falling back.

## The tool

`tools/turn-object` (TripoSR's one view in about 30 s, then Klein through the image-models tool). Checked on the taxi
head-on (2 of 2) and the pixel vending machine VENDING_01 at 45 degrees (2 of 2, from a 50 px wide picture).

## Open: marks on the front

Head-on, the taxi's bonnet gets patterns. Telling Klein that picture 2's smudges are not markings changed nothing.
Blurring the inside of the turned view (outline kept; kept in the tool) turned blotches into tidy checker bands, angle
still kept. Likely cause, untested: "checker stripe" is in the details to keep, and head-on the sides that carry it
are hidden, so Klein puts it on the bonnet. Next test: the same run without the stripe in the details.

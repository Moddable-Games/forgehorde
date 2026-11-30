# Pixel art LoRAs (2026-11-24)

Can a free pixel art LoRA beat the SDXL set-up we use now (SDXL base + nerijs pixel-art-xl)?

## What ran

The four pixel prompts of the image trial of 2026-11-14 (noodle-bar storefront, vending machine, street medic, the hero), seed 7, 1024 px, through four set-ups. Gallery collection "Pixel LoRA trial".

| Set-up | Base | Licence (read from each model card) |
|---|---|---|
| nerijs/pixel-art-xl (now) | SDXL base | CreativeML OpenRAIL-M |
| artificialguybr/PixelArtRedmond (Lite64, trigger `PixArFK`) | SDXL base | CreativeML OpenRAIL-M |
| Limbicnation/pixel-art-lora (sprite LoRA) | FLUX.2 Klein 4B | Apache 2.0, CC0 training images |
| adirik/pixel-art-lora-flux.2-klein-4B (trigger `PXART4`) | FLUX.2 Klein 4B base | Apache 2.0, bghira/free-to-use-pixelart |

Also handful/mndf-pixel-flux2-klein-4b (image to image: a 3D map render repainted as isometric pixel art) on a 1024 px crop of the Centre map render and on a Places photograph of the Billboard tower.

Left out: Retro-Pixel-Flux-LoRA (FLUX.1-dev, non-commercial base, unfinished); LostMedia/RetroDiffusion and Yntec/RetroRetro (a re-upload of Astropulse's paid model with no source or permission, and a merge of it).

## Results

| Set-up | Per picture | Verdict |
|---|---|---|
| SDXL + pixel-art-xl | 120-137 s | Good and on a true pixel grid; colours muted |
| SDXL + PixelArtRedmond | 118-126 s | No better: chunky, the storefront runs off the edges, the medic drawn oddly |
| Klein 4B + sprite LoRA | 65-71 s | Noise on every prompt, characters included: the file does not work in mflux 0.24 (it also trains the embedders and modulation layers, and uses rsLoRA scaling) |
| Klein 4B + adirik | 65-76 s | Cleanest outlines, most readable objects, flattest magenta, best hero; painted its trigger "PXART4" onto a sign and a machine; shading inside the outlines is smooth, so it needs a true-pixel cut |

The map LoRA barely changed the Centre crop (it is already pixel art) and turned the night photograph into a bright daytime isometric illustration with streets and a sea it invented: attractive, not game art.

Kept: adirik, as the Pixel art style of Generate (Klein 4B), without its trigger word (see the follow-up) and with an 8 or 16 px true-pixel cut. The other three LoRAs were deleted.

The Klein LoRAs were run on the distilled Klein 4B (mflux 4-bit) that Generate uses; adirik was trained on the undistilled base and still worked.

## Follow-up: the trigger word and the pixel cut

With the trigger at the start of the prompt the model painted "PXART4" on a sign and a machine; at the end it painted it on the sign and as a signature in the corner. Without the trigger the LoRA's style holds (it is baked into the model) and the word is gone; the sign shows the same made-up letters every model draws. The 8 px cut gives clean 128 px sprites (windows, door, awning, bottles readable); 16 px (64 px) is too coarse for buildings.

Generate now offers Style: Pixel art (adirik, no trigger word) and True pixels (8 or 16 px).

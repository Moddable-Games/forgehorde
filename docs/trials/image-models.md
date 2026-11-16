# Image models against SDXL on our own prompts

2026-11-14, with Qwen-Image 2.1 added on 2026-11-15. Every picture is on the Gallery page, collection "Image trial 2026-11-14"; choose Compare there to see prompts against models.

## Models

| Model | Engine | Weights | Licence (model card) |
|---|---|---|---|
| FLUX.2 Klein 4B | mflux 0.24.0 (MLX) | mflux-community 4-bit | Apache 2.0 |
| FLUX.2 Klein 9B | mflux | mflux-community 4-bit | FLUX non-commercial |
| Z-Image-Turbo | mflux | mflux-community 4-bit | Apache 2.0 |
| Qwen-Image 2.1 | stable-diffusion.cpp (Metal) | unsloth Q4_K_M, Qwen3-VL-8B Q4_K_M text encoder | Qwen research licence (non-commercial) |
| SDXL base (+ pixel-art-xl LoRA for pixel prompts) | diffusers on MPS (sdxl-image tool) | fp16 | OpenRAIL++ / OpenRAIL-M |

mflux and stable-diffusion.cpp are outside code: both run under `tools/image-models/engine.sb` (no network, writes only in a temporary folder). stable-diffusion.cpp was built from commit 532d2c1 under the same kind of profile; the build needed the SDK's libc++ headers (`-nostdinc++ -isystem <sdk>/usr/include/c++/v1`, for C++ and Objective-C++) because the Command Line Tools' own copy is incomplete, and only the `sd-cli` target, because the web UI target runs a package install.

## Prompts

Seven prompts from our own work, seed 7, each model's default steps: a noodle-bar storefront, a vending machine, a street medic and the hero (pixel art on flat magenta), a wet asphalt ground (seamless), and two photographic title screens (the hero on a rooftop over the district, from the side and from behind). The hero and both title screens were run again on Klein and Qwen-Image with the Studio "Hero Illustration" (1024 x 1280) as a reference image.

## Time and memory

| Model | Per picture | Peak memory |
|---|---|---|
| FLUX.2 Klein 4B | about 58 s | 8.8-9.3 GB |
| FLUX.2 Klein 4B + reference | about 122 s | 11.3 GB |
| FLUX.2 Klein 9B | about 118 s | 10.1-11.1 GB |
| FLUX.2 Klein 9B + reference | about 245 s | 11.5 GB |
| Z-Image-Turbo | about 191 s | 9.8 GB |
| SDXL | about 119 s | about 17 GB (into swap) |
| Qwen-Image 2.1, 768 px | 762 s (about 36 s a step, 20 steps) | 5.4 GB |

Flash attention made no difference to Qwen-Image (36 s a step with it on, its default; 42 s off).

## What they drew

- **Title screens:** Klein with the reference is best. It puts the actual hero (tattered crimson cloak, sash, raised claw hand) on a rooftop over the district with the viaduct and the red moon. Z-Image-Turbo is good but stays at eye level. SDXL is weakest.
- **Hero:** only the reference keeps his details; from text alone every model draws a generic hooded figure.
- **Storefront, medic, vending machine:** Klein 9B draws the best of them, Klein 4B is close at half the time. Every sign is gibberish. No background comes out true magenta (pink to rose), so a cut-out needs a colour range, not one key colour.
- **Ground:** nothing usable. SDXL turns the asphalt into bricks, Klein draws photographic cracked mud, and the mflux models have no wrap-around mode.
- **Qwen-Image 2.1** (all ten done by 2026-11-16, 1024 px square or wide): dark throughout. The asphalt ground came out solid black, the storefront and the hero without a reference are murky shapes on magenta, and the two title screens without a reference are hard to read. The vending machine and the street medic are clean and readable. With the Studio hero as a reference it drew the best hero of the set (armour, hood, red trim), and the referenced title screens keep the figure, though still very dark. Each picture took 23-29 minutes: about 1,370 s and 9.2 GB peak from a prompt, 1,620-1,650 s and 15 GB with a reference.

## Verdict

FLUX.2 Klein 4B is the one to use for game art: Apache 2.0, about a minute a picture, and with a reference it keeps a character. Klein 9B and Qwen-Image 2.1 are for comparison only (non-commercial); Qwen-Image is also 20-25 times slower than Klein here and darker on our prompts, so it is not worth running again unless a commercial licence appears. All of them are in the `image-models` tool; the pictures made by the trial script were brought into ForgeHorde as jobs with the inputs that make them again (`bin/gallery-import.py`).

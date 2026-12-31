# Plug-ins

Effects the Video and Design editors can use, in open formats so they can come from anyone.

## ISF (`isf/`)

[ISF](https://isf.video) (Interactive Shader Format) is an open standard for image effects: one GLSL
fragment shader (`.fs`, plus an optional `.vs`) whose first comment is a JSON header naming its controls.
Thousands exist (VDMX, Resolume, MadMapper and Synesthesia read the same files), and an effect written
here works there too.

A pack is a folder under `isf/` holding `.fs` files and a `pack.json`:

```json
{ "name": "...", "author": "...", "licence": "...", "source": "https://...", "about": "..." }
```

Drop a folder of ISF files in with a `pack.json` and the editors list them (no restart).
An effect is one of three kinds, read from its inputs: a **filter** (`inputImage`: changes
what is under it), a **generator** (no picture input: makes its own) or a **transition**
(`startImage`, `endImage`, `progress`: from one picture to another). The Video editor offers
filters and generators as effect clips and transitions as transition clips; the Design editor
offers filters and generators, leaving out feedback effects (persistent buffers), which only
show anything after many frames. Effects with sound inputs (`audio`: 1024 samples
of waveform; `audioFFT`: 512 bins, -100 to -30 dB; left and right as two rows) are offered in the Video
editor, where they follow the whole film or one sound track (`js/fx/sound.js`).

Not every ISF file runs in a browser: some use desktop GLSL that WebGL 1 refuses (mixing
ints and floats, array constructors). `check.js` compiles and draws every effect in the
browser and draws a contact sheet; what does not compile goes in the pack's `browser.json`
under `"skip"` and is left out of the listing. Inputs the editors
show as controls: `float` (slider), `bool` (tick box), `long` (choice), `color` (colour), `point2D` (two
numbers). The `inputImage` input receives whatever lies under the effect: the clips below it in the
Video editor, the layers below it in the Design editor. Effects are drawn in the browser with the
interactive-shader-format renderer (MIT, `js/vendor/isf`).

Packs here:

- `forgehorde/`: written for ForgeHorde: Rain, Snow, Fog, Motion; Halftone (one ink, duotone or CMYK screens, round, line or square dots), Bloom (bright parts glow out: threshold, quarter-size blur, screen mix), Feedback (each frame over the last, zoomed, turned, shifted, colour-turned; persistent, so video only) and Reaction Diffusion (Gray-Scott in four float buffers, four steps a frame, seeded from the picture's edges and reseeded when time goes back; coral, spots, mazes, worms; video only). The renderer's `IMG_` macros split their arguments at commas: put a computed coordinate in a variable first.
- `vidvox/`: VIDVOX's whole ISF collection (MIT, unchanged): 207 filters, 52 generators,
  68 transitions; 34 listed in `browser.json` as not running in WebGL, 7 listen to the sound.

## Packs we do not bundle

Other collections can be installed locally by anyone who wants them, but are not shipped
here, because their licences do not allow it or are unknown:

| Collection | Why not bundled |
|---|---|
| grigM/ISF-shaders-collection (about 1,500) | no licence: no right to redistribute; mostly Shadertoy ports |
| Ethereios/ISF-shaders (41) | says CC0, but many are ports of Shadertoy work, whose authors' terms (often CC BY-NC-SA) still apply |
| nwhetsell/isf-shaders (29) | licence per shader; many use LYGIA (non-commercial); most need float buffers |
| sophiadigitalart/ShadersLibrary | AGPL-3.0 (copyleft) |
| editor.isf.video uploads | no licence stated per shader |

A local install is a folder under `isf/` like any other. `isf/install.py` makes one from a URL
(a GitHub repository, optionally `/tree/<branch>/<folder>`, a .zip or a single .fs file):

    .venv/bin/python plugins/isf/install.py https://github.com/<owner>/<repo> --name <pack>
    .venv/bin/python plugins/isf/install.py --list
    .venv/bin/python plugins/isf/install.py --remove <pack>

It keeps only ISF files (.fs with a JSON header, the .vs beside them, .png/.jpg pictures), and
records in `pack.json` the URL, the date and the licence: GitHub's licence for the repository,
else the first line of a LICENSE or COPYING file, else "none found: do not redistribute"
(`--licence` overrides it; say where you read it). `isf/.gitignore` keeps every folder except
the bundled packs out of the repository, so an installed pack is never redistributed (a new
bundled pack needs its own line there). After installing, run `check.js` and list what fails
in the pack's `browser.json` under `"skip"`. Archives inside archives (Ethereios ships one zip
per effect) are not opened.

## WAM instruments (`wam/`)

Web Audio Modules: synths compiled for the browser, played on notes tracks in the Audio
editor. None is bundled. `wam/catalogue.json` lists each one with its author, licence and
where it is published; `wam/install.py` downloads them into `wam/installed/` (not
committed, about 14 MB):

    .venv/bin/python plugins/wam/install.py            all of them
    .venv/bin/python plugins/wam/install.py obxd dexed  some

| Instrument | API | Licence | Notes |
|---|---|---|---|
| OB-Xd | WAM 1 | GPL-3.0 | 15 preset banks |
| Dexed | WAM 1 | GPL-3.0 | DX7 cartridges |
| webDX7 | WAM 1 | MIT (engine Apache-2.0) | DX7 cartridges |
| TAL-NoiseMaker | WAM 1 | GPL-2.0 | 4 preset banks |
| Yoshimi | WAM 1 | GPL-2.0 | about 700 instruments in 23 banks (one missing upstream) |
| Synth-101 | WAM 2 | MIT | settings instead of presets |
| Spectrum: Modal | WAM 2 | MIT | quiet with its default settings |

Each instrument runs in a frame the editor opens with `sandbox="allow-scripts"` and no
same-origin, served from `/wam/` (`server/forge/wam.py`) with a Content-Security-Policy
that only allows `/wam/`: the plug-in's code gets no cookie and cannot reach `/api`. The
frame (`wam/host/`) shows the presets or settings and a keyboard, and renders notes on
request in an OfflineAudioContext (stopping at every note, since WAM 1 synths take no
times and both kinds start only with the render). The editor keeps what comes back as
uploaded sounds: recorded keys for the track's sampler, or a render of the whole track as
its stem. The WAM 1 adapters (bank and patch handling) are in `wam/host/host.js`; a WAM 2
plug-in needs only an entry in the catalogue.

## pixelfx (`pixelfx/`)

[pixelfx](https://github.com/patch-gg/pixelfx) (MIT) is 244 pixel-art effects, each a small JavaScript
file: fire, explosions, water, lightning, magic, weather, pickups, critters and more. The Sprite editor
lists them under Effects, plays a preview and puts an effect's frames on a new layer or in a new sprite.
`install.py` downloads one pinned commit into `installed/` (not committed). The effects run in a
sandboxed frame (`host/`, served at `/pixelfx/`) and hand back pixels only.

## three.js (`three/`)

three.js 0.169.0 (MIT) for the 3D pages the GLB coder tool writes: `install.py` downloads the npm
package (checked against the registry's sha512) into `installed/`; the pages load it from
`/pages/lib/three/` inside their sandbox.

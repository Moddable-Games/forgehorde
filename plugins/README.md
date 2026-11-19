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
show anything after many frames. Effects with sound inputs (`audio`, `audioFFT`) are not offered yet.

Not every ISF file runs in a browser: some use desktop GLSL that WebGL 1 refuses (mixing
ints and floats, array constructors). `check.js` compiles and draws every effect in the
browser and draws a contact sheet; what does not compile goes in the pack's `browser.json`
under `"skip"` and is left out of the listing. Inputs the editors
show as controls: `float` (slider), `bool` (tick box), `long` (choice), `color` (colour), `point2D` (two
numbers). The `inputImage` input receives whatever lies under the effect: the clips below it in the
Video editor, the layers below it in the Design editor. Effects are drawn in the browser with the
interactive-shader-format renderer (MIT, `js/vendor/isf`).

Packs here:

- `forgehorde/`: Rain, Snow and Fog, written for ForgeHorde.
- `vidvox/`: VIDVOX's whole ISF collection (MIT, unchanged): 207 filters, 52 generators,
  68 transitions; 34 listed in `browser.json` as not running in WebGL, 7 need sound.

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

A local install is a folder under `isf/` like any other; keep its `pack.json` licence
honest, and keep such folders out of the repository.

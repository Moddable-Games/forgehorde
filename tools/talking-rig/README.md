# Talking rig

A Layers for animation (See-through) result rigged by Catchlight into a puppet that turns its
head, blinks and speaks. The Talking clip tool then makes clips of the rig speaking a voice
line. How a run works step by step is in `run.py`'s opening comment; faces without a human
mouth are explained in `lights.py`.

## Inputs

| Input | What it does |
|---|---|
| See-through result | Any picture from a Layers for animation run. The layered PSD beside it is rigged, and the picture it split is redrawn for the mouths. |
| Mouth | `auto`, `light` or `none` (below). |
| Speaking part | Optional. What speaks in place of a mouth, in words for Klein: "the LED grille on the mask", "the visor's light bar", "the beak". Left empty, Klein finds it. |
| Mouth sheet | Optional. A sheet from an earlier run, edited or as it was, used as it is: nothing is drawn. 1536 x 1024, three by three (closed, closed happy, closed sad / half open, half happy, half sad / ee, oh, ah), each mouth on a plain skin patch on white. |
| Model | FLUX.2 Klein 9B (non-commercial, about 4 minutes a mouth) or 4B (Apache 2.0, faster). |
| Seed | The first seed; mouths drawn again use other seeds. |

### Mouth choices

- **auto** (default): See-through's mouth layer says where the mouth is. A human mouth there
  gets nine drawn mouth shapes in Catchlight's mouth sheet. When no human mouth is found, the run
  takes the light route.
- **light**: for a face without a human mouth (a mask's grille, a visor, a speaker, a beak). The
  picture's own face is kept (marks, mask and eyes as drawn). Klein draws the speaking part half
  lit, fully lit and in a small round pattern, plus the eyes closed. Each drawing becomes an
  overlay over the face, shown by its own param, and the visemes set those params, so lip sync
  lights the face the way it would open a mouth. Anything See-through repainted (an LED mask) is
  put back from the source picture.
- **none**: the picture's own face, nothing drawn. Talking clip makes the face speak through
  motion only.

## catchlight-talk

A small Rust helper on Catchlight's official crates (`talk/`, pinned to `=0.6.0`), for what
`catchlight-cli` does not do. Build it once:

    cd tools/talking-rig/talk && cargo build --release

The binary is `talk/target/release/catchlight-talk` (`target/` is not committed).

| Command | What it does |
|---|---|
| `bake <voice.f32> <rate> <fps> [fitted\|formants]` | A mono voice (raw little-endian f32 samples) heard by Catchlight's own lip sync one frame at a time. Prints JSON `{fps, seconds, latency, frames, level, visemes: {name: [weight per frame]}}`. Weights trail the voice by `latency` seconds, so a clip shows them that much earlier. `fitted` (default) or `formants` picks the shape reader. |
| `write <in.clm> <clips.json> <out.clm>` | Adds the clips in `clips.json` (a list in the shape `catchlight-cli extension get <clm> catchlight.animations` prints) to the model's animations, replacing clips of the same name. `catchlight-cli extension set` refuses Catchlight's own keys, so this writes them through the official extension crate. |
| `parts <in.clm>` | Every node (id, name, kind, texture, z order, parent) as JSON, so a tool finds a part such as the face by name instead of guessing ids. |
| `light <in.clm> <spec.json> <out.clm>` | Adds speaking lights (below) and prints what it added. |
| `texture <in.clm> <tex id> <out>` | Saves one texture's stored image. |
| `mesh <in.clm> <node id>` | One part's mesh as JSON: vertices and UVs (flat `[x, y, ...]`), origin, its own transform and its parents' (innermost first), and its texture's size: enough to work out where a texture pixel lands on the picture. |

### The light spec

The shape `lights.py` writes (its param names; `round` is the third light):

```json
{
  "base": "<face node id>",
  "lights": [
    {"param": "speech_light_half", "name": "Speech light half", "image": "half.png"},
    {"param": "speech_light_full", "name": "Speech light full", "image": "full.png"},
    {"param": "eye_left_open", "name": "Eyes closed (picture)", "image": "eyes-closed.png", "keys": [[0, 1], [1, 0]]},
    {"image": "restored-mask.png"}
  ]
}
```

- Each light is a copy of its base part (the light's own `base`, else the spec's): the same mesh
  and deform bindings, so it turns and tilts with the head, drawn just above the base.
- `param`: a new param from 0 to 1 is made when the model has none of that name. Opacity follows
  it through `keys` (`[[param value, opacity], ...]`; default hidden at 0, shown at 1). A
  closed-eye picture follows the rig's own `eye_left_open` the other way round, as above.
- No `param`: always shown (a picture putting back what the layers lost).
- Visemes then set the light params (`catchlight-cli viseme set`), as `lights.py` does with its
  `STANDARD` table.

## Outputs

`rig.png` (a still of the rig), `mouth-sheet.png`, `mouth-check.jpg` and `rig.clm`, which opens in
the Catchlight editor. Edit the sheet and run again with it to skip the drawing.

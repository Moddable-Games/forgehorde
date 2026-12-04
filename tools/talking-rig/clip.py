"""A talking clip for a Catchlight rig: a voice's baked viseme weights (one value per viseme per
frame, from Catchlight's own lip sync fed the voice offline by `catchlight-talk bake`) laid out as a
`catchlight.animations` clip, with blinks and a slow head sway. The speech is then an ordinary
clip: editable in the Catchlight editor and rendered by catchlight-cli like any other.

A clip, as catchlight-cli prints it (catchlight-extension-animations 0.5.0):
    {"name", "timestep" (s per frame), "length" (frames), "lanes": [
        {"viseme" | "param" | "expression" | "control": <name>, "interpolation": "Linear",
         "keyframes": [{"frame", "value"}]}]}
`catchlight-talk write` (Rust, on the official crates in talk/; catchlight-cli refuses catchlight's
own extension keys) writes clips into a model. Build it once: cargo build --release in talk/.

    python3 clip.py <voice> <rig.clm> <out.clm> "<clip name>" [--cli catchlight-cli]
"""
import json
import math
import random
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TALK = HERE / "talk" / "target" / "release" / "catchlight-talk"


def bake(voice, fps=30, reader="fitted", rate=48000):
    """The voice (any file ffmpeg reads) as per-frame viseme weights: see catchlight-talk."""
    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp) / "voice.f32"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(voice), "-ac", "1", "-ar", str(rate),
                        "-f", "f32le", str(raw)], check=True)
        proc = subprocess.run([str(TALK), "bake", str(raw), str(rate), str(fps), reader],
                              capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit("Lip sync could not read the voice: " + proc.stderr.strip())
    return json.loads(proc.stdout)


def keys(values, eps=0.004):
    """Keyframes from one value per frame, as few as keep the curve: a frame is left out only
    while a straight line between the kept keys stays within eps of every frame it spans, so
    linear interpolation redraws the curve (slow ramps included) and the lane stays light to edit."""
    if not values:
        return []
    kept = [0]
    start = 0
    for end in range(2, len(values)):
        a, b = values[start], values[end]
        span = end - start
        if any(abs(a + (b - a) * (f - start) / span - values[f]) > eps for f in range(start + 1, end)):
            kept.append(end - 1)
            start = end - 1
    if kept[-1] != len(values) - 1:
        kept.append(len(values) - 1)
    return [{"frame": f, "value": round(values[f], 4)} for f in kept]


def blinks(length, fps, seed):
    """Eyes open (1) with a blink every 2-5 s: shut over 3 frames, open over 4."""
    rnd = random.Random(seed)
    out = [(0, 1.0)]
    t = rnd.uniform(1.0, 2.5)
    while t * fps + 8 < length:
        f = int(t * fps)
        out += [(f, 1.0), (f + 3, 0.0), (f + 7, 1.0)]
        t += rnd.uniform(2.0, 5.0)
    out.append((length - 1, 1.0))
    return [{"frame": f, "value": v} for f, v in out]


def sway(length, fps, amp, speeds, phase, every=5):
    """A slow sum of sines, keyed every `every` frames."""
    frames = list(range(0, length, every)) + [length - 1]
    return [{"frame": f, "value": round(sum(a * math.sin(f / fps * s + phase) for a, s in zip(amp, speeds)), 3)}
            for f in frames]


def ema(values, rate):
    """An exponential moving average: rate near 1 follows every syllable, near 0 only whether
    the voice is speaking at all."""
    out, v = [], 0.0
    for x in values:
        v += rate * (x - v)
        out.append(v)
    return out


def speech_motion(level, length):
    """Speech seen without a mouth (a mask, a visor, a grille), from the voice's loudness (0..1 a
    frame): the head dips a little on each syllable, the brows lift on stressed ones, and the body
    rises slightly while speaking. Added to the sway, so it moves the same way when still.
    Scales measured on a Catchlight 0.5.0 rig (2026-12-03): head_pitch 10 tilts the face
    visibly, eyebrow heights run -1..1, body_move_y 0..1."""
    talk = ema(level, 0.35)
    speaking = ema(level, 0.06)
    stress = [min(1.0, max(0.0, 2.5 * (t - s))) for t, s in zip(talk, speaking)]
    return {
        "head_pitch": [-8.0 * t for t in talk],
        "eyebrow_left_height": [stress_ for stress_ in stress],
        "eyebrow_right_height": [stress_ for stress_ in stress],
        "body_move_y": [0.6 * s for s in speaking],
    }


def build(baked, name, params, seed=7, tail=0.5, sway_head=True, visemes=True):
    """The clip. `baked`: catchlight-talk bake's result. Viseme keys move earlier by the lip
    sync's latency, so the mouth keeps time with the voice as heard. Param lanes only for params
    the rig has; with sway_head off only the eyes blink. A rig without visemes (no human mouth)
    speaks through motion instead (speech_motion)."""
    fps = baked["fps"]
    shift = round(baked["latency"] * fps)
    length = int(math.ceil((baked["seconds"] + tail) * fps))
    lanes = []
    if visemes:
        for vname, values in baked["visemes"].items():
            values = (values[shift:] + [0.0] * length)[:length]
            if max(values) > 0.01:
                lanes.append({"viseme": vname, "interpolation": "Linear", "keyframes": keys(values)})
    motion = {
        "eye_left_open": blinks(length, fps, seed),
        "eye_right_open": blinks(length, fps, seed),
        "head_yaw": sway(length, fps, (5, 1.5), (0.37, 1.1), 0),
        "head_pitch": sway(length, fps, (2.5,), (0.29,), 1),
        "head_roll": sway(length, fps, (1.5,), (0.23,), 2),
        "body_yaw": sway(length, fps, (1.2,), (0.31,), 0),
    }
    if not sway_head:
        motion = {k: v for k, v in motion.items() if k.startswith("eye_")}
    if not visemes:
        level = (baked["level"][shift:] + [0.0] * length)[:length]
        for pid, extra in speech_motion(level, length).items():
            base = [0.0] * length
            for a, b in zip(motion.get(pid, []), motion.get(pid, [])[1:]):   # the sway, frame by frame
                for f in range(a["frame"], b["frame"] + 1):
                    base[f] = a["value"] + (b["value"] - a["value"]) * (f - a["frame"]) / max(1, b["frame"] - a["frame"])
            motion[pid] = keys([round(x + y, 4) for x, y in zip(base, extra)], eps=0.02)
    for pid, k in motion.items():
        if pid in params:
            lanes.append({"param": pid, "interpolation": "Linear", "keyframes": k})
    return {"name": name, "timestep": 1 / fps, "length": length, "lanes": lanes}


def rig_visemes(rig, cli):
    """The visemes the rig names (none for a rig made without a mouth sheet)."""
    proc = subprocess.run([str(cli), "viseme", "list", str(rig)], capture_output=True, text=True, check=True)
    return [v.get("name", v) if isinstance(v, dict) else v for v in json.loads(proc.stdout).get("visemes", [])]


def rig_params(rig, cli):
    """The params the rig's drawing responds to: every param a binding reads (`storage` lists
    them without decoding a texture)."""
    proc = subprocess.run([cli, "storage", str(rig)], capture_output=True, text=True, check=True)
    return {p for b in json.loads(proc.stdout).get("bindings", []) for p in b.get("params", [])}


def write(rig, out, clips):
    """`rig` with these clips added (a clip of the same name replaced), saved as `out`."""
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(clips, f)
    proc = subprocess.run([str(TALK), "write", str(rig), f.name, str(out)], capture_output=True, text=True)
    Path(f.name).unlink()
    if proc.returncode != 0:
        raise SystemExit("Catchlight refused the clip: " + (proc.stderr or proc.stdout).strip())
    return proc.stdout.strip()


if __name__ == "__main__":
    args = sys.argv[1:]
    cli = "catchlight-cli"
    if "--cli" in args:
        i = args.index("--cli")
        cli = args[i + 1]
        del args[i:i + 2]
    voice, rig, out, name = args
    clip = build(bake(voice), name, rig_params(rig, cli))
    print(write(rig, out, [clip]))
    print(f"{name}: {clip['length']} frames, {len(clip['lanes'])} lanes")

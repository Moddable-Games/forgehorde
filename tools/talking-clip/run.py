"""Talking clip: a Talking rig (Catchlight .clm) speaking a voice, as an editable clip and a video.

1. The bake: Catchlight's own lip sync (catchlight-extension-expressions, the same reader the
   player runs live) hears the voice offline, one video frame at a time, and gives each mouth
   shape (viseme) a weight per frame (talking-rig/talk, `catchlight-talk bake`).
2. The clip: those weights become viseme lanes of a `catchlight.animations` clip, moved earlier
   by the lip sync's latency, with blink lanes and a slow head and body sway (talking-rig/clip.py);
   written into a copy of the rig (`catchlight-talk write`). It is an ordinary clip: it opens in
   the Catchlight editor, and any key can be moved or deleted there.
   A rig with no mouth shapes (a mask, a visor) speaks through motion instead: the head dips on
   syllables, the brows lift on stressed ones, the body rises while speaking (clip.speech_motion).
3. The video: catchlight-cli renders the clip (`render --animation`), framed on the character's
   bounds, and ffmpeg lays the voice under it.

Run again on this result's rig to add another line: an earlier Talking clip's talking.clm is
used before the plain rig, so its clips are kept.
Reads {"inputs", "outdir"} on stdin (docs/PLUGINS.md); prints {files, data}.
"""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CLI = ROOT / ".cache" / "envs" / "catchlight-cli-0.6" / "bin" / "catchlight-cli"

_spec = importlib.util.spec_from_file_location("talking_clip_lanes", HERE.parent / "talking-rig" / "clip.py")
clip = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(clip)


def say(msg):
    print(msg, file=sys.stderr, flush=True)


def find_rig(path):
    """The rig beside any file of a Talking rig or Talking clip result."""
    folder = Path(path).resolve().parent
    for name in ("talking.clm", "rig.clm"):
        if (folder / name).exists():
            return folder / name
    raise SystemExit("Pick a picture from a Talking rig (or Talking clip) result: its rig.clm is the one that speaks.")


def framing(model, height, pad=0.05):
    """catchlight-cli's --rect and --scale for the character's bounds with a margin, at `height`
    pixels tall and an even width (video encoders need even sizes)."""
    proc = subprocess.run([str(CLI), "bounds", str(model)], capture_output=True, text=True, check=True)
    (x0, y0), (x1, y1) = json.loads(proc.stdout)["overall"].values()
    w, h = (x1 - x0) * (1 + 2 * pad), (y1 - y0) * (1 + 2 * pad)
    scale = height / h
    px_w = int(round(w * scale / 2)) * 2
    w = px_w / scale
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return f"{cx - w / 2:.3f},{cy - h / 2:.3f},{w:.3f},{h:.3f}", f"{scale:.6f}"


def preview(video, out, n=6):
    """n frames across the video, side by side."""
    frames = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0",
         "-show_entries", "stream=nb_read_packets", "-of", "json", str(video)],
        capture_output=True, text=True, check=True).stdout)["streams"][0]["nb_read_packets"]
    picks = "+".join(f"eq(n\\,{int(i * (int(frames) - 1) / (n - 1))})" for i in range(n))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vf",
                    f"select='{picks}',scale=-2:320,tile={n}x1", "-frames:v", "1", str(out)], check=True)


def main():
    job = json.loads(sys.stdin.read())
    inputs, outdir = job["inputs"], Path(job["outdir"])
    outdir.mkdir(parents=True, exist_ok=True)
    for need, how in ((CLI, "cargo install catchlight-cli --version 0.6.0 --locked --root .cache/envs/catchlight-cli-0.6"),
                      (clip.TALK, "cargo build --release in tools/talking-rig/talk")):
        if not need.exists():
            raise SystemExit(f"{need.name} is not built yet: {how}")
    rig = find_rig(inputs["rig"])
    name = (inputs.get("name") or "Speech").strip() or "Speech"
    reader = inputs.get("reader", "fitted")
    transparent = inputs.get("background") == "transparent"
    height = int(inputs.get("height", 840)) // 2 * 2

    say(f"Hearing the voice ({reader} mouth reading)...")
    baked = clip.bake(inputs["voice"], fps=30, reader=reader)
    mouth = bool(clip.rig_visemes(rig, CLI))
    if not mouth:
        say("This rig has no mouth shapes (a face without a human mouth): it speaks through head, brow and body motion.")
    lanes = clip.build(baked, name, clip.rig_params(rig, CLI), seed=int(inputs.get("seed", 7)),
                       sway_head=inputs.get("motion", "sway") == "sway", visemes=mouth)
    (outdir / "clip.json").write_text(json.dumps(lanes, indent=1))
    model = outdir / "talking.clm"
    say(clip.write(rig, model, [lanes]) + f" ({lanes['length']} frames, {len(lanes['lanes'])} lanes)")

    say("Rendering with catchlight-cli...")
    rect, scale = framing(model, height)
    ext = "webm" if transparent else "mp4"
    silent = outdir / f"silent.{ext}"
    proc = subprocess.run([str(CLI), "render", str(model), "--rect", rect, "--scale", scale,
                           "--background", "transparent" if transparent else "white",
                           "--animation", name, "-o", str(silent)], capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit("catchlight-cli could not render the clip: " + (proc.stderr or proc.stdout).strip()[-400:])
    video = outdir / f"talking.{ext}"
    audio = ["-c:a", "libopus", "-b:a", "128k"] if transparent else ["-c:a", "aac", "-b:a", "160k"]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(silent), "-i", str(inputs["voice"]),
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy", *audio, str(video)], check=True)
    silent.unlink()
    preview(video, outdir / "preview.jpg")

    used = sorted(k for k, v in baked["visemes"].items() if max(v) > 0.01) if mouth else []
    say(f"{video.name}: {baked['seconds']:.1f} s of voice, " + (f"mouth shapes {', '.join(used)}" if mouth else "spoken through motion"))
    print(json.dumps({"files": [video.name, "preview.jpg", "talking.clm", "clip.json"],
                      "data": {"clip": name, "rig": rig.name, "seconds": round(baked["seconds"], 2),
                               "frames": lanes["length"], "fps": 30, "lanes": len(lanes["lanes"]),
                               "speech": "mouth" if mouth else "motion", "visemes": used, "reader": reader, "latency_s": round(baked["latency"], 3),
                               "renderer": "catchlight-cli 0.6.0 (MIT or Apache 2.0)"}}))


if __name__ == "__main__":
    main()

"""Music: a description (and optional lyrics) in, a song out, with ACE-Step 1.5
(MIT; code and weights) or Stable Audio 3 Medium (Stability AI Community Licence;
sa3.py). Reads {"inputs", "outdir"} on stdin (see docs/PLUGINS.md).

Modes: make (text to music), vary (a new take on a source sound: ACE-Step's cover
task, Stable Audio 3's audio-to-audio), repaint (one stretch of the source made
again, the rest kept) and extend (the source carried on to a new length: a repaint
past its end). Lyrics, tempo and the planner are ACE-Step's only.

ACE-Step is outside code: this script starts its own copy of itself inside the
engine sandbox (tools/image-models/engine.sb: no network, writes only in a
temporary folder), running ACE-Step's Python API from its own environment
(~/.local/share/forge/ace-step/venv, source at a pinned commit in .../src).
Weights are the Hugging Face snapshot of ACE-Step/Ace-Step1.5 (2B turbo DiT,
1.7B planner LM, embedding model, VAE). ACE-Step rewrites the model code in
its checkpoint folder to match its source on every load, which the sandbox
refuses (first run, 2026-11-16), so before each run we mirror the snapshot as
links in .../ace-step/checkpoints with the pinned source's model code copied
in as real files; ACE-Step then finds nothing to rewrite.
On this Mac the planner runs on MLX, the rest on MPS.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOME = Path.home()
ACE = Path(os.environ.get("FORGE_ACE_DIR", HOME / ".local/share/forge/ace-step"))
SANDBOX = HERE.parent / "image-models" / "engine.sb"
HUB = HOME / ".cache/huggingface/hub"


def say(line):
    print(line, file=sys.stderr, flush=True)


def engine(spec_path, work):
    """Inside the sandbox, in ACE-Step's environment: generate and write the audio into work."""
    spec = json.loads(Path(spec_path).read_text())
    from acestep.handler import AceStepHandler
    from acestep.llm_inference import LLMHandler
    from acestep.inference import GenerationParams, GenerationConfig, generate_music
    started = time.time()
    dit, llm = AceStepHandler(), LLMHandler()
    msg, ok = dit.initialize_service(project_root=str(ACE / "src"), config_path="acestep-v15-turbo", device="mps",
                                     # ACE-Step's Mac profile keeps the PyTorch music model on the GPU and adds an MLX
                                     # copy beside the MLX planner and VAE: 9 + 10 GB, past the 18 GB the GPU may use
                                     # (2026-11-16), and it overrides offload. One copy only: the PyTorch one.
                                     use_mlx_dit=False)
    if not ok:
        raise SystemExit(f"music model did not load: {msg}")
    if spec["planner"]:
        msg, ok = llm.initialize(checkpoint_dir=os.environ["ACESTEP_CHECKPOINTS_DIR"],
                                 lm_model_path="acestep-5Hz-lm-1.7B", backend="mlx", device="mps")
        if not ok:
            raise SystemExit(f"planner did not load: {msg}")
    say(f"models loaded in {time.time() - started:.0f} s")
    task = {}
    if spec["mode"] == "vary":
        # cover: 1.0 keeps the source's structure closely, 0.1 is a loose take
        task = {"task_type": "cover", "src_audio": spec["source"], "audio_cover_strength": round(1 - spec["strength"], 2)}
    elif spec["mode"] in ("repaint", "extend"):
        task = {"task_type": "repaint", "src_audio": spec["source"], "repainting_start": spec["start"],
                "repainting_end": spec["end"], "chunk_mask_mode": "explicit"}
    params = GenerationParams(caption=spec["caption"], lyrics=spec["lyrics"] or "[Instrumental]",
                              duration=spec["seconds"], bpm=spec["bpm"] or None, seed=spec["seed"],
                              instrumental=not spec["lyrics"], thinking=spec["planner"], **task)
    config = GenerationConfig(batch_size=1, audio_format="wav", seeds=[spec["seed"]], use_random_seed=False)
    result = generate_music(dit, llm, params, config, save_dir=str(work))
    if not result.success:
        raise SystemExit(f"generation failed: {result.error}")
    audio = result.audios[0]
    chosen = audio.get("params") or {}   # what the planner settled on ("key" on the audio is a run id)
    print(json.dumps({"path": audio["path"], "key": chosen.get("keyscale") or None, "bpm": chosen.get("bpm"),
                      "time": chosen.get("timesignature") or None}))


# checkpoint folder -> ACE-Step source folder of its model code (acestep/model_downloader.py)
MODEL_CODE = {"acestep-v15-turbo": "turbo"}


def checkpoints(snapshot):
    """The snapshot as links, plus the source's model code as real files."""
    root = ACE / "checkpoints"
    for src in Path(snapshot).rglob("*"):
        dst = root / src.relative_to(snapshot)
        if src.is_dir():
            dst.mkdir(parents=True, exist_ok=True)
        elif not dst.exists() and not dst.is_symlink():
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.symlink_to(src.resolve())
    for folder, variant in MODEL_CODE.items():
        for code in (ACE / "src/acestep/models" / variant).glob("*.py"):
            if code.name == "__init__.py":
                continue
            dst = root / folder / code.name
            if dst.is_symlink() or not dst.exists() or dst.read_bytes() != code.read_bytes():
                dst.unlink(missing_ok=True)
                shutil.copy2(code, dst)
    return root


def source_into(work, inputs, spec):
    """Copy the source sound into the job's folder (the sandbox cannot read the projects folder) and
    work out the stretch a repaint or extend makes again."""
    if spec["mode"] == "make":
        return
    if not inputs.get("source"):
        raise SystemExit("this mode needs a source sound")
    src = work / ("source" + Path(inputs["source"]).suffix.lower())
    shutil.copy(inputs["source"], src)
    spec["source"] = str(src)
    had = sa3.length(src)
    if spec["mode"] == "extend":
        if spec["seconds"] <= had + 1:
            raise SystemExit(f"Extend: the new length must be longer than the source ({had:.0f} s)")
        spec["start"], spec["end"] = had, spec["seconds"]
    elif spec["mode"] == "repaint":
        spec["start"] = float(inputs.get("start", 0))
        spec["end"] = float(inputs.get("end") or 0) or had
        if not 0 <= spec["start"] < spec["end"] <= had + 0.01:
            raise SystemExit(f"Repaint: start and end must lie inside the source (0 to {had:.0f} s)")
        spec["seconds"] = round(had, 2)
    else:
        spec["seconds"] = round(had, 2)


def main():
    job = json.loads(sys.stdin.read())
    inputs, outdir = job["inputs"], Path(job["outdir"])
    spec = {"caption": inputs["prompt"], "lyrics": inputs.get("lyrics", "").strip(),
            "seconds": float(inputs.get("seconds", 30)), "bpm": int(inputs.get("bpm") or 0),
            "seed": int(inputs.get("seed", 7)), "planner": inputs.get("planner", "on") == "on",
            "mode": inputs.get("mode", "make"), "strength": float(inputs.get("strength", 0.5))}
    engine_name = inputs.get("engine", "ace-step")
    if spec["mode"] != "make":
        spec["planner"] = False   # ACE-Step skips its planner for source tasks anyway
    work = Path(tempfile.mkdtemp(prefix="forge-music-"))
    try:
        source_into(work, inputs, spec)
        name = f"song-{spec['seed']}.wav" if spec["mode"] == "make" else f"{spec['mode']}-{spec['seed']}.wav"
        if engine_name == "stable-audio-3":
            if spec["lyrics"]:
                say("Stable Audio 3 makes no vocals from lyrics: the lyrics are left out")
                spec["lyrics"] = ""
            took, peak_gb, _ = sa3.run(spec, work, SANDBOX)
            shutil.move(work / "out.wav", outdir / name)
            answer, model, licence = {}, "Stable Audio 3 Medium", "Stability AI Community Licence"
        else:
            took, peak_gb, answer = ace(spec, work, outdir / name)
            model, licence = "ACE-Step 1.5 turbo", "MIT"
    finally:
        shutil.rmtree(work, ignore_errors=True)
    say(f"done in {took} s, peak {peak_gb} GB")
    data = {"model": model, "model_licence": licence, "mode": spec["mode"], "seconds_of_audio": spec["seconds"],
            "images": [{"file": name, "seed": spec["seed"], "seconds": took, "peak_gb": peak_gb}]}
    if spec["mode"] in ("repaint", "extend"):
        data["made_again"] = [round(spec["start"], 2), round(spec["end"], 2)]
    if engine_name != "stable-audio-3":
        data.update({"key": answer.get("key"), "bpm": answer.get("bpm"), "time_signature": answer.get("time"),
                     "planner": spec["planner"]})
    print(json.dumps({"files": [name], "data": data}))


def ace(spec, work, out):
    """ACE-Step inside the sandbox; returns (seconds taken, peak GB, what the planner chose)."""
    if spec["seconds"] > 240:
        raise SystemExit("ACE-Step makes at most 240 s here")
    snap = sorted(glob.glob(str(HUB / "models--ACE-Step--Ace-Step1.5/snapshots/*")))
    if not snap:
        raise SystemExit("not downloaded: ACE-Step/Ace-Step1.5")
    (work / "spec.json").write_text(json.dumps(spec))
    shutil.copy(__file__, work / "engine.py")   # the sandbox cannot read the projects folder
    say(f"ACE-Step 1.5 turbo, {spec['mode']}: {spec['seconds']:.0f} s, "
        f"{'with lyrics' if spec['lyrics'] else 'instrumental'}, planner {'on' if spec['planner'] else 'off'}, seed {spec['seed']}")
    started = time.time()
    env = {**os.environ, "HF_HUB_OFFLINE": "1", "ACESTEP_CHECKPOINTS_DIR": str(checkpoints(snap[-1])),
           "HOME": str(HOME), "TMPDIR": str(work), "PYTORCH_ENABLE_MPS_FALLBACK": "1"}
    proc = subprocess.Popen(["/usr/bin/time", "-l", "sandbox-exec", "-f", str(SANDBOX), "-D", f"WORK={work}",
                             "-D", f"HOME={HOME}", str(ACE / "venv/bin/python"), "-I", str(work / "engine.py"),
                             "--engine", str(work / "spec.json"), str(work)],
                            cwd=work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
    tail, answer = [], None
    for line in proc.stdout:
        line = line.rstrip()
        tail = (tail + [line])[-60:]
        if line.startswith("{\"path\""):
            answer = json.loads(line)
            continue
        shown = line.split("\r")[-1].strip()
        if shown and not re.match(r"^\s*\d+\s+[a-z ]+$", shown):
            say(shown[-300:])
    proc.wait()
    if proc.returncode != 0 or not answer:
        raise SystemExit(f"ACE-Step stopped with exit code {proc.returncode}")
    peak = re.search(r"(\d+)\s+peak memory footprint", "\n".join(tail))
    shutil.move(answer["path"], out)
    return round(time.time() - started, 1), (round(int(peak.group(1)) / 1e9, 1) if peak else None), answer


if len(sys.argv) > 1 and sys.argv[1] == "--engine":
    engine(sys.argv[2], Path(sys.argv[3]))
else:
    sys.path.insert(0, str(HERE))   # run with -I: the tool folder is not on the path
    import sa3
    main()

"""Paths and settings for one ForgeHorde install.

Everything is read from `forge.json` at the project root when present (copy
`forge.example.json`), so a server install can point at its own models,
runtimes and data folder without code changes.
"""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SETTINGS_FILE = ROOT / "forge.json"

DEFAULTS = {
    # Bind address. Keep 127.0.0.1 until ForgeHorde sits behind HTTPS on a server.
    "host": "127.0.0.1",
    "port": 8765,
    # Where conversations, outputs, the audit log and key hashes live.
    "data_dir": str(ROOT / "data"),
    # The browser UI on this machine gets an owner session without a key.
    # Turn off on any shared or remote install.
    "ui_owner_on_localhost": True,
    "ollama_url": "http://127.0.0.1:11434",
    # MLX models (Hugging Face repo ids) offered beside the Ollama ones.
    "mlx_models": ["mlx-community/Qwen3.5-9B-4bit"],
    "mlx_keep_alive_s": 300,              # unload the MLX model after this many idle seconds (0 = keep)
    # colibri: big mixture-of-experts models streamed from disk (backends/colibri.py).
    "colibri_dir": "~/.local/share/forge/colibri",   # src/ (engine checkout) and models/<name>/
    "colibri_ram_gb": 8,                  # memory budget handed to coli serve --ram
    "colibri_keep_alive_s": 300,          # stop the colibri server after this many idle seconds
    "colibri_python": None,               # interpreter for the coli launcher (default: system python3)
    # Folders the Gallery can save files into (name: root); a save picks a folder inside one.
    "save_places": {"Web projects": "/Applications/MAMP/htdocs", "Desktop": "~/Desktop",
                    "Downloads": "~/Downloads", "Documents": "~/Documents"},
    # Python interpreters tools can ask for by name (tool.json "runtime").
    "runtimes": {
        "forge": str(ROOT / ".venv" / "bin" / "python"),
        "audio": os.path.expanduser("/Applications/MAMP/htdocs/rpgjs/tools/audio/.venv/bin/python"),
        "mflux": os.path.expanduser("~/.local/share/forge/mflux-venv/bin/python"),   # image-models (has Pillow)
        "music": os.path.expanduser("~/.local/share/forge/music-venv/bin/python"),   # stem-split (Demucs), audio-notes (Basic Pitch)
        "moss": str(ROOT / ".cache" / "envs" / "moss-nano" / "bin" / "python"),          # voice-clone (MOSS-TTS-Nano, torch 2.7)
        "moss-sfx": str(ROOT / ".cache" / "envs" / "moss-sfx" / "bin" / "python"),        # ambience-beds' MOSS-SoundEffect (called from its run.py, torch 2.9)
        "triposr": str(ROOT / ".cache" / "envs" / "triposr" / "bin" / "python"),         # turn-object (TripoSR, torch CPU)
        "talkinghead": str(ROOT / ".cache" / "envs" / "talkinghead" / "bin" / "python"),  # talking-head (Ampixa, Core ML)
        "see-through": str(ROOT / ".cache" / "envs" / "see-through" / "bin" / "python"),  # see-through (layer split, MPS patch)
        "mlx-audio": str(ROOT / ".cache" / "envs" / "mlx-audio" / "bin" / "python"),      # expressive-speech (mlx-audio)
    },
    # Folders scanned for tools (each sub-folder with a tool.json).
    "tool_dirs": [str(ROOT / "tools")],
}


def load():
    """Defaults, then forge.json, then FORGE_DATA_DIR / FORGE_PORT from the
    environment (a second copy beside a running one, e.g. to preview changes)."""
    settings = dict(DEFAULTS)
    if SETTINGS_FILE.exists():
        settings.update(json.loads(SETTINGS_FILE.read_text()))
    if os.environ.get("FORGE_DATA_DIR"):
        settings["data_dir"] = os.environ["FORGE_DATA_DIR"]
    if os.environ.get("FORGE_PORT"):
        settings["port"] = int(os.environ["FORGE_PORT"])
    return settings


SETTINGS = load()
DATA = Path(SETTINGS["data_dir"])
for sub in ("conversations", "outputs", "jobs", "bench-runs"):
    (DATA / sub).mkdir(parents=True, exist_ok=True)
CATALOG = ROOT / "catalog"
VERSION = (ROOT / "version.txt").read_text().strip() if (ROOT / "version.txt").exists() else "0.0.0"

"""A Three.js page that builds a 3D model, written by a local model through Ollama.
Reads {"inputs", "outdir"} on stdin (docs/PLUGINS.md); prints {files, data}.

The system prompt and sampling settings are the model card's. The page the model writes
loads three.js from a CDN: those links are pointed at /pages/lib/three/ (three.js 0.169.0,
plugins/three/install.py), so the page runs offline. The page is model-made code: the
Gallery shows it in a sandboxed frame (server/forge/pages.py), never in ForgeHorde's origin.
"""
import base64
import io
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

OLLAMA = "http://127.0.0.1:11434"
MODEL = "hf.co/ccore/Qwen3.5-4B-GLB-3D-Coder:Q8_0"
SYSTEM = ("Create game assets for the Godot editor, which uses GLB files. Create whatever the user requests as a "
          "good-quality low-poly asset using only Three.js in one complete standalone HTML file. The HTML must show "
          "the asset and include an Export GLB button that downloads a working GLB. If the requested asset needs "
          "animation, add it and include the animation in the exported GLB; otherwise make it static.")
OPTIONS = {"temperature": 0.8, "top_k": 40, "top_p": 0.95, "min_p": 0.0, "repeat_penalty": 1.0,
           "num_predict": 24000, "num_ctx": 65536}
# Good runs write 25-35 KB of thinking and as much page (about 18,000 tokens in all). Past the cap,
# or once the stream starts repeating itself, the model is looping: stop instead of running for hours.
LOOP_WINDOW = 400     # characters at the end of the stream that, seen twice before, mean a loop


def looping(text):
    """True when the last LOOP_WINDOW characters already appear twice earlier in the stream."""
    if len(text) < LOOP_WINDOW * 4:
        return False
    tail = text[-LOOP_WINDOW:]
    return text.count(tail, 0, len(text) - LOOP_WINDOW) >= 2
LOCAL = "/pages/lib/three/"
# CDN spellings of three.js the model may use -> the local copy (build/, examples/jsm/)
CDN = [
    (re.compile(r"https://(?:cdn\.jsdelivr\.net/npm|unpkg\.com)/three(?:@[\w.\-]+)?/"), LOCAL),
    (re.compile(r"https://esm\.sh/three(?:@[\w.\-]+)?/examples/jsm/"), LOCAL + "examples/jsm/"),
    (re.compile(r"https://esm\.sh/three(?:@[\w.\-]+)?(?=[\"'])"), LOCAL + "build/three.module.js"),
]


def say(line):
    print(line, file=sys.stderr, flush=True)


def page_from(answer):
    """The HTML document in the answer: a fenced block, else the raw document."""
    fenced = re.findall(r"```(?:html)?\s*\n(.*?)```", answer, re.S | re.I)
    for block in sorted(fenced, key=len, reverse=True):
        if "<html" in block.lower() or "<!doctype" in block.lower():
            return block.strip()
    m = re.search(r"(<!doctype html.*?</html>|<html.*?</html>)", answer, re.S | re.I)
    return m.group(1).strip() if m else None


def localise(html):
    """Point three.js CDN links at the local copy; returns (html, how many changed)."""
    n = 0
    for pattern, to in CDN:
        html, k = pattern.subn(to, html)
        n += k
    return html, n


def picture(path):
    from PIL import Image
    im = Image.open(path).convert("RGBA")
    seen = Image.new("RGBA", im.size, (128, 128, 128, 255))
    seen.alpha_composite(im)
    seen = seen.convert("RGB")
    seen.thumbnail((1024, 1024), Image.LANCZOS)
    buf = io.BytesIO()
    seen.save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode()


def main():
    job = json.loads(sys.stdin.read())
    i, outdir = job["inputs"], Path(job["outdir"])
    prompt = i["prompt"].strip()
    user = {"role": "user", "content": prompt}
    if i.get("image"):
        user["images"] = [picture(i["image"])]
        user["content"] = prompt + "\n\nFollow the reference picture's shapes, proportions and colours."
    think = i.get("think", "on") == "on"
    body = {"model": MODEL, "stream": True, "think": think, "options": OPTIONS, "keep_alive": 0,
            "messages": [{"role": "system", "content": SYSTEM}, user]}
    say(f"asking {MODEL} ({'thinking first' if think else 'no thinking'}); a detailed prop takes 10-15 minutes")
    started, thought, wrote, stats, last, stopped = time.time(), [], [], {}, 0, None
    req = urllib.request.Request(OLLAMA + "/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=7200) as r:
        for line in r:
            d = json.loads(line)
            m = d.get("message", {})
            thought.append(m.get("thinking", ""))
            wrote.append(m.get("content", ""))
            n = sum(map(len, thought)) + sum(map(len, wrote))
            if n - last > 4000:
                last = n
                say(f"{round(time.time() - started)} s: {sum(map(len, thought))} characters of thinking, "
                    f"{sum(map(len, wrote))} of page")
            if d.get("done"):
                stats = d
            if n - last == 0 and looping("".join(thought) + "".join(wrote)):
                stopped = "the answer started repeating itself"
                break
    answer = "".join(wrote)
    if stopped or stats.get("done_reason") == "length":
        stopped = stopped or "it reached the length cap (num_predict) without finishing"
        (outdir / "answer.md").write_text(answer)
        if think:
            (outdir / "thinking.txt").write_text("".join(thought))
        raise SystemExit(f"Stopped after {round(time.time() - started)} s: {stopped}. Try again with thinking off, "
                         "a shorter description or no reference picture (partial answer kept in answer.md)")
    files = []
    if think:
        (outdir / "thinking.txt").write_text("".join(thought))
        files.append("thinking.txt")
    (outdir / "answer.md").write_text(answer)
    files.append("answer.md")
    html = page_from(answer)
    if not html:
        raise SystemExit("The model's answer holds no HTML page (see answer.md)")
    html, changed = localise(html)
    (outdir / "scene.html").write_text(html)
    files.insert(0, "scene.html")
    external = sorted(set(re.findall(r"https?://[^\s\"'<>)]+", html)))
    tokens = stats.get("eval_count", 0)
    tps = tokens / max(stats.get("eval_duration", 1) / 1e9, 1e-9)
    data = {"model": "GLB 3D Coder 4B", "seconds": round(time.time() - started, 1), "tokens": tokens,
            "tokens_per_s": round(tps, 1), "thinking": think, "cdn_links_made_local": changed,
            "export_button": bool(re.search(r"GLTFExporter", html)), "reference": bool(i.get("image"))}
    if external:
        data["external_links"] = external[:20]   # blocked in the sandbox: the page may not load fully
        say(f"warning: the page still names {len(external)} outside address(es); the sandbox blocks them")
    print(json.dumps({"files": files, "data": data}))


if __name__ == "__main__":
    main()

"""Look at an image with a local vision model through Ollama. Reads
{"inputs", "outdir"} on stdin (see docs/PLUGINS.md); prints {files, data}.
The model is unloaded when the answer is in, so the next heavy job has the
memory back."""
import base64
import io
import json
import sys
import time
import urllib.request
from pathlib import Path

from PIL import Image

OLLAMA = "http://127.0.0.1:11434"
MODELS = ("qwen3.5:9b", "qwen3.5:4b", "qwen2.5vl:7b")   # first = default (2026-12-04 comparison, forgehorde #49)
LONG_SIDE = 1024
PROMPTS = {
    "caption": ("Describe this game art in two or three plain sentences for a searchable library: what the object is, "
                "its style, main colours and any lettering. Then give 5 to 10 comma-separated search tags on a line "
                "starting with 'Tags:'."),
    "check": ("This image was generated from the prompt below. List what the prompt asks for that the image shows, "
              "then what it asks for that is missing or wrong, then anything in the image the prompt did not ask for "
              "(text, frames, watermarks, extra objects). End with one line: 'Verdict: matches', 'Verdict: close' or "
              "'Verdict: off'.\n\nPrompt: {text}"),
    "ask": "{text}",
}


def say(line):
    print(line, file=sys.stderr, flush=True)


def call(path, body):
    req = urllib.request.Request(OLLAMA + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.loads(r.read())


def untangle(answer):
    """qwen2.5vl can loop on a tag list, repeating the same block until it runs out of tokens
    (250+ tags for 20 real ones): a comma list keeps each tag once, in order."""
    if "\n" in answer.strip() or answer.count(",") < 20:
        return answer
    seen, tags = set(), []
    for t in (x.strip() for x in answer.split(",")):
        if t and t.lower() not in seen:
            seen.add(t.lower())
            tags.append(t)
    return ", ".join(tags)


def main():
    job = json.loads(sys.stdin.read())
    i, outdir = job["inputs"], Path(job["outdir"])
    task, text = i.get("task", "caption"), (i.get("text") or "").strip()
    model = i.get("model") if i.get("model") in MODELS else MODELS[0]
    if task in ("check", "ask") and not text:
        raise SystemExit("Check needs the prompt and Ask needs a question in the text field")
    source = Image.open(i["image"]).convert("RGBA")
    seen = Image.new("RGBA", source.size, (128, 128, 128, 255))
    seen.alpha_composite(source)
    seen = seen.convert("RGB")
    seen.thumbnail((LONG_SIDE, LONG_SIDE), Image.LANCZOS)
    buf = io.BytesIO()
    seen.save(buf, "PNG")
    say(f"{source.width} x {source.height} image, shown at {seen.width} x {seen.height}; asking {model}")
    started = time.time()
    try:
        body = {"model": model, "stream": False, "options": {"temperature": 0.2, "num_predict": 600, "repeat_penalty": 1.15},
                "messages": [{"role": "user", "content": PROMPTS[task].format(text=text),
                              "images": [base64.b64encode(buf.getvalue()).decode()]}]}
        if model.startswith("qwen3"):
            body["think"] = False   # thinking adds minutes and did not help captions or reading lettering
        r = call("/api/chat", body)
    finally:
        try:
            call("/api/generate", {"model": model, "keep_alive": 0})   # give the memory back
        except OSError:
            pass
    answer = untangle(r["message"]["content"].strip())
    (outdir / "answer.md").write_text(answer + "\n")
    tps = r.get("eval_count", 0) / max(r.get("eval_duration", 1) / 1e9, 1e-9)
    print(json.dumps({"files": ["answer.md"], "data": {"task": task, "model": model,
                      "seconds": round(time.time() - started, 1), "tokens_per_s": round(tps, 1)}}))


if __name__ == "__main__":
    main()

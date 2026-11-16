"""Voice check: Whisper listens to each recorded line and the transcript is
compared with the script. Reads {"inputs", "outdir"} on stdin (see
docs/PLUGINS.md). Scripts and recordings come from the Neon Knights project.

Word error rate (WER) = word edits needed to turn what was heard into the
script, over the script's length, after lower-casing and dropping
punctuation, with numbers, titles and British spellings evened out. Japanese
and Chinese are compared by how they are read, not how they are written
(2026-11-16): Japanese through fugashi + UniDic Lite (MIT) as pronunciation
kana, one kana a token (so 東京 and とうきょう match, and は read as wa
matches わ); Chinese through pypinyin (MIT) as toneless syllables, one a
character. Whisper writing a word in kana that the script has in kanji no
longer counts as a mistake.
"""
import difflib
import json
import os
import re
import sys
import time
import unicodedata
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")

ROOT = Path("/Applications/MAMP/htdocs/rpgjs")
VOICES = ROOT / "audio" / "voices"
MODEL = "openai/whisper-large-v3-turbo"
# Kokoro language letters -> Whisper language codes.
LANGS = {"a": "en", "b": "en", "en": "en", "j": "ja", "z": "zh", "e": "es", "f": "fr", "h": "hi", "i": "it", "p": "pt"}


def say(line):
    print(line, file=sys.stderr, flush=True)


def load(rel):
    return json.loads((ROOT / rel).read_text())


def spoken(entry):
    """The text actually spoken, and its language: native text for native lines."""
    lang = LANGS.get(entry.get("lang") or "en", "en")
    text = entry.get("native") if lang != "en" and entry.get("native") else entry["line"]
    return text, lang


def lines(which):
    """(set, id, script text, language, recording path) for every scripted line."""
    out = []
    if which in ("intros", "all"):
        for e in load("art/prompts/intros.json")["intros"]:
            out.append(("intros", e["id"], *spoken(e), VOICES / "intros" / f"{e['id']}.mp3"))
    if which in ("crowd", "all"):
        for e in load("art/prompts/crowd-talk.json")["people"]:
            out.append(("crowd", e["id"], *spoken(e), VOICES / "crowd" / f"{e['id']}.mp3"))
    if which in ("scenes", "all"):
        for e in load("art/prompts/room-talk.json")["scenes"]:
            out.append(("scenes", e["id"], *spoken(e), VOICES / "crowd" / f"{e['id']}.mp3"))
    if which in ("tables", "all"):
        for e in load("art/prompts/board-tables.json")["tables"]:
            out.append(("tables", e["id"], *spoken(e), VOICES / "crowd" / f"{e['id']}.mp3"))
        for tid, said in load("audio/voices/tables/tables.json").items():
            for kind, text in said.items():
                out.append(("tables", f"{tid}_{kind}", text, "en", VOICES / "tables" / f"{tid}_{kind}.mp3"))
    if which in ("talk", "all"):
        for who, said in load("studio/maps/talk-voices.json").items():
            for text, name in said.items():
                out.append(("talk", name, text, "en", VOICES / "talk" / f"{name}.mp3"))
    if which in ("neon", "all"):
        for text, name in load("audio/voices/neon/lines.json").items():
            out.append(("neon", name, text, "en", VOICES / "neon" / f"{name}.mp3"))
    if which in ("announcer", "all"):
        for name, text in load("audio/voices/announcer/lines.json").items():
            out.append(("announcer", name, text, "en", VOICES / "announcer" / f"{name}.mp3"))
    return out


ABBREVIATIONS = {"dr": "doctor", "mr": "mister", "mrs": "missus", "ms": "miz", "st": "saint", "vs": "versus", "ok": "okay"}
# Whisper writes American spelling; the scripts are British. Same word, not an error.
SPELLING = {"color": "colour", "colors": "colours", "pajamas": "pyjamas", "favorite": "favourite", "gray": "grey",
            "center": "centre", "theater": "theatre", "neighbor": "neighbour", "neighbors": "neighbours", "honor": "honour",
            "realize": "realise", "realized": "realised", "organize": "organise", "apologize": "apologise",
            "traveling": "travelling", "jewelry": "jewellery", "meter": "metre", "meters": "metres", "tire": "tyre",
            "tires": "tyres", "mom": "mum", "aluminum": "aluminium", "wi": "wifi", "fi": ""}
ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def number_words(n):
    """Whisper writes 11 where the script says eleven: spell numbers below 10,000 out."""
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + ("" if n % 10 == 0 else " " + ONES[n % 10])
    if n < 1000:
        return ONES[n // 100] + " hundred" + ("" if n % 100 == 0 else " " + number_words(n % 100))
    return number_words(n // 1000) + " thousand" + ("" if n % 1000 == 0 else " " + number_words(n % 1000))


_tagger = None


def reading(text, lang):
    """Japanese -> pronunciation kana; Chinese -> toneless pinyin syllables."""
    global _tagger
    if lang == "zh":
        from pypinyin import lazy_pinyin
        return [p for p in lazy_pinyin([c for c in text if c.isalnum()]) if p.strip()]
    if _tagger is None:
        import fugashi
        import unidic_lite
        _tagger = fugashi.Tagger("-d " + unidic_lite.DICDIR)
    out = []
    for word in _tagger(text):
        pron = getattr(word.feature, "pron", None) or getattr(word.feature, "kana", None)
        if not pron or pron == "*":
            pron = word.surface   # not in the dictionary (Latin letters, rare names): as written
        out += [c for c in pron if c.isalnum() or c == "ー"]
    return out


def tokens(text, lang):
    text = unicodedata.normalize("NFKC", text).lower().replace("\u2019", "'")
    if lang in ("ja", "zh"):
        return reading(text, lang)
    if lang == "en":
        text = re.sub(r"\b(\d{1,4})\b", lambda m: number_words(int(m.group(1))), text)
    text = re.sub(r"[^\w\s']", " ", text.replace("-", " "))
    words = [w.strip("'") for w in text.split() if w.strip("'")]
    if lang != "en":
        return words
    words = [SPELLING.get(ABBREVIATIONS.get(w, w), ABBREVIATIONS.get(w, w)) for w in words]
    return [w for w in words if w]


def compare(script, heard, lang):
    """Word error rate and the differences, as (what the script says, what was heard)."""
    a, b = tokens(script, lang), tokens(heard, lang)
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    edits, diffs = 0, []
    join = "" if lang == "ja" else " "
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op != "equal":
            edits += max(i2 - i1, j2 - j1)
            diffs.append([join.join(a[i1:i2]), join.join(b[j1:j2])])
    return (edits / max(1, len(a))), diffs


def main():
    job = json.loads(sys.stdin.read())
    i, outdir = job["inputs"], Path(job["outdir"])
    only, limit, flag = (i.get("only") or "").strip().upper(), int(i.get("limit") or 0), float(i.get("flag") or 0.15)
    todo = [x for x in lines(i.get("set", "intros")) if not only or only in x[1].upper()]
    if limit:
        todo = todo[:limit]
    missing = [x for x in todo if not x[4].exists()]
    todo = [x for x in todo if x[4].exists()]
    if not todo:
        raise SystemExit(f"no recordings to check ({len(missing)} script lines have no recording)")

    import librosa
    import torch
    from transformers import pipeline
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    started = time.time()
    say(f"{len(todo)} recordings, {len(missing)} missing; loading Whisper on {device}")
    asr = pipeline("automatic-speech-recognition", model=MODEL, torch_dtype=torch.float16, device=device)
    loaded = time.time()

    rows = []
    for n, (group, lid, text, lang, path) in enumerate(todo, 1):
        audio, _ = librosa.load(path, sr=16000, mono=True)
        heard = asr(audio, generate_kwargs={"language": lang, "task": "transcribe"})["text"].strip()
        wer, diffs = compare(text, heard, lang)
        rows.append({"set": group, "id": lid, "lang": lang, "wer": round(wer, 3), "script": text, "heard": heard,
                     "differences": diffs, "seconds": round(len(audio) / 16000, 1)})
        if n % 10 == 0 or n == len(todo):
            say(f"{n} of {len(todo)} checked")

    rows.sort(key=lambda r: -r["wer"])
    flagged = [r for r in rows if r["wer"] >= flag]
    report = {"checked": len(rows), "flagged": len(flagged), "flag_at": flag,
              "missing": [{"set": g, "id": lid, "script": t} for g, lid, t, _, _ in missing], "lines": rows}
    (outdir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
    md = [f"# Voice check: {len(rows)} lines, {len(flagged)} flagged (WER >= {flag}), {len(missing)} missing", ""]
    for r in flagged:
        md += [f"## {r['id']} ({r['set']}, {r['lang']}): WER {r['wer']}", f"- Script: {r['script']}", f"- Heard: {r['heard']}",
               "- Differences: " + "; ".join(f"\"{a}\" -> \"{b}\"" for a, b in r["differences"]), ""]
    if missing:
        md += ["## Missing recordings", ""] + [f"- {m['id']} ({m['set']}): {m['script']}" for m in report["missing"]]
    (outdir / "report.md").write_text("\n".join(md) + "\n")
    print(json.dumps({"files": ["report.md", "report.json"], "data": {
        "checked": len(rows), "flagged": len(flagged), "missing": len(missing),
        "worst": [{k: r[k] for k in ("id", "wer", "script", "heard")} for r in flagged[:10]],
        "load_seconds": round(loaded - started, 1),
        "seconds_per_line": round((time.time() - loaded) / len(rows), 2)}}, ensure_ascii=False))


if __name__ == "__main__":
    main()

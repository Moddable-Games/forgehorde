"""Retrieval for models: the corpus cut into passages, ranked against a
question by BM25 (word-based: rarer words and repeated words count more,
long passages are not favoured).

This is the open-book baseline. An eval run "with retrieval" gives each model
the top passages for each question and nothing else, so its score against the
closed-book run shows what the corpus adds before any fine-tuning. No
embedding model yet: word search first, so a later embedding search has a
plain baseline to beat.
"""
import math
import re
from collections import Counter
from functools import lru_cache

from . import corpus

PASSAGE = 900        # characters per passage (cut on paragraph breaks where possible)
K1, B = 1.4, 0.75    # BM25 settings: word-count saturation, length normalisation
STOP = set("""a an and are as at be by can do does for from has have how i if in into is it its
of on or that the their them then there these this to was what when where which who why will
with you your one two after before about""".split())


def words(text):
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 1 and w not in STOP]


def _passages(doc):
    """Paragraph-packed pieces of about PASSAGE characters."""
    out, now = [], ""
    for para in re.split(r"\n\s*\n", doc["text"]):
        if now and len(now) + len(para) > PASSAGE:
            out.append(now)
            now = ""
        now = f"{now}\n\n{para}" if now else para
        while len(now) > 2 * PASSAGE:   # one huge paragraph: cut it
            out.append(now[:PASSAGE])
            now = now[PASSAGE:]
    if now.strip():
        out.append(now)
    return out


@lru_cache(maxsize=2)
def _index(name, stamp):
    rows, df = [], Counter()
    for d in corpus.docs(name):
        for n, text in enumerate(_passages(d)):
            tf = Counter(words(d["path"] + " " + text))
            rows.append({"doc": d["id"], "n": n, "text": text, "tf": tf, "len": sum(tf.values())})
            df.update(tf.keys())
    avg = sum(r["len"] for r in rows) / max(1, len(rows))
    idf = {w: math.log(1 + (len(rows) - c + 0.5) / (c + 0.5)) for w, c in df.items()}
    return rows, idf, avg


def index(name):
    corpus.docs(name)   # raises if the corpus is not built
    path = corpus.CORPORA / name / "docs.jsonl"
    return _index(name, path.stat().st_mtime)


def search(name, question, k=4):
    """The k best passages: [{doc, n, text, score}]."""
    rows, idf, avg = index(name)
    q = set(words(question))
    scored = []
    for r in rows:
        s = 0.0
        for w in q:
            f = r["tf"].get(w)
            if f:
                s += idf[w] * f * (K1 + 1) / (f + K1 * (1 - B + B * r["len"] / avg))
        if s:
            scored.append((s, r))
    scored.sort(key=lambda x: -x[0])
    return [{"doc": r["doc"], "n": r["n"], "text": r["text"], "score": round(s, 2)} for s, r in scored[:k]]

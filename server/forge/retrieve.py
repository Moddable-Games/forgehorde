"""Retrieval for models: the corpus cut into passages, ranked against a
question by BM25 (word-based: rarer words and repeated words count more,
long passages are not favoured).

This is the open-book baseline. An eval run "with retrieval" gives each model
the top passages for each question and nothing else, so its score against the
closed-book run shows what the corpus adds before any fine-tuning.

Two searches:
- words: BM25 alone (the plain baseline);
- hybrid: BM25 and a local embedding model (Qwen3-Embedding 0.6B through
  Ollama, Apache 2.0) each rank every passage, and the two rankings are merged
  by reciprocal rank fusion (a passage high in either list rises). The
  passage vectors are built once per corpus build by a job (kind
  "embed-index", heavy lane) and kept in data/corpus/<name>/.
"""
import json
import math
import re
import time
from collections import Counter
from functools import lru_cache

import httpx
import numpy as np

from . import corpus, jobs
from .config import SETTINGS

PASSAGE = 900        # characters per passage (cut on paragraph breaks where possible)
K1, B = 1.4, 0.75    # BM25 settings: word-count saturation, length normalisation
EMBED = "qwen3-embedding:0.6b"
QUERY = "Instruct: Given a question about a game rulebook or software, retrieve passages that answer it\nQuery: "
FUSE = 60            # reciprocal rank fusion constant (the usual 60)
POOL = 100           # candidates from each search before fusing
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


def _bm25(name, question):
    """[(score, row index)] for every passage that shares a word with the question, best first."""
    rows, idf, avg = index(name)
    q = set(words(question))
    scored = []
    for i, r in enumerate(rows):
        s = 0.0
        for w in q:
            f = r["tf"].get(w)
            if f:
                s += idf[w] * f * (K1 + 1) / (f + K1 * (1 - B + B * r["len"] / avg))
        if s:
            scored.append((s, i))
    scored.sort(key=lambda x: -x[0])
    return scored


def _row(r, score):
    return {"doc": r["doc"], "n": r["n"], "text": r["text"], "score": round(score, 4)}


def search(name, question, k=4, mode="words"):
    """The k best passages: [{doc, n, text, score}]. mode: words or hybrid."""
    rows = index(name)[0]
    words_ranked = _bm25(name, question)
    if mode == "words":
        return [_row(rows[i], s) for s, i in words_ranked[:k]]
    vectors = _vectors(name)
    if vectors is None:
        raise ValueError(f"no embedding index for {name}: run the embed-index job first")
    q = np.asarray(_embed([QUERY + question])[0], dtype=np.float32)
    sims = vectors @ (q / np.linalg.norm(q))
    meaning_ranked = np.argsort(-sims)[:POOL]
    fused = Counter()
    for rank, (_, i) in enumerate(words_ranked[:POOL]):
        fused[i] += 1 / (FUSE + rank + 1)
    for rank, i in enumerate(meaning_ranked):
        fused[int(i)] += 1 / (FUSE + rank + 1)
    return [_row(rows[i], s) for i, s in fused.most_common(k)]


# ---- embeddings -----------------------------------------------------------

def _paths(name):
    folder = corpus.CORPORA / name
    return folder / "embeddings.npy", folder / "embeddings.json"


def _embed(texts):
    r = httpx.post(f"{SETTINGS['ollama_url']}/api/embed", json={"model": EMBED, "input": texts, "keep_alive": "2m"},
                   timeout=600)
    if r.status_code != 200:
        raise RuntimeError(f"Ollama {r.status_code}: {r.text[:300]}")
    return r.json()["embeddings"]


@lru_cache(maxsize=2)
def _load_vectors(path, stamp):
    return np.load(path)


def _vectors(name):
    """Unit vectors, one per passage, or None when missing or built for another corpus build."""
    arr, meta = _paths(name)
    if not arr.exists() or not meta.exists():
        return None
    info = json.loads(meta.read_text())
    docs = corpus.CORPORA / name / "docs.jsonl"
    if info.get("corpus_stamp") != docs.stat().st_mtime or info.get("model") != EMBED:
        return None
    return _load_vectors(str(arr), arr.stat().st_mtime)


def status(name):
    arr, meta = _paths(name)
    info = json.loads(meta.read_text()) if meta.exists() else None
    return {"model": EMBED, "built": info, "current": _vectors(name) is not None}


def submit_index(name, who):
    index(name)
    return jobs.submit("embed-index", {"corpus": name}, who)


async def _run_index(job, outdir):
    import asyncio
    name = job["params"]["corpus"]
    rows = index(name)[0]
    stamp = (corpus.CORPORA / name / "docs.jsonl").stat().st_mtime
    out, started, batch = [], time.time(), 32
    for start in range(0, len(rows), batch):
        texts = [f"{r['doc']}\n{r['text']}" for r in rows[start:start + batch]]
        out += await asyncio.to_thread(_embed, texts)
        done = min(start + batch, len(rows))
        if done % 1024 < batch or done == len(rows):
            rate = done / (time.time() - started)
            jobs.log(job, f"{done} of {len(rows)} passages ({rate:.0f} a second, about "
                          f"{(len(rows) - done) / rate / 60:.0f} min left)")
    vec = np.asarray(out, dtype=np.float32)
    vec /= np.linalg.norm(vec, axis=1, keepdims=True)
    arr, meta = _paths(name)
    np.save(arr, vec)
    info = {"model": EMBED, "passages": len(rows), "dims": int(vec.shape[1]), "corpus_stamp": stamp,
            "built_at": time.time(), "seconds": round(time.time() - started)}
    meta.write_text(json.dumps(info, indent=1))
    return info


jobs.register("embed-index", _run_index)

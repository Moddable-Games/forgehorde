// The server's headless editor page (server/forge/bake.py): what the editors make in the
// browser, made for API and MCP callers with the editors' own code. bake.py opens
// /bake#<kind>/<id> in headless Chrome and reads window.__bake: {done, ...} or {error}.
//
//   design/<id>  effect layers (plugins/isf) baked as the Design editor does on Save: the
//                page under each out-of-date effect (export ?below=<layer>), the effect run
//                over it, the picture uploaded and the design saved at once, so an effect
//                higher up sees the new picture under it -> {baked, rev}
//   sprite/<id>  the Sprite editor's "Keep in Gallery": the animation as a GIF (one frame:
//                a PNG) posted to /api/sprites/<id>/render -> {job, files}
//   song/<id>    the Audio editor's render: the mix (OfflineAudioContext) as a WAV posted
//                to /api/songs/<id>/render -> {job, files}
//   film/<id>    the Video editor's render: the film drawn frame by frame into a WebM
//                posted to /api/films/<id>/render -> {job, files}
//   frames/<id>/<s,s,...>  frames of a film at those seconds plus a contact sheet, posted to
//                /api/films/<id>/frames -> {job, files}

import * as ISF from "./fx/isf.js";
import { effectKey, keyHash } from "./design/effect-key.js";

window.__bake = { done: false };

async function call(path, options = {}) {
  const r = await fetch(path, { credentials: "same-origin", ...options });
  if (!r.ok) throw new Error(`${path}: ${r.status} ${(await r.text()).slice(0, 300)}`);
  return r;
}

const json = async (path, options) => (await call(path, options)).json();
const post = (path, body) => json(path, { method: "POST", body });

// ---- designs -------------------------------------------------------------------------

async function loadDesign(id) {
  const d = await json(`/api/designs/${id}`);
  return d.design || d;
}

async function bakeEffect(doc, page, index) {
  const layer = page.layers[index];
  const scale = Math.min(4, 4096 / Math.max(+page.width, +page.height));   // as the editor
  const under = await createImageBitmap(await (await call(
    `/api/designs/${doc.id}/export?format=png&page=${encodeURIComponent(page.id)}&scale=${scale}&below=${encodeURIComponent(layer.id)}`)).blob());
  const canvas = document.createElement("canvas");
  canvas.width = under.width;
  canvas.height = under.height;
  canvas.getContext("2d").drawImage(under, 0, 0);
  if (!(await ISF.prepare(layer.plugin))) throw new Error(`${layer.plugin} did not compile: ${ISF.problem(layer.plugin)}`);
  const out = ISF.apply(layer.plugin, layer.params || {}, canvas, +layer.time || 0, canvas.width, canvas.height);
  if (!out) throw new Error(`${layer.plugin} drew nothing`);
  const result = document.createElement("canvas");
  result.width = canvas.width;
  result.height = canvas.height;
  result.getContext("2d").drawImage(out, 0, 0);
  const blob = await new Promise((ok) => result.toBlob(ok, "image/png"));
  return `upload:${(await post("/api/uploads", blob)).id}`;
}

async function design(id) {
  await ISF.catalogue();
  let doc = await loadDesign(id);
  let baked = 0;
  for (let p = 0; p < doc.pages.length; p++) {
    for (let i = 0; i < (doc.pages[p].layers || []).length; i++) {
      const page = doc.pages[p], layer = page.layers[i];
      if (layer.type !== "effect") continue;
      Object.assign(layer, { x: 0, y: 0, w: +page.width, h: +page.height });
      const key = await keyHash(effectKey(page, i));
      if (layer.baked && layer.baked_key === key) continue;
      layer.baked = await bakeEffect(doc, page, i);
      layer.baked_key = key;
      const saved = await json("/api/designs?bake=false", {
        method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ design: doc, base_rev: doc.rev }) });
      doc = saved.pages ? saved : await loadDesign(id);
      baked++;
    }
  }
  return { baked, rev: doc.rev };
}

// ---- sprites, songs, films: the editors' own render code ------------------------------

async function sprite(id) {
  const D = await import("./sprite/doc.js");
  const GIF = await import("./sprite/gif.js");
  const doc = await D.fromJson(await json(`/api/sprites/${id}`));
  const frames = doc.frames;
  const body = frames.length === 1
    ? await new Promise((ok) => D.flatten(doc, frames[0]).toBlob(ok, "image/png"))
    : GIF.encode(frames.map((f) => D.ctx(D.flatten(doc, f)).getImageData(0, 0, doc.width, doc.height)),
      frames.map((f) => D.frameMs(doc, f)), 1);
  return post(`/api/sprites/${id}/render`, body);
}

async function song(id) {
  const D = await import("./audio/doc.js");
  const { Engine } = await import("./audio/engine.js");
  const doc = D.fromJson(await json(`/api/songs/${id}`));
  return post(`/api/songs/${id}/render`, await new Engine().render(doc));
}

// Headless Chrome has no sound device: a recording's WebAudio track gives the recorder no
// samples until something plays into it, and the muxer then writes nothing at all (an
// empty WebM). A silent source on every recording destination keeps it flowing.
function keepRecordingAudioAlive() {
  const make = AudioContext.prototype.createMediaStreamDestination;
  AudioContext.prototype.createMediaStreamDestination = function (...args) {
    const dest = make.apply(this, args);
    const silence = this.createConstantSource();
    silence.offset.value = 0;
    silence.connect(dest);
    silence.start();
    return dest;
  };
}

async function film(id) {
  keepRecordingAudioAlive();
  const D = await import("./film/doc.js");
  const { Engine } = await import("./film/engine.js");
  const doc = D.fromJson(await json(`/api/films/${id}`));
  const engine = new Engine();
  await Promise.all(doc.tracks.flatMap((t) => t.clips.filter((c) => c.type === "audio").map((c) => engine.sound(c.src))));
  const canvas = document.createElement("canvas");
  canvas.width = doc.width;
  canvas.height = doc.height;
  const g = canvas.getContext("2d");
  // pictures load on first draw: draw the opening a few times so the recording starts with them
  for (let i = 0; i < 10; i++) { engine.draw(g, doc, 0); await new Promise((ok) => setTimeout(ok, 100)); }
  const X = await import("./film/export.js");
  const made = X.supported() ? await X.exportFilm(engine, doc, (t) => { window.__bakeAt = t; }) : null;
  const blob = made ? made.blob : await engine.record(doc, canvas, (t) => { window.__bakeAt = t; });   // frame by frame where WebCodecs exists
  if (!blob.size) throw new Error("the recording came out empty");
  return post(`/api/films/${id}/render${X.limiterQuery(made?.loudness)}`, blob);
}

// frames/<id>/<s,s,...>: frames of a film and a contact sheet, kept in the Gallery
async function frames(spec) {
  const [id, list] = spec.split("/");
  const D = await import("./film/doc.js");
  const { Engine } = await import("./film/engine.js");
  const F = await import("./film/frames.js");
  const doc = D.fromJson(await json(`/api/films/${id}`));
  const times = (list || "").split(",").filter(Boolean).map(Number);
  return F.keep(id, await F.grab(new Engine(), doc, times.length ? times : F.spread(doc, 12)));
}

const KINDS = { design, sprite, song, film, frames };

async function main() {
  const [kind, ...rest] = decodeURIComponent(location.hash.slice(1)).split("/");
  const id = rest.join("/");
  if (!KINDS[kind] || !id) throw new Error("expected #design/<id>, #sprite/<id>, #song/<id> or #film/<id>");
  return KINDS[kind](id);
}

main().then((r) => { window.__bake = { done: true, ...r }; },
  (e) => { window.__bake = { done: true, error: String(e.message || e) }; });

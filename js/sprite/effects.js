// pixelfx effects in the Sprite editor (plugins/pixelfx): 244 pixel-art effects (fire,
// sparks, rain, magic, critters...) added as a new layer over the current animation, or
// opened as a sprite of their own. The effects are third-party code, so they run in a
// sandboxed frame (/pixelfx/host/host.html, opaque origin, no cookie, no API) that plays
// the preview and answers "render" with RGBA pixels; this module only places those pixels.
//
// Timing: the effect is sampled at RENDER_FPS and each sprite frame takes the sample at
// its own start time (frame times from the sprite's fps or each frame's ms). Looping
// effects run over every frame, wrapping round; one-shots start at the current frame and
// can add frames (holding the other layers' last picture) to play to the end.
import { el, get } from "../api.js";
import * as D from "./doc.js";
import * as P from "./draw.js";

const RENDER_FPS = 30;
const SCALES = [["1", "1x"], ["2", "2x"], ["3", "3x"], ["0.5", "Half (every other pixel)"]];

// host: { doc(), frame(), structural(fn returning the new layer's id), setDoc(doc, message), note(text, bad) }
export function panel(host) {
  const st = { list: [], categories: [], req: 0, waiting: new Map(), ready: false };
  const frame = el("iframe.sprite-fx-frame", { title: "Effect preview", sandbox: "allow-scripts", referrerpolicy: "no-referrer" });
  const category = el("select", { "aria-label": "Effect group", onchange: () => fillEffects() });
  const effect = el("select", { "aria-label": "Effect", onchange: () => preview() });
  const about = el("p.sprite-hint");
  const seed = el("input", { type: "number", min: 0, max: 99999, value: 1, "aria-label": "Seed", onchange: () => preview() });
  const flip = el("input", { type: "checkbox", onchange: () => preview() });
  const colours = el("select", { "aria-label": "Colours" },
    el("option", { value: "own" }, "Its own colours"), el("option", { value: "palette" }, "This sprite's palette"));
  const solid = el("input", { type: "checkbox" });
  const scale = el("select", { "aria-label": "Size" }, SCALES.map(([v, l]) => el("option", { value: v }, l)));
  const x = el("input", { type: "number", "aria-label": "Effect x", title: "Where the effect's anchor goes, in sprite pixels" });
  const y = el("input", { type: "number", "aria-label": "Effect y" });
  const extend = el("input", { type: "checkbox", checked: true });
  const fps = el("input", { type: "number", min: 1, max: 30, value: 12, "aria-label": "Frames per second for a new sprite" });
  const body = el("div.sprite-fx-body", { hidden: true });

  window.addEventListener("message", onMessage);
  get("/api/plugins/pixelfx").then((info) => {
    if (!info.installed) {
      body.replaceChildren(el("p.sprite-hint", {}, "Not installed: run .venv/bin/python plugins/pixelfx/install.py (about 3 MB, MIT)."));
      body.hidden = false;
      return;
    }
    frame.src = info.frame;
  }).catch((e) => host.note(e.message, true));

  body.append(frame,
    el("div.sprite-row", {}, category, effect), about,
    el("div.sprite-row", {},
      el("label.sprite-size", {}, "Seed", seed),
      el("label.sprite-check", {}, flip, "Mirror"),
      el("label.sprite-size", {}, "Size", scale)),
    el("div.sprite-row", {}, el("label.sprite-size", {}, "Colours", colours),
      el("label.sprite-check", { title: "Glow and soft edges become solid pixels or nothing" }, solid, "Solid pixels only")),
    el("p.sprite-hint", {}, "As a layer over this animation, its anchor at:"),
    el("div.sprite-row", {}, el("label.sprite-size", {}, "x", x), el("label.sprite-size", {}, "y", y),
      el("button.small", { type: "button", onclick: centre, title: "Centre it on the sprite" }, "Centre")),
    el("label.sprite-check", { title: "A one-shot effect that runs past the last frame gets more frames (the other layers hold still)" },
      extend, "Add frames so it plays to the end"),
    el("div.sprite-row", {}, el("button.small.primary", { type: "button", onclick: addLayer }, "Add as a layer")),
    el("p.sprite-hint", {}, "Or on its own, at its own size:"),
    el("div.sprite-row", {}, el("button.small", { type: "button", onclick: asSprite }, "Open as a new sprite"),
      el("label.sprite-size", {}, "at fps", fps)));

  const toggle = el("button.small", { type: "button", "aria-expanded": "false", onclick: (e) => {
    body.hidden = !body.hidden;
    e.currentTarget.setAttribute("aria-expanded", String(!body.hidden));
    if (!body.hidden && !x.value) centre();
  } }, "Show effects");
  const section = el("section", {}, el("h3", {}, "Effects"),
    el("p.sprite-hint", {}, "pixelfx: fire, sparks, rain, magic, critters (MIT)."), toggle, body);
  section.dispose = () => window.removeEventListener("message", onMessage);
  return section;

  // ---- talking to the frame ----
  function ask(msg, transfer) {
    const req = ++st.req;
    return new Promise((ok, fail) => {
      st.waiting.set(req, { ok, fail });
      frame.contentWindow.postMessage({ ...msg, req }, "*", transfer);
    });
  }
  function onMessage(e) {
    if (e.source !== frame.contentWindow || !e.data || typeof e.data !== "object") return;
    const m = e.data;
    if (m.type === "ready") { ask({ type: "list" }).then(gotList); return; }
    const w = st.waiting.get(m.req);
    if (!w) return;
    st.waiting.delete(m.req);
    if (m.type === "error") w.fail(new Error(m.message)); else w.ok(m);
  }
  function gotList(m) {
    st.list = m.effects;
    st.categories = m.categories;
    category.replaceChildren(...m.categories.map((c) => el("option", { value: c.id, title: c.blurb },
      `${c.name} (${m.effects.filter((f) => f.category === c.id).length})`)));
    category.value = m.categories.find((c) => c.id === "fire") ? "fire" : m.categories[0].id;
    fillEffects();
  }
  function fillEffects() {
    const of = st.list.filter((f) => f.category === category.value);
    effect.replaceChildren(...of.map((f) => el("option", { value: f.id }, f.name)));
    preview();
  }
  function chosen() { return st.list.find((f) => f.id === effect.value); }
  function opts() { return { seed: +seed.value || 0, flip: flip.checked }; }
  function preview() {
    const f = chosen();
    if (!f) return;
    about.textContent = `${f.desc} ${f.size[0]} x ${f.size[1]} px, ${f.duration} s${f.loop ? ", loops" : ", plays once"}.`;
    frame.contentWindow.postMessage({ type: "preview", id: f.id, opts: opts(), fps: RENDER_FPS }, "*");
  }
  function centre() {
    const d = host.doc(), f = chosen();
    x.value = Math.round(d.width / 2);
    // the effect's box centred on the sprite: its anchor sits that far below the middle
    y.value = Math.round(d.height / 2 + (f ? (f.origin[1] - f.size[1] / 2) * +scale.value : 0));
  }

  // ---- pixels ----
  async function frames() {
    const f = chosen();
    if (!f) throw new Error("Pick an effect first.");
    const count = Math.max(1, Math.round(f.duration * RENDER_FPS) + (f.loop ? 0 : 1));
    const r = await ask({ type: "render", id: f.id, opts: opts(), fps: RENDER_FPS, count, warm: f.loop ? f.duration : 0 });
    const k = +scale.value;
    const pal = colours.value === "palette" ? host.doc().palette.map(P.hexToRgba) : null;
    const pics = r.frames.map((buf) => picture(new Uint8ClampedArray(buf), r.w, r.h, k, pal, solid.checked));
    return { f, pics, w: Math.max(1, Math.round(r.w * k)), h: Math.max(1, Math.round(r.h * k)), ox: r.origin[0] * k, oy: r.origin[1] * k };
  }
  // the sample showing at t seconds into the effect (null once a one-shot is over)
  function sampleAt(f, pics, t) {
    if (f.loop) return pics[((Math.round(t * RENDER_FPS) % pics.length) + pics.length) % pics.length];
    const i = Math.round(t * RENDER_FPS);
    return i >= 0 && i < pics.length ? pics[i] : null;
  }

  async function addLayer() {
    let got;
    try { got = await frames(); } catch (e) { host.note(e.message, true); return; }
    const { f, pics, ox, oy } = got;
    const d = host.doc(), start = host.frame();
    const ax = Math.round(+x.value || 0), ay = Math.round(+y.value || 0);
    host.structural(() => {
      const ms = (i) => D.frameMs(d, d.frames[i]);
      // one-shots: frames added at the end, holding the other layers' last picture
      if (!f.loop && extend.checked) {
        let have = 0;
        for (let i = start; i < d.frames.length; i++) have += ms(i);
        const last = d.frames[d.frames.length - 1];
        while (have < f.duration * 1000) {
          const cels = {};
          for (const l of d.layers) { cels[l.id] = D.canvas(d.width, d.height); D.ctx(cels[l.id]).drawImage(last.cels[l.id], 0, 0); }
          d.frames.push(last.ms ? { cels, ms: last.ms } : { cels });
          have += ms(d.frames.length - 1);
        }
      }
      const layer = { id: D.newId("l"), name: f.name, visible: true, opacity: 1 };
      d.layers.push(layer);
      // time of each frame's start, counted from the start frame (negative before it)
      const at = new Array(d.frames.length).fill(0);
      for (let i = start + 1; i < d.frames.length; i++) at[i] = at[i - 1] + ms(i - 1);
      for (let i = start - 1; i >= 0; i--) at[i] = at[i + 1] - ms(i);
      d.frames.forEach((fr, i) => {
        const c = D.canvas(d.width, d.height);
        const pic = (f.loop || i >= start) ? sampleAt(f, pics, at[i] / 1000) : null;
        if (pic) { const g = D.ctx(c); g.imageSmoothingEnabled = false; g.drawImage(pic, Math.round(ax - ox), Math.round(ay - oy)); }
        fr.cels[layer.id] = c;
      });
      return layer.id;
    });
    host.note(`${f.name} added as a layer${f.loop ? " (looping over every frame)" : ` from frame ${start + 1}`}.`);
  }

  async function asSprite() {
    let got;
    try { got = await frames(); } catch (e) { host.note(e.message, true); return; }
    const { f, pics, w, h } = got;
    const rate = Math.max(1, Math.min(30, +fps.value || 12));
    const n = Math.max(1, f.loop ? Math.round(f.duration * rate) : Math.ceil(f.duration * rate) + 1);
    const doc = D.blank(Math.min(512, w), Math.min(512, h), f.name);
    doc.fps = rate;
    const id = doc.layers[0].id;
    doc.layers[0].name = f.name;
    doc.frames = [];
    for (let i = 0; i < n; i++) {
      const c = D.canvas(doc.width, doc.height);
      const pic = sampleAt(f, pics, i / rate);
      if (pic) { const g = D.ctx(c); g.imageSmoothingEnabled = false; g.drawImage(pic, 0, 0); }
      doc.frames.push({ cels: { [id]: c } });
    }
    host.setDoc(doc, `${f.name}: a new sprite of ${n} frames at ${rate} fps. Not saved yet.`);
  }
}

// One rendered frame as a canvas: scaled by nearest pixel, optionally snapped to the
// sprite's palette (nearest colour) and to solid pixels.
function picture(px, w, h, k, pal, solid) {
  if (pal || solid) {
    for (let i = 0; i < px.length; i += 4) {
      if (!px[i + 3]) continue;
      if (solid) px[i + 3] = px[i + 3] >= 128 ? 255 : 0;
      if (pal && px[i + 3]) {
        let best = 0, bd = Infinity;
        for (let j = 0; j < pal.length; j++) {
          const dr = px[i] - pal[j][0], dg = px[i + 1] - pal[j][1], db = px[i + 2] - pal[j][2];
          const dd = 2 * dr * dr + 4 * dg * dg + 3 * db * db;
          if (dd < bd) { bd = dd; best = j; }
        }
        px[i] = pal[best][0]; px[i + 1] = pal[best][1]; px[i + 2] = pal[best][2];
      }
    }
  }
  const c = D.canvas(w, h);
  D.ctx(c).putImageData(new ImageData(px, w, h), 0, 0);
  if (k === 1) return c;
  const out = D.canvas(Math.max(1, Math.round(w * k)), Math.max(1, Math.round(h * k)));
  const g = D.ctx(out);
  g.imageSmoothingEnabled = false;
  g.drawImage(c, 0, 0, out.width, out.height);
  return out;
}

// pixelfx in a sandboxed frame (server/forge/pixelfx.py): the Sprite editor asks by postMessage,
// this page answers. It lists the effects, plays one as a preview, and renders an effect's
// frames as RGBA pixels. It never touches the editor's page, cookie or API.
import { createFrame, clearFrame, createFx, composite } from "../src/core/index.js";
import { effects, categories } from "../src/fx/index.js";

const view = document.getElementById("view");
const state = document.getElementById("state");
const g = view.getContext("2d");
let preview = null;   // {fx, frame, img, fps, at}

const reply = (msg, transfer = []) => parent.postMessage(msg, "*", transfer);   // pixels only, nothing secret

function listing() {
  return Object.entries(effects).map(([id, mod]) => {
    const m = mod.meta || {};
    return { id, category: id.split("/")[0], name: m.name || id, desc: m.desc || "", tags: m.tags || [],
             size: m.size, origin: m.origin, duration: m.duration ?? 1, loop: !!m.loop, fps: m.fps || 30,
             palette: Array.isArray(m.options?.palette) ? m.options.palette : null, actor: !!m.actor };
  });
}

// One effect's frames: `count` frames `1 / fps` apart, after `warm` seconds of running (a loop
// is warmed up by one whole loop so its particles are already flying). Each frame is the
// effect alone on transparency: colour, with its glow turned into colour and alpha.
function render(id, opts, fps, count, warm) {
  const mod = effects[id];
  const [w, h] = mod.meta.size, [ox, oy] = mod.meta.origin;
  const fx = createFx(mod, { ...opts, x: ox, y: oy });
  const frame = createFrame(w, h);
  for (let t = 0; t < warm - 1e-9; t += 1 / fps) fx.update(1 / fps);
  const out = [];
  for (let i = 0; i < count; i++) {
    if (i) fx.update(1 / fps);
    clearFrame(frame);
    fx.draw(frame);
    const px = new Uint8ClampedArray(w * h * 4);
    composite(frame, px, null, opts.light ?? 1);
    out.push(px.buffer);
  }
  return { w, h, origin: [ox, oy], frames: out };
}

function play(now) {
  if (!preview) return;
  const p = preview;
  const step = 1 / p.fps;
  if (now - p.at >= step * 1000) {
    p.at = now;
    p.fx.update(step);
    if (p.fx.done()) p.fx = createFx(p.mod, p.opts);   // one-shots start again
    clearFrame(p.frame);
    p.fx.draw(p.frame);
    composite(p.frame, p.img.data, 0xff1a1516, p.opts.light ?? 1);
    g.putImageData(p.img, 0, 0);
  }
  requestAnimationFrame(play);
}

function showPreview(id, opts, fps) {
  const mod = effects[id];
  if (!mod) return;
  const [w, h] = mod.meta.size, [ox, oy] = mod.meta.origin;
  view.width = w; view.height = h;
  const o = { ...opts, x: ox, y: oy };
  const was = preview;
  preview = { mod, opts: o, fx: createFx(mod, o), frame: createFrame(w, h), img: new ImageData(w, h), fps, at: 0 };
  state.textContent = `${mod.meta.name}: ${w} x ${h} px, ${mod.meta.duration} s${mod.meta.loop ? ", loops" : ""}`;
  if (!was) requestAnimationFrame(play);
}

window.addEventListener("message", (e) => {
  if (e.source !== parent || !e.data || typeof e.data !== "object") return;
  const { type, req, id, opts = {}, fps = 12 } = e.data;
  try {
    if (type === "list") reply({ type: "list", req, categories, effects: listing() });
    else if (type === "preview") showPreview(id, opts, fps);
    else if (type === "render") {
      if (!effects[id]) throw new Error(`no effect ${id}`);
      const count = Math.max(1, Math.min(600, e.data.count | 0)), warm = Math.max(0, Math.min(30, +e.data.warm || 0));
      const r = render(id, opts, fps, count, warm);
      reply({ type: "frames", req, ...r }, r.frames);
    }
  } catch (err) {
    reply({ type: "error", req, message: String(err.message || err) });
  }
});

state.textContent = `${Object.keys(effects).length} effects ready`;
reply({ type: "ready" });

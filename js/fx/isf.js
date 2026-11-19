// ISF effects (plugins/isf, plugins/README.md) for the Video and Design editors.
// One hidden WebGL canvas draws every effect: the picture underneath goes in as
// inputImage, the effect's controls as its other inputs, and the result is read back
// as a canvas the editor draws in its own way.
//
// Effects are prepared ahead (prepare), so drawing (apply) is synchronous and can sit
// inside an editor's frame loop; an effect not ready yet returns null and calls the
// ready callback when it is, so the editor can draw again.

import { get } from "../api.js";

let lib = null, libLoading = null;
let list = null, listLoading = null;
const sources = new Map();       // id -> { fs, vs } | Promise | null (failed)
const renderers = new Map();     // id -> ISF renderer | { error }
let gl = null, glCanvas = null;
const readyFns = new Set();

export const whenReady = (fn) => { readyFns.add(fn); };   // called whenever an effect has compiled
const onReady = () => readyFns.forEach((fn) => fn());

function library() {
  if (lib) return Promise.resolve(lib);
  libLoading ||= new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = "/js/vendor/isf/isf.js";
    script.onload = () => { lib = window.interactiveShaderFormat; resolve(lib); };
    script.onerror = () => reject(new Error("the ISF renderer did not load"));
    document.head.append(script);
  });
  return libLoading;
}

// Every effect on the server: [{id, name, pack, inputs, filter, ...}]
export function catalogue() {
  if (list) return Promise.resolve(list);
  listLoading ||= get("/api/plugins/isf").then((l) => { list = l; return l; }).finally(() => { listLoading = null; });
  return listLoading;
}

export const listing = () => list || [];
export const info = (id) => (list || []).find((p) => p.id === id) || null;

// The controls an effect shows, with defaults filled in (inputImage left out).
export function controls(id) {
  const p = info(id);
  return (p?.inputs || []).filter((i) => i.TYPE !== "image" && i.TYPE !== "event" && i.TYPE !== "audio" && i.TYPE !== "audioFFT"
    && !(p.kind === "transition" && i.NAME === "progress"));   // a transition's progress follows the clip
}

export function defaults(id) {
  const out = {};
  for (const i of controls(id)) {
    if (i.DEFAULT !== undefined) out[i.NAME] = i.DEFAULT;
    else if (i.TYPE === "float") out[i.NAME] = i.MIN ?? 0;
    else if (i.TYPE === "bool") out[i.NAME] = false;
    else if (i.TYPE === "long") out[i.NAME] = (i.VALUES || [0])[0];
    else if (i.TYPE === "color") out[i.NAME] = [1, 1, 1, 1];
    else if (i.TYPE === "point2D") out[i.NAME] = [0.5, 0.5];   // no default given: the middle (most effects use 0-1 units)
  }
  return out;
}

function context() {
  if (gl) return gl;
  glCanvas = document.createElement("canvas");
  gl = glCanvas.getContext("webgl", { preserveDrawingBuffer: true, premultipliedAlpha: false, alpha: true });
  if (!gl) throw new Error("WebGL is not available, so effects cannot be drawn");
  glCanvas.addEventListener("webglcontextlost", (e) => { e.preventDefault(); renderers.clear(); gl = null; });
  // The renderer unbinds the active texture unit (bindTexture(TEXTURE_2D, null)) just before
  // each draw call, which leaves the input picture unbound and every effect sampling black.
  // Unbinding is never needed here (pass buffers ping-pong between two textures), so this
  // private context ignores it.
  const bind = gl.bindTexture.bind(gl);
  gl.bindTexture = (target, tex) => { if (tex !== null) bind(target, tex); };
  gl.unbindAll = () => {   // every unit empty (the real unbind, for drawPasses)
    for (let u = 0; u < 16; u++) { gl.activeTexture(gl.TEXTURE0 + u); bind(gl.TEXTURE_2D, null); }
    gl.activeTexture(gl.TEXTURE0);
  };
  return gl;
}

// Fetch, compile and keep an effect; resolves true when it can be drawn.
export async function prepare(id) {
  if (renderers.has(id)) return !renderers.get(id).error;
  if (!sources.has(id)) {
    const [pack, name] = id.split("/");
    const base = `/api/plugins/isf/${encodeURIComponent(pack)}/${encodeURIComponent(name)}`;
    const text = (u) => fetch(u, { credentials: "same-origin" }).then((r) => (r.ok ? r.text() : null));
    sources.set(id, Promise.all([text(`${base}.fs`), info(id)?.vertex ? text(`${base}.vs`) : null])
      .then(([fs, vs]) => (fs ? { fs, vs } : null)));
  }
  const [isf, src] = await Promise.all([library(), sources.get(id)]);
  if (renderers.has(id)) return !renderers.get(id).error;
  if (!src) { renderers.set(id, { error: "not found" }); return false; }
  const r = new isf.Renderer(context());
  r.loadSource(cleanHeader(src.fs), src.vs || undefined);
  if (r.valid) {
    for (const [name, u] of Object.entries(r.uniforms)) {   // shipped pictures (IMPORTED) get no texture from the renderer
      if (u.type === "t" && !u.texture && !r.renderBuffers.some((b) => b.name === name)) u.texture = texture(r);
    }
    r.draw = (dest) => drawPasses(r, dest);
  }
  // draw() starts by numbering texture units from 0 again for its pass buffers, which
  // would take the input picture's unit: upload the pictures first, right after that reset,
  // so they hold the low units and the buffers follow them.
  const state = r.contextState, reset = state.reset.bind(state);
  state.reset = () => { reset(); if (r.program) { r.program.use(); r.pushTextures(); } };
  // pictures the effect ships with (IMPORTED in its header), from the same pack
  await Promise.all(Object.entries(info(id)?.imports || {}).map(([name, path]) => new Promise((done) => {
    const img = new Image();
    img.onload = () => { if (r.uniforms[name]) r.uniforms[name].value = img; done(); };
    img.onerror = done;
    img.src = `/api/plugins/isf/${encodeURIComponent(id.split("/")[0])}/${path.split("/").map(encodeURIComponent).join("/")}`;
  })));
  renderers.set(id, r.valid ? r : { error: String(r.error) });
  if (!r.valid) console.warn(`ISF effect ${id} did not compile:`, r.error);
  onReady();
  return r.valid;
}

// The renderer's JSON parser refuses headers other ISF hosts read (a key given twice,
// trailing commas): parse leniently and write the header back as plain JSON.
function cleanHeader(fs) {
  return fs.replace(/^\s*\/\*([\s\S]*?)\*\//, (whole, h) => {
    try { return "/*" + JSON.stringify(JSON.parse(h.replace(/,(\s*[}\]])/g, "$1")), null, 1) + "*/"; } catch { return whole; }
  });
}

// A texture for a picture uniform, bound the renderer's way (next free unit).
function texture(r) {
  const g = r.gl, tex = g.createTexture();
  g.bindTexture(g.TEXTURE_2D, tex);
  for (const [k, v] of [[g.TEXTURE_WRAP_S, g.CLAMP_TO_EDGE], [g.TEXTURE_WRAP_T, g.CLAMP_TO_EDGE], [g.TEXTURE_MIN_FILTER, g.LINEAR], [g.TEXTURE_MAG_FILTER, g.LINEAR]]) g.texParameteri(g.TEXTURE_2D, k, v);
  return { texture: tex, bind(loc) {
    const unit = r.contextState.newTextureIndex();
    g.activeTexture(g.TEXTURE0 + unit);
    g.bindTexture(g.TEXTURE_2D, tex);
    if (loc !== -1 && loc != null) g.uniform1i(loc, unit);
  }, destroy() { g.deleteTexture(tex); } };
}

// The renderer's draw shows a pass's output to later passes only on the next frame (it
// flips every buffer after the last pass), so multi-pass effects (blurs, glows) are empty
// on a single frame and lag a frame in video. This draw flips each buffer as soon as its
// pass has written it and binds the buffers again before every pass, as ISF intends.
function drawPasses(r, dest) {
  const g = r.gl, state = r.contextState, passes = r.model.passes;
  // Size the buffers first: resizing leaves a buffer's texture bound on the active unit,
  // and a texture both bound for reading and drawn into is refused (INVALID_OPERATION).
  for (const pass of passes) {
    if (pass.target) pass.buffer.setSize(Math.max(1, Math.round(r.evaluateSize(dest, pass.width))), Math.max(1, Math.round(r.evaluateSize(dest, pass.height))));
  }
  g.unbindAll();
  state.reset();                      // pictures first (see prepare)
  r.program.use();
  r.setDateUniforms();
  const base = state.textureIndex;
  let last = null;
  passes.forEach((pass, i) => {
    r.setValue("PASSINDEX", i);
    state.textureIndex = base;
    for (const b of r.renderBuffers) {
      if (!b.name || !r.uniforms[b.name]) continue;
      b.readTexture().bind(r.program.getUniformLocation(b.name));
      r.setValue(`_${b.name}_imgSize`, [b.width || 1, b.height || 1]);
      r.setValue(`_${b.name}_imgRect`, [0, 0, 1, 1]);
      r.setValue(`_${b.name}_flip`, false);
    }
    if (pass.target) {
      const b = pass.buffer;
      g.bindFramebuffer(g.FRAMEBUFFER, b.fbo);
      g.framebufferTexture2D(g.FRAMEBUFFER, g.COLOR_ATTACHMENT0, g.TEXTURE_2D, b.writeTexture().texture, 0);
      r.setValue("RENDERSIZE", [b.width, b.height]);
      g.viewport(0, 0, b.width, b.height);
    } else {
      g.bindFramebuffer(g.FRAMEBUFFER, null);
      r.setValue("RENDERSIZE", [dest.width, dest.height]);
      g.viewport(0, 0, dest.width, dest.height);
    }
    g.drawArrays(g.TRIANGLES, 0, 6);
    if (pass.target) { pass.buffer.flip(); last = pass.buffer; } else last = null;
  });
  g.bindFramebuffer(g.FRAMEBUFFER, null);
  if (last) r.paintToScreen(dest, last);
}

export const problem = (id) => renderers.get(id)?.error || null;

// The effect drawn at w x h, at `time` seconds, from `input`: a canvas or picture (a
// filter's inputImage) or { inputImage, startImage, endImage } (a transition gets both
// pictures and params.progress). Returns a canvas to draw from right away (reused by the
// next call), or null while it loads.
export function apply(id, params, input, time, w, h) {
  const pictures = input && !input.tagName && !(input instanceof ImageBitmap) ? input : { inputImage: input };
  const r = renderers.get(id);
  if (!r) { prepare(id).catch(() => {}); return null; }
  if (r.error) return null;
  if (glCanvas.width !== w || glCanvas.height !== h) { glCanvas.width = w; glCanvas.height = h; }
  for (const i of info(id)?.inputs || []) {
    if (i.TYPE === "image") {   // uploaded by draw() itself (see prepare)
      const u = r.uniforms[i.NAME];
      if (u && pictures[i.NAME]) { u.value = pictures[i.NAME]; u.textureLoaded = false; }
      continue;
    }
    if (!(i.NAME in r.uniforms)) continue;
    let v = params?.[i.NAME] ?? defaults(id)[i.NAME];
    if (i.TYPE === "bool") v = v ? 1 : 0;
    if (v !== undefined) r.setValue(i.NAME, v);
  }
  r.startTime = Date.now() - time * 1000;   // the renderer reads its clock from Date.now(): set TIME to the film's time
  r.draw(glCanvas);
  return glCanvas;
}

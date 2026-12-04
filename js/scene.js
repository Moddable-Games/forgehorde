// Scene editor (Edit section, #scene[/<id>]): three.js's own editor (MIT) in a sandboxed frame
// (server/forge/scene_editor.py, plugins/three/host/forgehorde.js), for whole 3D scenes with
// PBR materials and HDR lighting. The frame has an opaque origin and never reaches /api:
// this page loads and saves scenes (/api/scenes), brings in models and PBR materials from the
// Gallery, names the lighting (Poly Haven HDRs installed by plugins/three/hdri.py), and keeps
// pictures and GLBs the frame makes in the Gallery.
import { el, get, send } from "./api.js";

const FRAME = "/scene-editor/editor/forgehorde.html";
const LIT_FRAME = "/scene-editor/editor/forgehorde-lit.html";
// directed-lighting's looks (src/presets.js); "" is its plain daylight
const LIT_LOOKS = [["", "daylight"], ["cyberpunk-wet", "Cyberpunk Wet"], ["golden-hour", "Golden Hour"],
  ["nordic-fog", "Nordic Fog"], ["cathedral-chiaroscuro", "Cathedral Chiaroscuro"], ["desert-cinema", "Desert Cinema"],
  ["overcast-archviz", "Overcast Archviz"], ["studio-neutral", "Studio Neutral"], ["bleach-bypass", "Bleach Bypass"],
  ["noir-chiaroscuro", "Noir Chiaroscuro"], ["anime-cel-bright", "Anime Cel Bright"], ["bioluminescent-twilight", "Bioluminescent Twilight"]];
const SETTINGS_KEY = "forge-scene-editor-settings";   // the editor's own settings (tone mapping, shortcuts)
const MATERIAL_TOOL = "pbr-maps";
const MAPS = ["basecolor", "normal", "roughness", "metallic", "ao", "height"];

let s = null;
let gen = 0;

function remembered() {
  try { return localStorage.getItem(SETTINGS_KEY); } catch { return null; }
}

function note(text, bad) {
  if (!s) return;
  s.ui.status.textContent = text;
  s.ui.status.classList.toggle("bad", !!bad);
}

export async function render(view, [sid]) {
  const mine = ++gen;
  s = { doc: null, frame: null, ready: null, saving: Promise.resolve(), waiting: new Map(), ui: {}, list: null, gallery: [] };
  const info = await get("/api/scenes");
  if (mine !== gen) return;
  s.list = info;
  view.append(layout(info));
  if (!info.installed) {
    note("The editor is not installed: run .venv/bin/python plugins/three/install.py, then reload.", true);
    return;
  }
  const onMessage = (e) => { if (s && (e.source === s.frame?.contentWindow || (s.lit && e.source === s.lit.contentWindow))) fromFrame(e.data || {}); };
  window.addEventListener("message", onMessage);
  await s.ready;
  if (mine !== gen) return;
  await open(sid || info.scenes[0]?.id || null);
  loadGallery();
  return () => { window.removeEventListener("message", onMessage); s = null; };
}

function layout(info) {
  const ui = s.ui;
  ui.pick = el("select", { "aria-label": "Scene", onchange: () => { location.hash = `#scene/${ui.pick.value}`; } });
  ui.name = el("input.scene-name", { type: "text", "aria-label": "Scene name", placeholder: "Scene name",
    onchange: () => { if (s.doc) { s.doc.name = ui.name.value.trim() || "Untitled scene"; save({}); } } });
  ui.lighting = el("select", { "aria-label": "Lighting", onchange: lightingChanged },
    info.lighting.map((c) => el("option", { value: c.id }, c.label)));
  ui.background = el("input", { type: "checkbox", onchange: lightingChanged });
  ui.blur = el("input", { type: "range", min: 0, max: 1, step: 0.05, value: 0, "aria-label": "Background blur", onchange: lightingChanged });
  ui.ground = el("select", { "aria-label": "Ground", onchange: lightingChanged },
    el("option", { value: "none" }, "No ground"), el("option", { value: "shadow" }, "Contact shadows"),
    el("option", { value: "floor" }, "HDR floor + shadows"));
  ui.tiling = el("input.scene-number", { type: "number", min: 0.25, max: 64, step: 0.25, value: 1, "aria-label": "Tiling",
    onchange: () => post({ type: "tiling", repeat: Number(ui.tiling.value) || 1 }) });
  ui.quality = el("select", { "aria-label": "Picture quality" },
    el("option", { value: "0" }, "Quick picture"), el("option", { value: "128" }, "Traced light, 128 samples"),
    el("option", { value: "512" }, "Traced light, 512 samples"),
    el("optgroup", { label: "Lit render (sky, sun shadows, fog, grade)" },
      LIT_LOOKS.map(([id, label]) => el("option", { value: `lit:${id}` }, `Lit: ${label}`))));
  ui.add = el("select", { "aria-label": "Add from the Gallery", onchange: addFromGallery },
    el("option", { value: "" }, "Add from the Gallery..."));
  ui.onto = el("select", { "aria-label": "Where a material goes" },
    el("option", { value: "new" }, "Material on a new sphere"), el("option", { value: "selected" }, "Material on the selected object"));
  ui.subject = el("input.scene-subject", { type: "text", "aria-label": "What the object is",
    placeholder: "What it is, e.g. a rusty vending machine" });
  ui.redrawModel = el("select", { "aria-label": "Redraw model" },
    el("option", { value: "flux2-klein-4b" }, "Klein 4B (faster)"), el("option", { value: "flux2-klein-9b" }, "Klein 9B (finer)"));
  ui.status = el("span.scene-status", {}, "");
  s.ready = new Promise((ok) => { s.readyOk = ok; });
  const settings = remembered();
  const hash = settings ? `#settings=${encodeURIComponent(btoa(unescape(encodeURIComponent(settings))))}` : "";
  s.frame = el("iframe.scene-frame", { src: FRAME + hash, title: "three.js editor",
    sandbox: "allow-scripts allow-modals allow-downloads allow-pointer-lock" });
  const bar = el("div.scene-bar", {},
    ui.pick, ui.name,
    el("button", { onclick: () => newScene() }, "New scene"),
    el("label.scene-field", {}, "Lighting ", ui.lighting),
    el("label.scene-field", {}, ui.background, " Show as background"),
    el("label.scene-field", {}, "Blur ", ui.blur),
    el("label.scene-field", {}, "Ground ", ui.ground),
    ui.add, ui.onto,
    el("label.scene-field", { title: "How many times textures repeat: the selected object's, or every object's" }, "Tiling ", ui.tiling),
    ui.quality,
    el("button", { onclick: () => keep("picture") }, "Keep picture"),
    el("button", { onclick: () => keep("model") }, "Keep GLB"),
    ui.subject, ui.redrawModel,
    el("button", { onclick: () => realistic(), title: "The selected object (or the scene) from four sides, redrawn as a photograph and painted back onto its texture" },
      "Make realistic"),
    ui.status);
  const credit = el("p.scene-credit", {}, "HDR lighting from ", el("a", { href: "https://polyhaven.com/hdris", target: "_blank", rel: "noopener" }, "Poly Haven"),
    " (CC0). Editor: ", el("a", { href: "https://threejs.org/editor/", target: "_blank", rel: "noopener" }, "three.js editor"), " (MIT).");
  fillPicker();
  return el("div.scene", {}, bar, s.frame, credit);
}

function fillPicker() {
  const ui = s.ui;
  ui.pick.replaceChildren(...(s.list.scenes.length ? s.list.scenes : [{ id: "", name: "No scenes yet" }])
    .map((d) => el("option", { value: d.id, selected: d.id === s.doc?.id }, d.name)));
}

function lightingOf(doc) {
  return doc?.lighting || { environment: "room", background: false, blur: 0, intensity: 1, ground: "shadow" };
}

function showLighting(l) {
  s.ui.lighting.value = l.environment;
  s.ui.background.checked = !!l.background;
  s.ui.blur.value = l.blur ?? 0;
  s.ui.ground.value = l.ground || "none";
}

async function open(id) {
  let doc = null;
  if (id) {
    try { doc = await get(`/api/scenes/${id}`); } catch (e) { note(e.message, true); }
  }
  if (!doc) doc = await send("PUT", "/api/scenes", { scene: { name: "Untitled scene", lighting: lightingOf(null) } });
  s.doc = doc;
  s.ui.name.value = doc.name;
  showLighting(lightingOf(doc));
  if (!s.list.scenes.some((d) => d.id === doc.id)) s.list.scenes.unshift(doc);
  fillPicker();
  post({ type: "open", project: doc.project || null, lighting: lightingOf(doc) });
  note(`Saved, revision ${doc.rev}`);
  if (location.hash !== `#scene/${doc.id}`) history.replaceState(null, "", `#scene/${doc.id}`);
}

async function newScene() {
  const doc = await send("PUT", "/api/scenes", { scene: { name: "Untitled scene", lighting: lightingOf(null) } });
  s.list.scenes.unshift(doc);
  location.hash = `#scene/${doc.id}`;
}

// One save at a time, each based on the revision the last one returned.
function save(change) {
  if (!s?.doc) return s?.saving;
  const doc = s.doc;
  s.saving = s.saving.then(async () => {
    const body = { id: doc.id, name: doc.name, lighting: doc.lighting, ...change };
    note("Saving...");
    try {
      const out = await send("PUT", "/api/scenes", { scene: body, base_rev: doc.rev });
      Object.assign(doc, { rev: out.rev, updated: out.updated, lighting: out.lighting, name: out.name });
      if (change.project) doc.project = change.project;
      note(`Saved, revision ${out.rev}`);
    } catch (e) {
      note(e.message.includes("changed since") ? "Changed elsewhere since you opened it: reload the page to see that version." : e.message, true);
    }
  });
  return s.saving;
}

function lightingChanged() {
  const l = { environment: s.ui.lighting.value, background: s.ui.background.checked, blur: Number(s.ui.blur.value), intensity: 1,
    ground: s.ui.ground.value };
  if (s.doc) s.doc.lighting = l;
  post({ type: "lighting", lighting: l });
  save({});
}

function post(message) {
  s.frame.contentWindow.postMessage(message, "*");
}

function fromFrame(m) {
  if (m.type === "ready" && m.lit) s.litOk?.(m);
  else if (m.type === "ready") s.readyOk();
  else if (m.type === "changed") save({ project: m.project });
  else if (m.type === "settings") { try { localStorage.setItem(SETTINGS_KEY, m.value); } catch { /* private window */ } }
  else if (m.type === "file") editorFile(m.name, m.blob);
  else if (["picture", "model", "camera", "lit", "realistic-views", "realistic-bake", "error"].includes(m.type)) {
    const wait = s.waiting.get(m.id);
    const whole = m.type.startsWith("realistic") || m.type === "camera";
    if (wait) { s.waiting.delete(m.id); m.type === "error" ? wait.no(new Error(m.message)) : wait.ok(whole ? m : m.blob); }
    else if (m.type === "error") note(m.message, true);
  }
}

function ask(type, extra) {
  const id = Math.random().toString(36).slice(2);
  return new Promise((ok, no) => { s.waiting.set(id, { ok, no }); post({ type, id, ...extra }); });
}

// The editor's own exports and renders: PNGs and GLBs are kept in the Gallery, anything
// else (project JSON, glTF, OBJ, USDZ...) is downloaded.
async function editorFile(name, blob) {
  const ext = name.split(".").pop().toLowerCase();
  if (ext === "png" || ext === "glb") return publish(ext === "png" ? { picture: blob } : { model: blob });
  const a = el("a", { href: URL.createObjectURL(blob), download: name });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 30000);
}

async function keep(what) {
  try {
    const samples = Number(s.ui.quality.value);
    note(what !== "picture" ? "Writing the GLB..." : samples ? `Tracing light (${samples} samples): this takes a while...` : "Drawing the picture...");
    if (what === "picture" && s.ui.quality.value.startsWith("lit:")) {
      note("Lighting the scene (WebGPU)...");
      await publish({ picture: await litPicture(s.ui.quality.value.slice(4), 1920) });
    } else if (what === "picture") {
      await publish({ picture: await ask("picture", { long: 1920, samples }) });
    } else {
      // a GLB is kept with a picture of the scene: the Gallery shows the picture and lists the
      // GLB with it (it has no item of its own for models)
      const model = await ask("model", {});
      await publish({ picture: await ask("picture", { long: 1024 }), model });
    }
  } catch (e) {
    note(e.message, true);
  }
}

// The Lit render runs three.js r187 with directed-lighting in a frame of its own (the editor is
// r169): the editor frame hands over the scene as a GLB and its camera, the Lit frame sends back
// the picture. The Lit frame is made on first use and kept, hidden, while the page is open.
async function litFrame() {
  if (!s.litReady) {
    s.litReady = new Promise((ok) => { s.litOk = ok; });
    s.lit = el("iframe.scene-lit", { src: LIT_FRAME, title: "Lit render", "aria-hidden": "true", tabindex: "-1",
      sandbox: "allow-scripts" });
    s.frame.after(s.lit);
  }
  const ready = await s.litReady;
  if (!ready.webgpu) throw new Error("the Lit render needs WebGPU (current Chrome or Edge)");
  return s.lit;
}

async function litPicture(look, long) {
  const frame = await litFrame();
  const { camera, aspect } = await ask("camera", {});
  const glb = await ask("model", {});
  const width = aspect >= 1 ? long : Math.round(long * aspect), height = aspect >= 1 ? Math.round(long / aspect) : long;
  const id = Math.random().toString(36).slice(2);
  return await new Promise((ok, no) => {
    s.waiting.set(id, { ok, no });
    frame.contentWindow.postMessage({ type: "render", id, glb, camera, look, width, height }, "*");
  });
}

async function publish(parts) {
  await save({});
  const form = new FormData();
  for (const [k, v] of Object.entries(parts)) form.append(k, v, k === "picture" ? "scene.png" : "scene.glb");
  const r = await fetch(`/api/scenes/${s.doc.id}/render`, { method: "POST", body: form, credentials: "same-origin" });
  if (!r.ok) { note(`Could not keep it: ${r.status}`, true); return; }
  const out = await r.json();
  s.ui.status.replaceChildren("Kept in the Gallery: ", el("a", { href: `#gallery/${out.job}` }, out.files[0]));
  s.ui.status.classList.remove("bad");
}

// ---- low-poly to realistic ---------------------------------------------------------------
// The frame draws the object from four sides into one picture; FLUX.2 Klein redraws that
// picture as a photograph (the Generate tool, the picture as its reference, so the four views
// stay alike); the frame paints the redrawn views back onto the object's texture.

const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms));

async function finished(jobId, what) {
  for (;;) {
    const job = await get(`/api/jobs/${jobId}`);
    if (job.status === "done") return job;
    if (["failed", "error", "cancelled"].includes(job.status)) throw new Error(`${what}: ${job.error || job.status}`);
    note(`${what}: ${job.status === "queued" ? "waiting its turn in the queue" : "working"}...`);
    await sleep(3000);
  }
}

async function realistic() {
  const subject = s.ui.subject.value.trim();
  if (!subject) { note("Say what the object is first (the box before Make realistic).", true); s.ui.subject.focus(); return; }
  try {
    note("Drawing four views...");
    const views = await ask("realistic-views", {});
    const up = await fetch("/api/uploads", { method: "POST", credentials: "same-origin", body: views.blob });
    if (!up.ok) throw new Error(`upload: ${up.status}`);
    const ref = (await up.json()).id;
    const prompt = `Use the picture as the exact layout: four views of the same ${subject}, front and right side on top, back and left side below, ` +
      "each in the same square, at the same angle, with the same outline, size and position. Redraw all four as one real object photographed: " +
      "photorealistic materials, fine surface detail and wear, soft even studio light with no strong shadows or highlights, plain mid-grey background.";
    const run = await send("POST", "/api/tools/image-models/run", {
      inputs: { prompt, model: s.ui.redrawModel.value, reference: ref, shape: "square", seed: 7 },
      collection: "Scene editor: make realistic", label: `${views.name}: ${subject}`.slice(0, 80) });
    const job = await finished(run.id, "Redrawing as a photograph");
    const file = (job.result?.files || []).find((f) => /\.png$/i.test(f));
    if (!file) throw new Error("the redraw made no picture");
    const redrawn = await fetchBlob(`/api/outputs/${job.id}/${file}`);
    note("Painting it onto the model...");
    const baked = await ask("realistic-bake", { blob: redrawn });
    // kept in the Gallery: the painted model from the same four sides, with its GLB
    await save({});
    const form = new FormData();
    form.append("picture", baked.after, "scene.png");
    form.append("model", await ask("model", {}), "scene.glb");
    const kept = await fetch(`/api/scenes/${s.doc.id}/render`, { method: "POST", body: form, credentials: "same-origin" });
    const keptJob = kept.ok ? (await kept.json()).job : null;
    s.ui.status.replaceChildren(`Painted ${baked.painted} mesh${baked.painted === 1 ? "" : "es"}` +
      (baked.skipped.length ? ` (no UVs, left as they were: ${baked.skipped.join(", ")})` : "") + ". Redraw: ",
      el("a", { href: `#gallery/${job.id}` }, "views redrawn"),
      keptJob ? el("span", {}, ", painted model: ", el("a", { href: `#gallery/${keptJob}` }, "kept with its GLB")) : "");
    s.ui.status.classList.remove("bad");
  } catch (e) {
    note(e.message, true);
  }
}

// ---- the Gallery: models (GLB) and PBR materials -------------------------------------

async function loadGallery() {
  try {
    const items = await get("/api/gallery");
    // GLBs are files kept with a Gallery item (its parts), never items of their own
    const models = items.flatMap((i) => [i, ...(i.parts || [])].filter((p) => (p.kind === "model" || /\.glb$/i.test(p.file || "")))
      .map((p) => ({ ...i, file: p.file, url: p.url || `/api/outputs/${i.job}/${p.file}` })))
      .filter((m, k, all) => all.findIndex((n) => n.job === m.job && n.file === m.file) === k);
    const materials = items.filter((i) => i.tool === MATERIAL_TOOL);
    s.gallery = [...materials, ...models];
    const ui = s.ui;
    ui.add.replaceChildren(el("option", { value: "" }, "Add from the Gallery..."),
      materials.length ? el("optgroup", { label: "PBR materials" }, materials.map((i) => el("option", { value: `${i.job}/${i.file}` }, i.title || i.label || i.job))) : null,
      models.length ? el("optgroup", { label: "Models" }, models.map((i) => el("option", { value: `${i.job}/${i.file}` }, i.title || i.label || i.file))) : null);
    if (!materials.length && !models.length) ui.add.append(el("option", { value: "", disabled: true }, "No models or materials yet"));
  } catch (e) {
    note(`Gallery: ${e.message}`, true);
  }
}

async function fetchBlob(url) {
  const r = await fetch(url, { credentials: "same-origin" });
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return r.blob();
}

async function addFromGallery() {
  const value = s.ui.add.value;
  s.ui.add.value = "";
  const item = s.gallery.find((i) => `${i.job}/${i.file}` === value);
  if (!item) return;
  try {
    if (item.tool === MATERIAL_TOOL) {
      note("Loading the material...");
      const job = await get(`/api/jobs/${item.job}`);
      const files = job.result?.files || [];
      const maps = {};
      await Promise.all(MAPS.map(async (k) => {
        const f = files.find((n) => n === `${k}.png`);
        if (f) maps[k] = await fetchBlob(`/api/outputs/${item.job}/${f}`);
      }));
      post({ type: "material", name: item.title || item.label || `PBR material ${item.job}`, maps, onto: s.ui.onto.value });
    } else {
      note("Loading the model...");
      const blob = await fetchBlob(item.url);
      post({ type: "import", files: [new File([blob], item.file, { type: "model/gltf-binary" })] });
    }
    note("Added");
  } catch (e) {
    note(e.message, true);
  }
}

// Design editor (Edit section, #design[/<id>]): our own editor for posters, social cards
// and other graphics, drawn with CanvasKit (Skia) so the page matches every export (the
// server draws PNG, PDF, print PDF, SVG and PSD with the same engine). A design is the
// master copy: pictures from the Gallery, text in real fonts, shapes, traced vectors,
// each a layer with opacity, blend and effects. Designs are saved on the server
// (/api/designs) like the other editors' documents, so a person here and an agent with a
// key work on the same design; each save carries the revision it started from.
import { el, get, send } from "./api.js";
import * as D from "./design/doc.js";
import * as K from "./design/draw.js";
import * as C from "./design/comic.js";
import * as BL from "./design/balloon.js";
import * as ISF from "./fx/isf.js";
import * as FX from "./fx/controls.js";
import { toolButton } from "./use-tool.js";

const POLL_MS = 4000;
const IMPORT_KEY = "forge-design-import";

// From the Gallery: a new design the size of the picture, holding it as its first layer.
export function openInDesign(src, name) {
  try { sessionStorage.setItem(IMPORT_KEY, JSON.stringify({ src, name })); } catch { /* storage off */ }
  location.hash = "#design/import";
}
const HANDLE = 7;          // handle size in screen pixels
const SNAP = 6;            // snap distance in screen pixels

let s = null;
let gen = 0;

export async function render(view, [did]) {
  const mine = ++gen;
  s = {
    doc: null, page: null, sel: null, presets: null, fonts: [], gallery: [], checks: [], templates: [], brands: [],
    zoom: null, ox: 0, oy: 0, undo: [], redo: [], dirty: false, warned: false, drag: null,
    surface: null, raf: 0, proof: null, proofOn: false, guides: [], clip: null, ui: {},
  };
  view.append(layout());
  K.whenLoaded(() => { fixTextHeights(); schedule(); });
  ISF.catalogue().then(() => { if (s) drawInspector(); }).catch(() => {});
  try {
    await K.canvasKit();
    const [presets, fonts, templates, brands] = await Promise.all([get("/api/design-presets"), get("/api/fonts"),
      get("/api/designs/templates").catch(() => []), get("/api/brands").catch(() => [])]);
    if (mine !== gen) return;
    Object.assign(s, { presets, fonts, templates, brands });
    fillMenus();
    makeSurface();
    if (did === "import") await fromPicture(mine);
    else if (did) await open(did, mine);
    else await openLatestOrBlank(mine);
  } catch (e) {
    if (mine !== gen) return;
    note(e.message, true);
  }
  loadBin(mine);
  const sizer = new ResizeObserver(() => { makeSurface(); fit(false); });
  sizer.observe(s.ui.stage);
  const poll = setInterval(checkServer, POLL_MS);
  const keys = (e) => onKey(e);
  const paste = (e) => onPaste(e);
  const unload = (e) => { if (s.dirty) { e.preventDefault(); e.returnValue = ""; } };
  document.addEventListener("keydown", keys);
  document.addEventListener("paste", paste);
  window.addEventListener("beforeunload", unload);
  return () => {
    gen++;
    clearInterval(poll);
    sizer.disconnect();
    cancelAnimationFrame(s.raf);
    s.surface?.delete();
    s.proof?.img?.delete();
    K.whenLoaded(() => {});
    document.removeEventListener("keydown", keys);
    document.removeEventListener("paste", paste);
    window.removeEventListener("beforeunload", unload);
  };
}

// ---- documents: open, save, follow the server -------------------------------------------

const page = () => s.doc.pages.find((p) => p.id === s.page) || s.doc.pages[0];
const selected = () => (s.sel ? D.find(page(), s.sel) : null);

async function open(did, mine = gen) {
  const doc = D.fromJson(await get(`/api/designs/${did}`));
  if (mine === gen) setDoc(doc);
}

async function openLatestOrBlank(mine) {
  const list = await get("/api/designs");
  if (mine !== gen) return;
  if (list.length) {
    await open(list[0].id, mine);
    if (mine === gen) history.replaceState(null, "", `#design/${list[0].id}`);
  } else setDoc(D.blank(null, s.presets));
}

async function fromPicture(mine) {
  let got = null;
  try { got = JSON.parse(sessionStorage.getItem(IMPORT_KEY) || "null"); sessionStorage.removeItem(IMPORT_KEY); } catch { /* storage off */ }
  if (!got) { await openLatestOrBlank(mine); return; }
  const [w, h] = await sizeOf(got.src);
  if (mine !== gen) return;
  const doc = D.blank(null, s.presets);
  doc.name = (got.name || "Picture").slice(0, 80);
  Object.assign(doc.pages[0], { name: "Picture", width: w, height: h });
  doc.pages[0].layers.push(D.newLayer("image", doc.pages[0], { src: got.src, name: doc.name, w, h }));
  setDoc(doc);
  history.replaceState(null, "", "#design");
  note("A new design from the picture, at its own size. Save to keep it.");
}

function setDoc(doc, keepPlace = false) {
  const pageId = keepPlace && doc.pages.some((p) => p.id === s.page) ? s.page : doc.pages[0].id;
  Object.assign(s, { doc, page: pageId, dirty: false, warned: false, proofOn: false });
  if (!keepPlace) Object.assign(s, { sel: null, undo: [], redo: [], zoom: null });
  if (s.sel && !selected()) s.sel = null;
  s.checks = [];
  fixTextHeights();
  fit(!keepPlace);
  drawAll();
  refreshList();
  if (doc.id) runCheck();
}

// Effect layers are drawn in the browser (WebGL); the server's exports need them as
// pictures, so each one changed since its last picture is drawn at up to 4096 px and
// uploaded as its "baked" picture before saving.
async function bakeEffects() {
  for (const pg of s.doc.pages) {
    for (const [i, l] of (pg.layers || []).entries()) {
      if (l.type !== "effect") continue;
      Object.assign(l, { x: 0, y: 0, w: +pg.width, h: +pg.height });
      const key = await hash(K.effectKey(pg, i));
      if (l.baked && l.baked_key === key) continue;
      await ISF.prepare(l.plugin);
      const scale = Math.min(4, 4096 / Math.max(+pg.width, +pg.height));
      const fx = K.effectPixels(pg, i, scale);
      if (!fx) throw new Error(`The effect ${l.name || l.plugin} is still loading: save again in a moment.`);
      const blob = await new Promise((ok) => fx.canvas.toBlob(ok, "image/png"));
      const r = await fetch("/api/uploads", { method: "POST", credentials: "same-origin", body: blob });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
      l.baked = `upload:${(await r.json()).id}`;
      l.baked_key = key;
    }
  }
}

async function hash(text) {
  const d = await crypto.subtle.digest("SHA-1", new TextEncoder().encode(text));
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

async function save(asCopy = false) {
  try { await bakeEffects(); } catch (e) { note(e.message, true); return false; }
  const body = D.toJson(s.doc);
  if (asCopy) { delete body.id; body.name = `${s.doc.name} (copy)`; }
  try {
    const saved = await send("PUT", "/api/designs", { design: body, base_rev: asCopy ? null : s.doc.rev });
    Object.assign(s.doc, { id: saved.id, rev: saved.rev, name: saved.name, by: saved.by,
      description: saved.description, set: saved.set, tags: saved.tags, commercial: saved.commercial });
    // ids the server gave new pages and layers
    saved.pages.forEach((p, i) => { if (s.doc.pages[i]) s.doc.pages[i].id = p.id; });
    if (!s.doc.pages.some((p) => p.id === s.page)) s.page = s.doc.pages[0].id;
    s.dirty = false;
    history.replaceState(null, "", `#design/${saved.id}`);
    note(`Saved (revision ${saved.rev}).`);
    refreshList();
    drawBar();
    runCheck();
    return true;
  } catch (e) {
    if (/changed since you opened it/.test(e.message)) conflict();
    else note(e.message, true);
    return false;
  }
}

function conflict() {
  note("Someone else saved this design after you opened it.", true,
    el("button.small", { type: "button", onclick: () => open(s.doc.id).then(() => note("Reloaded their version.")) }, "Load theirs (drops your changes)"),
    el("button.small", { type: "button", onclick: () => save(true) }, "Save yours as a copy"));
}

// Another editor (a person, or an agent through the API) saved: follow it, or warn.
async function checkServer() {
  if (!s.doc?.id || s.drag || document.hidden) return;
  const list = await get("/api/designs").catch(() => null);
  const theirs = list?.find((x) => x.id === s.doc.id);
  if (!theirs || theirs.rev <= s.doc.rev) return;
  if (s.dirty) {
    if (!s.warned) conflict();
    s.warned = true;
    return;
  }
  setDoc(D.fromJson(await get(`/api/designs/${s.doc.id}`)), true);
  note(`Updated: ${theirs.by} saved revision ${theirs.rev}.`);
}

// The saved designs, grouped by set (sets in name order, newest design first in each; designs
// in no set last). The sets also fill the Details panel's suggestions.
async function refreshList() {
  const list = await get("/api/designs").catch(() => []);
  const option = (x) => el("option", { value: x.id, selected: x.id === s.doc?.id }, x.name);
  const sets = [...new Set(list.map((x) => x.set).filter(Boolean))].sort((a, b) => a.localeCompare(b));
  s.ui.list.replaceChildren(el("option", { value: "" }, list.length ? "Open a design..." : "No saved designs yet"),
    ...(sets.length ? [...sets.map((set) => el("optgroup", { label: set }, list.filter((x) => x.set === set).map(option))),
      list.some((x) => !x.set) ? el("optgroup", { label: "In no set" }, list.filter((x) => !x.set).map(option)) : null]
      : list.map(option)));
  s.ui.sets.replaceChildren(...sets.map((set) => el("option", { value: set })));
}

// ---- details: the words about a design (description, set, tags, template) -------------------------
// Kept with the design; Keep in Gallery files the export under the set (else Designs) with the
// name, description and tags already filled in for Curate.

const splitTags = (v) => v.split(",").map((t) => t.trim()).filter(Boolean);

function detailsPanel() {
  const u = s.ui;
  const set = (key, value) => { s.doc[key] = value; touch(); u.detailsBtn.textContent = detailsLabel(); };
  u.description = el("textarea", { rows: 2, maxlength: 4000, "aria-label": "Description",
    placeholder: "What it is for, where it will be used", oninput: (e) => set("description", e.target.value) });
  u.set = el("input", { list: "design-sets", maxlength: 80, "aria-label": "Set",
    placeholder: "for example Issue 1, Places posters", oninput: (e) => set("set", e.target.value.trim()) });
  u.tags = el("input", { list: "curate-tags", "aria-label": "Tags", placeholder: "Comma between tags",
    onchange: (e) => set("tags", splitTags(e.target.value)) });
  u.template = el("input", { type: "checkbox", onchange: (e) => set("template", e.target.checked) });
  u.commercial = el("input", { type: "checkbox", onchange: (e) => set("commercial", e.target.checked) });
  u.sets = el("datalist", { id: "design-sets" });
  const tags = el("datalist", { id: "curate-tags" });
  get("/api/gallery/tags").then((list) => tags.append(...list.map((t) => el("option", { value: t.tag })))).catch(() => {});
  return el("div.design-details", { hidden: true },
    el("label.field.design-details-wide", {}, el("span.label", {}, "Description"), u.description),
    el("label.field", {}, el("span.label", {}, "Set"), u.set),
    el("label.field", {}, el("span.label", {}, "Tags"), u.tags),
    el("label.design-details-check", {}, u.template, " Offer as a template (in New design)"),
    el("label.design-details-check", {}, u.commercial, " For commercial use (exports warn about pictures from non-commercial models)"),
    el("div.design-details-foot.design-details-wide", {},
      el("p.design-hint", {}, "Saved with the design. Keep in Gallery files its exports in the set as their collection (Designs when there is none), titled, described and tagged from here."),
      el("button.small", { type: "button", onclick: () => showDetails(false) }, "Done")),
    u.sets, tags);
}

const detailsLabel = () => (s.doc?.set ? `Details (${s.doc.set})` : "Details");

function showDetails(open) {
  const u = s.ui;
  u.details.hidden = !open;
  u.detailsBtn.setAttribute("aria-expanded", String(open));
  if (open) u.description.focus();
}

function fillDetails() {
  const u = s.ui;
  if (!s.doc || u.details.contains(document.activeElement)) return;
  u.description.value = s.doc.description || "";
  u.set.value = s.doc.set || "";
  u.tags.value = (s.doc.tags || []).join(", ");
  u.template.checked = !!s.doc.template;
  u.commercial.checked = !!s.doc.commercial;
  u.detailsBtn.textContent = detailsLabel();
}

async function pickDesign(id) {
  if (!id || id === s.doc.id) return;
  if (s.dirty) {
    note("Unsaved changes.", true,
      el("button.small", { type: "button", onclick: () => { s.dirty = false; pickDesign(id); } }, "Open anyway (drops them)"));
    s.ui.list.value = s.doc.id || "";
    return;
  }
  await open(id);
  history.replaceState(null, "", `#design/${id}`);
}

function newDesign(presetId) {
  if (presetId.startsWith("tpl:")) { fromTemplate(presetId.slice(4)); return; }
  const preset = s.presets.presets.find((p) => p.id === presetId);
  if (!preset) return;
  setDoc(D.blank(preset, s.presets));
  s.doc.name = preset.name;
  drawBar();
  history.replaceState(null, "", "#design");
  note("New design. Name it and fill in its details (or close them), then add text, shapes or pictures from the left.");
  showDetails(true);
  s.ui.name.select();
}

// ---- layout -------------------------------------------------------------------------------
// bar / pages / add + pictures + layers | stage | inspector

function layout() {
  const u = s.ui;
  u.list = el("select", { "aria-label": "Open a design", onchange: (e) => pickDesign(e.target.value) });
  u.name = el("input.design-name", { "aria-label": "Design name", oninput: (e) => { s.doc.name = e.target.value; touch(); } });
  u.detailsBtn = el("button.small", { type: "button", "aria-expanded": "false", title: "Description, set, tags, template",
    onclick: () => showDetails(u.details.hidden) }, "Details");
  u.details = detailsPanel();
  u.newMenu = el("select", { "aria-label": "New design", onchange: (e) => { newDesign(e.target.value); e.target.value = ""; } });
  u.addPage = el("select", { "aria-label": "Add a page", onchange: (e) => { addPage(e.target.value); e.target.value = ""; } });
  u.format = el("select", { "aria-label": "Export format" });
  u.psd = el("input", { type: "file", accept: ".psd,image/vnd.adobe.photoshop", hidden: true,
    onchange: (e) => { if (e.target.files[0]) importPsd(e.target.files[0]); e.target.value = ""; } });
  u.picture = el("input", { type: "file", accept: "image/png,image/jpeg,image/webp,image/gif", hidden: true,
    onchange: (e) => { if (e.target.files[0]) addFile(e.target.files[0]); e.target.value = ""; } });
  u.status = el("span.design-status", { role: "status" });
  u.pages = el("div.design-pages", { role: "tablist", "aria-label": "Pages" });
  u.zoomLabel = el("span.design-zoom");
  u.canvas = el("canvas.design-canvas");
  // the status sits over the stage, so a message never moves the canvas under the pointer
  u.stage = el("div.design-stage", {}, u.canvas, u.status);
  u.layers = el("ol.design-layers", { "aria-label": "Layers" });
  u.search = el("input", { type: "search", placeholder: "Search pictures", "aria-label": "Search pictures", oninput: drawBin });
  u.bin = el("div.design-bin-list");
  u.inspector = el("aside.design-inspector", { "aria-label": "Inspector" });
  bindStage();
  return el("div.design", {},
    el("div.design-bar", {}, u.list, u.name, u.detailsBtn, u.newMenu,
      el("button.small", { type: "button", onclick: () => u.psd.click(), title: "Open a Photoshop file as a new design" }, "Open PSD"), u.psd,
      el("button.small", { type: "button", onclick: () => undo(true), title: "Undo (Cmd-Z)" }, "Undo"),
      el("button.small", { type: "button", onclick: () => undo(false), title: "Redo (Shift-Cmd-Z)" }, "Redo"),
      el("span.design-spacer"),
      u.format,
      el("button.small", { type: "button", onclick: () => exportAs(false), title: "Save, then download the file" }, "Download"),
      el("button.small", { type: "button", onclick: () => exportAs(true), title: "Save, then keep the file in the Gallery, in the design's set (Designs when it has none)" }, "Keep in Gallery"),
      el("button.small", { type: "button", onclick: animate, title: "Open this page in the Video editor, each layer a clip of its own, to move it and export a video or a GIF" }, "Animate"),
      el("button.small.primary", { type: "button", onclick: () => save(), title: "Save (Cmd-S)" }, "Save")),
    u.details,
    el("div.design-pagebar", {}, u.pages, u.addPage,
      el("span.design-spacer"),
      el("button.small", { type: "button", onclick: toggleProof, title: "How the colours will print (CMYK), from the saved design" }, "Print colours"),
      el("button.small", { type: "button", onclick: () => fit(true), title: "Fit the page in view (0)" }, "Fit"),
      el("button.small", { type: "button", onclick: () => zoomTo(1), title: "One point per screen pixel (1)" }, "100 %"),
      u.zoomLabel),
    el("div.design-main", {},
      el("section.design-side", { "aria-label": "Add" },
        el("div.design-add", {},
          el("button.small", { type: "button", onclick: () => add("text") }, "Text"),
          el("button.small", { type: "button", onclick: () => add("shape", { shape: "rect" }) }, "Rectangle"),
          el("button.small", { type: "button", onclick: () => add("shape", { shape: "ellipse" }) }, "Ellipse"),
          el("button.small", { type: "button", onclick: () => add("shape", { shape: "line", stroke: "#111111", stroke_width: 4, fill: null }) }, "Line"),
          el("button.small", { type: "button", onclick: () => u.picture.click(), title: "A picture from this computer" }, "Picture file"), u.picture,
          el("button.small", { type: "button", onclick: () => add("effect"), title: "Weather, glitch, halftone... over everything below it" }, "Effect"),
          el("button.small", { type: "button", onclick: () => add("panel"), title: "A comic panel: a framed picture you can pan, zoom, swap and redraw" }, "Panel"),
          el("button.small", { type: "button", onclick: () => add("balloon"), title: "A speech balloon: drag the dot at its tail's tip onto the speaker" }, "Balloon"),
          el("button.small", { type: "button", onclick: () => add("balloon", { shape: "caption" }), title: "A caption box for narration" }, "Caption"),
          el("button.small", { type: "button", onclick: () => addSfx(), title: "A sound effect: big outlined lettering" }, "Sound effect")),
        el("h3.design-head", {}, "Layers"), u.layers,
        el("h3.design-head", {}, "Gallery pictures"), u.search, u.bin),
      u.stage,
      u.inspector));
}

function fillMenus() {
  const groups = {};
  for (const p of s.presets.presets) (groups[p.group] ||= []).push(p);
  const menu = (first) => [el("option", { value: "" }, first),
    ...Object.entries(groups).map(([g, ps]) => el("optgroup", { label: g },
      ps.map((p) => el("option", { value: p.id }, `${p.name} (${D.sizeLabel(p)})`))))];
  const tpl = s.templates.length ? [el("optgroup", { label: "From a template (in the chosen brand kit)" },
    s.templates.map((t) => el("option", { value: `tpl:${t.id}` }, `${t.name}${t.about ? ` (${t.about})` : ""}`)))] : [];
  s.ui.newMenu.replaceChildren(...menu("New design..."), ...tpl);
  s.ui.addPage.replaceChildren(...menu("Add a page..."));
  s.ui.format.replaceChildren(...Object.entries(s.presets.formats).map(([k, label]) => el("option", { value: k }, label)));
}

function note(text, bad = false, ...actions) {
  s.ui.status.className = "design-status" + (bad ? " bad" : "");
  s.ui.status.replaceChildren(text, ...actions);
}

function touch() {
  s.dirty = true;
  s.proofOn = false;
  s.ui.status.className = "design-status";
  s.ui.status.textContent = "Unsaved changes";
}

// Every edit goes through here: one undo step, then redraw. panels: false while dragging
// a slider, so the inspector is not rebuilt under the pointer.
function change(fn, panels = true) {
  remember();
  fn();
  fixTextHeights();
  touch();
  if (panels) drawAll(); else { drawLayers(); schedule(); }
}

function remember() {
  s.undo.push(JSON.stringify(D.toJson(s.doc)));
  if (s.undo.length > 100) s.undo.shift();
  s.redo = [];
}

function undo(back = true) {
  const from = back ? s.undo : s.redo, to = back ? s.redo : s.undo;
  if (!from.length) return;
  to.push(JSON.stringify(D.toJson(s.doc)));
  const keep = { id: s.doc.id, rev: s.doc.rev, by: s.doc.by };
  s.doc = Object.assign(D.fromJson(JSON.parse(from.pop())), keep);
  if (!s.doc.pages.some((p) => p.id === s.page)) s.page = s.doc.pages[0].id;
  if (s.sel && !selected()) s.sel = null;
  touch();
  drawAll();
}

// Text boxes are as tall as their words (the server measures the same way).
function fixTextHeights() {
  for (const pg of s.doc?.pages || []) {
    for (const l of D.walk(pg.layers)) {
      if (l.type !== "text") continue;
      const h = K.textHeight(l);
      if (h != null && Math.abs(h - l.h) > 0.01) l.h = h;
    }
  }
}

function drawAll() {
  drawBar();
  drawLayers();
  drawInspector();
  schedule();
}

function drawBar() {
  const u = s.ui;
  if (document.activeElement !== u.name) u.name.value = s.doc.name;
  fillDetails();
  u.pages.replaceChildren(...s.doc.pages.map((pg) => el("button.small.design-page" + (pg.id === s.page ? ".on" : ""), {
    type: "button", role: "tab", "aria-selected": String(pg.id === s.page), title: D.sizeLabel(pg),
    onclick: () => { s.page = pg.id; s.sel = null; s.proofOn = false; fit(true); drawAll(); } }, pg.name)));
}

// ---- the stage: CanvasKit surface, view, frame ------------------------------------------------

function makeSurface() {
  const c = s.ui.canvas, dpr = window.devicePixelRatio || 1;
  const W = Math.max(1, Math.round(s.ui.stage.clientWidth * dpr)), H = Math.max(1, Math.round(s.ui.stage.clientHeight * dpr));
  if (s.surface && c.width === W && c.height === H) return;
  s.surface?.delete();
  c.width = W; c.height = H;
  K.canvasKit().then((ck) => {
    s.surface = ck.MakeWebGLCanvasSurface(c) || ck.MakeSWCanvasSurface(c);
    schedule();
  });
}

// zoom: CSS pixels per point; ox, oy: where the page's top left sits on the stage
function fit(force) {
  if (!s.doc) return;
  const pg = page(), st = s.ui.stage;
  if (!force && s.zoom) { schedule(); return; }
  const b = pg.print ? +pg.bleed : 0;
  const z = Math.min((st.clientWidth - 48) / (pg.width + 2 * b), (st.clientHeight - 48) / (pg.height + 2 * b));
  s.zoom = Math.max(0.02, z);
  s.ox = (st.clientWidth - pg.width * s.zoom) / 2;
  s.oy = (st.clientHeight - pg.height * s.zoom) / 2;
  schedule();
}

function zoomTo(z, cx = s.ui.stage.clientWidth / 2, cy = s.ui.stage.clientHeight / 2) {
  z = Math.min(32, Math.max(0.02, z));
  const px = (cx - s.ox) / s.zoom, py = (cy - s.oy) / s.zoom;
  s.zoom = z;
  s.ox = cx - px * z;
  s.oy = cy - py * z;
  schedule();
}

const toPage = (e) => {
  const r = s.ui.canvas.getBoundingClientRect();
  return [(e.clientX - r.left - s.ox) / s.zoom, (e.clientY - r.top - s.oy) / s.zoom];
};

function schedule() {
  if (s.raf) return;
  s.raf = requestAnimationFrame(() => { s.raf = 0; frame(); });
}

function cssColour(name, fallback) {
  const v = getComputedStyle(s.ui.stage).getPropertyValue(name).trim();
  return /^#[0-9a-f]{6}$/i.test(v) ? v : fallback;
}

function frame() {
  if (!s.surface || !s.doc) return;
  const CK = K.ck();
  const c = s.surface.getCanvas(), dpr = window.devicePixelRatio || 1, pg = page();
  const trash = [];
  const paint = (col, stroke = 0) => {
    const p = new CK.Paint(); trash.push(p);
    p.setAntiAlias(true); p.setColor(K.colour(col));
    if (stroke) { p.setStyle(CK.PaintStyle.Stroke); p.setStrokeWidth(stroke); }
    return p;
  };
  c.clear(K.colour(cssColour("--design-stage", "#1c1d22")));
  c.save();
  c.scale(dpr, dpr);
  c.save();
  c.translate(s.ox, s.oy);
  c.scale(s.zoom, s.zoom);
  const b = pg.print ? +pg.bleed : 0;
  // paper under the page, so see-through pages read as see-through
  c.drawRect([-b, -b, pg.width + b, pg.height + b], paint(pg.print ? "#ffffff" : "#d8d8de"));
  if (s.proofOn && s.proof?.img && s.proof.page === pg.id) {
    const img = s.proof.img;
    c.drawImageRectCubic(img, [0, 0, img.width(), img.height()], [0, 0, pg.width, pg.height], 1 / 3, 1 / 3, null);
  } else {
    c.save();
    c.clipRect([-b, -b, pg.width + b, pg.height + b], CK.ClipOp.Intersect, true);
    K.drawPage(c, pg, b);
    c.restore();
  }
  if (b) {   // the bleed: kept in print, cut off when trimmed
    const veil = paint(cssColour("--design-stage", "#1c1d22") + "99");
    c.drawRect([-b, -b, pg.width + b, 0], veil); c.drawRect([-b, pg.height, pg.width + b, pg.height + b], veil);
    c.drawRect([-b, 0, 0, pg.height], veil); c.drawRect([pg.width, 0, pg.width + b, pg.height], veil);
  }
  c.restore();
  // trim line and guides in screen space
  const L = s.ox, T = s.oy, R = s.ox + pg.width * s.zoom, B = s.oy + pg.height * s.zoom;
  c.drawRect([L, T, R, B], paint("#7f8696", 1));
  for (const g of s.guides) {
    if (g.x != null) c.drawLine(s.ox + g.x * s.zoom, T - 12, s.ox + g.x * s.zoom, B + 12, paint("#ff3fb4", 1));
    else c.drawLine(L - 12, s.oy + g.y * s.zoom, R + 12, s.oy + g.y * s.zoom, paint("#ff3fb4", 1));
  }
  const l = selected();
  if (l && !l.hidden) {
    const pts = corners(l).map(([x, y]) => [s.ox + x * s.zoom, s.oy + y * s.zoom]);
    // the outline as a closed polyline: this CanvasKit build has no mutable Path (PathBuilder instead)
    c.drawPoints(CK.PointMode.Polygon, [...pts, pts[0]].flat(), paint("#ff7a1a", 1.5));
    if (!l.locked && l.type !== "effect") {
      for (const [i, [x, y]] of handles(l).entries()) {
        if (i === 8) c.drawLine(...mid(pts[0], pts[1]), x, y, paint("#ff7a1a", 1));
        const r = HANDLE / 2;
        c.drawRect([x - r, y - r, x + r, y + r], paint("#ffffff"));
        c.drawRect([x - r, y - r, x + r, y + r], paint("#ff7a1a", 1.5));
      }
    }
  }
  c.restore();
  s.surface.flush();
  trash.forEach((o) => o.delete());
  s.ui.zoomLabel.textContent = `${Math.round(s.zoom * 100)} %`;
}

const mid = (a, b) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];

// a layer's box (a group's: its children's) and its four corners on the page
function boxOf(l) {
  return l.type === "group" ? { ...D.groupBox(l), rotate: 0 } : { x: +l.x, y: +l.y, w: +l.w, h: +l.h, rotate: +(l.rotate || 0) };
}

function toWorld(bx, lx, ly) {
  const a = bx.rotate * Math.PI / 180, cx = bx.x + bx.w / 2, cy = bx.y + bx.h / 2;
  const dx = lx - bx.w / 2, dy = ly - bx.h / 2;
  return [cx + dx * Math.cos(a) - dy * Math.sin(a), cy + dx * Math.sin(a) + dy * Math.cos(a)];
}

function toLocal(bx, px, py) {
  const a = -bx.rotate * Math.PI / 180, cx = bx.x + bx.w / 2, cy = bx.y + bx.h / 2;
  const dx = px - cx, dy = py - cy;
  return [dx * Math.cos(a) - dy * Math.sin(a) + bx.w / 2, dx * Math.sin(a) + dy * Math.cos(a) + bx.h / 2];
}

function corners(l) {
  const bx = boxOf(l);
  return [[0, 0], [bx.w, 0], [bx.w, bx.h], [0, bx.h]].map(([x, y]) => toWorld(bx, x, y));
}

// handle positions in screen pixels: corners 0-3, edges 4-7 (top, right, bottom, left), 8 rotate
const HANDLE_AT = [[0, 0], [1, 0], [1, 1], [0, 1], [0.5, 0], [1, 0.5], [0.5, 1], [0, 0.5]];
function handles(l) {
  const bx = boxOf(l);
  if (l.type === "group") return [];
  const out = HANDLE_AT.map(([fx, fy]) => toWorld(bx, fx * bx.w, fy * bx.h)).map(([x, y]) => [s.ox + x * s.zoom, s.oy + y * s.zoom]);
  const [tx, ty] = toWorld(bx, bx.w / 2, 0), [cx, cy] = toWorld(bx, bx.w / 2, bx.h / 2);
  const len = Math.hypot(tx - cx, ty - cy) || 1;
  out.push([s.ox + (tx + (tx - cx) / len * 24 / s.zoom) * s.zoom, s.oy + (ty + (ty - cy) / len * 24 / s.zoom) * s.zoom]);
  if (l.type === "text") { out[4] = out[6] = [NaN, NaN]; }       // text height follows its words
  if (l.type === "balloon") {
    if (l.tail) {                                                    // 9: the tail's tip
      const [x, y] = toWorld(bx, l.tail[0], l.tail[1]);
      out.push([s.ox + x * s.zoom, s.oy + y * s.zoom]);
    } else out.push([NaN, NaN]);
    for (const q of l.parts || []) {                                 // 10 on: each linked part's centre
      const [x, y] = toWorld(bx, q.x + q.w / 2, q.y + q.h / 2);
      out.push([s.ox + x * s.zoom, s.oy + y * s.zoom]);
    }
  }
  return out;
}

// ---- pointer: pick, move, resize, rotate, pan, zoom ----------------------------------------

function hit(px, py) {
  const list = page().layers;
  for (let i = list.length - 1; i >= 0; i--) {
    const l = list[i];
    if (l.hidden || l.locked || l.type === "effect") continue;   // an effect covers the page: pick it in the layers list
    const bx = boxOf(l);
    const [lx, ly] = toLocal(bx, px, py);
    const pad = 4 / s.zoom;
    if (lx >= -pad && ly >= -pad && lx <= bx.w + pad && ly <= bx.h + pad) return l;
    if (l.type === "balloon" && (l.parts || []).some((q) => lx >= q.x - pad && ly >= q.y - pad && lx <= q.x + q.w + pad && ly <= q.y + q.h + pad)) return l;
  }
  return null;
}

function handleAt(e) {
  const l = selected();
  if (!l || l.locked || l.type === "effect") return -1;
  const r = s.ui.canvas.getBoundingClientRect();
  const x = e.clientX - r.left, y = e.clientY - r.top;
  return handles(l).findIndex(([hx, hy]) => Math.abs(hx - x) <= HANDLE && Math.abs(hy - y) <= HANDLE);
}

function bindStage() {
  const c = s.ui.canvas;
  c.addEventListener("pointerdown", (e) => {
    if (!s.doc) return;
    c.setPointerCapture(e.pointerId);
    const [px, py] = toPage(e);
    if (e.button === 1 || e.altKey && e.shiftKey || s.space) {
      s.drag = { mode: "pan", x: e.clientX, y: e.clientY, ox: s.ox, oy: s.oy };
      return;
    }
    const h = handleAt(e);
    if (h >= 0) {
      const l = selected();
      remember();
      s.drag = { mode: h === 8 ? "rotate" : h === 9 ? "tail" : h >= 10 ? "part" : "resize", h, start: { ...boxOf(l), size: l.size }, px, py, changed: false };
      return;
    }
    const l = hit(px, py);
    s.sel = l?.id || null;
    s.proofOn = false;
    drawLayers();
    drawInspector();
    if (l) {
      remember();
      // a balloon's tail tip stays on its speaker while the balloon moves
      s.drag = { mode: "move", px, py, moved: false, tip: l.type === "balloon" && l.tail ? [l.x + l.tail[0], l.y + l.tail[1]] : null };
    }
    schedule();
  });
  c.addEventListener("pointermove", (e) => {
    const d = s.drag;
    if (!d) { c.dataset.cursor = handleAt(e) >= 0 ? "handle" : (s.doc && hit(...toPage(e)) ? "move" : ""); return; }
    if (d.mode === "pan") { s.ox = d.ox + e.clientX - d.x; s.oy = d.oy + e.clientY - d.y; schedule(); return; }
    const l = selected();
    if (!l) return;
    const [px, py] = toPage(e);
    if (d.mode === "move") {
      dragMove(l, d, px, py, e);
      if (d.tip) l.tail = [d.tip[0] - l.x, d.tip[1] - l.y];
    } else if (d.mode === "part") {                                  // a linked part, dragged by its centre
      const q = l.parts[d.h - 10], [lx, ly] = toLocal(boxOf(l), px, py);
      q.x = Math.round((lx - q.w / 2) * 10) / 10;
      q.y = Math.round((ly - q.h / 2) * 10) / 10;
      d.changed = true;
    } else if (d.mode === "tail") {
      l.tail = toLocal(boxOf(l), px, py).map((v) => Math.round(v * 10) / 10);
      d.changed = true;
    }
    else if (d.mode === "rotate") {
      const bx = boxOf(l), cx = bx.x + bx.w / 2, cy = bx.y + bx.h / 2;
      let a = Math.atan2(py - cy, px - cx) * 180 / Math.PI + 90;
      a = e.shiftKey ? Math.round(a / 15) * 15 : Math.round(a * 10) / 10;
      l.rotate = ((a + 540) % 360) - 180;
      d.changed = true;
    } else dragResize(l, d, px, py, e);
    touch();
    schedule();
  });
  const end = () => {
    const d = s.drag;
    s.drag = null;
    s.guides = [];
    if (d && d.mode !== "pan") {
      if (!d.moved && !d.changed) s.undo.pop();      // a click, not an edit
      else { fixTextHeights(); drawInspector(); drawLayers(); }
    }
    schedule();
  };
  c.addEventListener("pointerup", end);
  c.addEventListener("pointercancel", end);
  c.addEventListener("dblclick", () => {
    if (["text", "balloon"].includes(selected()?.type)) s.ui.inspector.querySelector("textarea")?.focus();
  });
  c.addEventListener("wheel", (e) => {
    e.preventDefault();
    if (e.ctrlKey || e.metaKey) {
      const r = c.getBoundingClientRect();
      zoomTo(s.zoom * Math.exp(-e.deltaY * 0.01), e.clientX - r.left, e.clientY - r.top);
    } else { s.ox -= e.deltaX; s.oy -= e.deltaY; schedule(); }
  }, { passive: false });
  s.ui.stage.addEventListener("dragover", (e) => { if (e.dataTransfer.types.includes("Files") || e.dataTransfer.types.includes("application/x-forge-picture")) e.preventDefault(); });
  s.ui.stage.addEventListener("drop", (e) => {
    e.preventDefault();
    const at = toPage(e);
    const pick = e.dataTransfer.getData("application/x-forge-picture");
    if (pick) {
      const target = panelAt(at);
      if (target) { change(() => { C.setPicture(target, JSON.parse(pick).src); s.sel = target.id; }); return; }
      addPicture(JSON.parse(pick).src, JSON.parse(pick).name, at); return;
    }
    for (const f of e.dataTransfer.files) {
      if (/\.psd$/i.test(f.name)) importPsd(f);
      else if (f.type.startsWith("image/")) addFile(f, at);
    }
  });
}

// Move by the pointer's travel since the press, snapping the box's edges and centre to
// the page's and to other layers' (Alt: no snapping).
function aabb(l) {
  const ps = corners(l), xs = ps.map((p) => p[0]), ys = ps.map((p) => p[1]);
  return [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
}

function dragMove(l, d, px, py, e) {
  const [l0, r0, t0, b0] = aabb(l);
  d.from ||= [l0, t0];                       // where the box began
  let tl = d.from[0] + px - d.px, tt = d.from[1] + py - d.py;
  s.guides = [];
  if (!e.altKey) {
    const pg = page();
    const xs = [0, pg.width / 2, pg.width], ys = [0, pg.height / 2, pg.height];
    for (const o of pg.layers) {
      if (o === l || o.hidden) continue;
      const [ol, or, ot, ob] = aabb(o);
      xs.push(ol, (ol + or) / 2, or);
      ys.push(ot, (ot + ob) / 2, ob);
    }
    const snap = (pos, size, lines) => {
      let best = null;
      for (const edge of [0, size / 2, size]) {
        for (const g of lines) {
          const off = g - (pos + edge);
          if (Math.abs(off) * s.zoom <= SNAP && (!best || Math.abs(off) < Math.abs(best.off))) best = { off, g };
        }
      }
      return best;
    };
    const sx = snap(tl, r0 - l0, xs), sy = snap(tt, b0 - t0, ys);
    if (sx) { tl += sx.off; s.guides.push({ x: sx.g }); }
    if (sy) { tt += sy.off; s.guides.push({ y: sy.g }); }
  }
  const dx = tl - l0, dy = tt - t0;
  if (dx || dy) { D.shift(l, dx, dy); d.moved = true; }
}

// The anchor (the opposite corner or edge) stays put on the page; corners keep the
// proportions for pictures and text (text corners scale its letters), Shift for others.
const ANCHOR = [[1, 1], [0, 1], [0, 0], [1, 0], [0.5, 1], [0, 0.5], [0.5, 0], [1, 0.5]];
function dragResize(l, d, px, py, e) {
  const b0 = d.start, h = d.h;
  const [ax, ay] = ANCHOR[h];
  const anchor = toWorld(b0, ax * b0.w, ay * b0.h);
  const a = -b0.rotate * Math.PI / 180;
  const vx = px - anchor[0], vy = py - anchor[1];
  const lx = vx * Math.cos(a) - vy * Math.sin(a), ly = vx * Math.sin(a) + vy * Math.cos(a);
  let w = b0.w, hh = b0.h;
  if (HANDLE_AT[h][0] !== 0.5) w = HANDLE_AT[h][0] === 1 ? lx : -lx;
  if (HANDLE_AT[h][1] !== 0.5) hh = HANDLE_AT[h][1] === 1 ? ly : -ly;
  w = Math.max(1, w); hh = Math.max(l.shape === "line" ? 0 : 1, hh);
  const corner = h < 4;
  if (corner && (l.type === "image" || l.type === "text" || l.type === "vector" || e.shiftKey)) {
    const k = Math.max(w / (b0.w || 1), hh / (b0.h || 1));
    w = b0.w * k; hh = b0.h * k;
    if (l.type === "text") l.size = Math.max(1, Math.round(b0.size * k * 10) / 10);
  }
  if (l.type === "text") hh = K.textHeight({ ...l, w }) ?? hh;
  const nb = { ...b0, w, h: hh };
  const at = toWorld({ ...nb, x: 0, y: 0 }, ax * w, ay * hh);          // the anchor in a box at the origin
  l.x = anchor[0] - at[0];
  l.y = anchor[1] - at[1];
  l.w = w;
  l.h = hh;
  d.changed = true;
}

// ---- keys and the clipboard ------------------------------------------------------------------

function onKey(e) {
  if (!s.doc) return;
  const inField = e.target.closest?.("input, textarea, select, [contenteditable]");
  const cmd = e.metaKey || e.ctrlKey;
  if (cmd && e.key.toLowerCase() === "s") { e.preventDefault(); save(); return; }
  if (inField) return;
  if (e.key === " ") { s.space = true; e.preventDefault(); document.addEventListener("keyup", () => { s.space = false; }, { once: true }); return; }
  if (cmd && e.key.toLowerCase() === "z") { e.preventDefault(); undo(!e.shiftKey); return; }
  if (e.key === "0") { fit(true); return; }
  if (e.key === "1") { zoomTo(1); return; }
  const l = selected();
  if (!l) return;
  if (e.key === "Escape") { s.sel = null; drawAll(); return; }
  if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); removeLayer(l); return; }
  if (cmd && e.key.toLowerCase() === "d") { e.preventDefault(); duplicate(l); return; }
  // Cmd-] forward, Cmd-[ back; with Shift, all the way to the front or back
  if (cmd && (e.code === "BracketRight" || e.code === "BracketLeft")) {
    e.preventDefault();
    reorder(l, (e.code === "BracketRight" ? 1 : -1) * (e.shiftKey ? Infinity : 1));
    return;
  }
  if (cmd && e.key.toLowerCase() === "c") { s.clip = D.clone(l); note("Copied the layer."); return; }
  const step = e.shiftKey ? 10 : 1;
  const arrows = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] };
  if (arrows[e.key] && !l.locked) { e.preventDefault(); change(() => D.shift(l, ...arrows[e.key]), false); drawInspector(); }
}

// Paste: a layer copied here, or a picture from the system clipboard.
function onPaste(e) {
  if (!s.doc || e.target.closest?.("input, textarea, [contenteditable]")) return;
  const file = [...(e.clipboardData?.files || [])].find((f) => f.type.startsWith("image/"));
  if (file) { e.preventDefault(); addFile(file); return; }
  if (s.clip) {
    e.preventDefault();
    const copy = renumber(D.clone(s.clip));
    D.shift(copy, 12, 12);
    change(() => { page().layers.push(copy); s.sel = copy.id; });
  }
}

function renumber(l) {
  l.id = D.uid();
  if (l.type === "group") l.layers.forEach(renumber);
  return l;
}

// ---- adding, removing, ordering layers ---------------------------------------------------------

function add(type, extra = {}) {
  const l = D.newLayer(type, page(), extra);
  change(() => { page().layers.push(l); s.sel = l.id; });
}

function duplicate(l) {
  const copy = renumber(D.clone(l));
  copy.name = `${l.name || l.type} copy`;
  D.shift(copy, 12, 12);
  const [list, i] = D.locate(page().layers, l.id);
  change(() => { list.splice(i + 1, 0, copy); s.sel = copy.id; });
}

// A picture layer traced into a vector layer just above it; the picture is hidden, not removed,
// so it can be compared or brought back.
async function traceLayer(l, button) {
  button.disabled = true;
  note("Tracing the picture...");
  try {
    const got = await send("POST", "/api/designs/trace", { layer: l, detail: s.traceDetail || "medium" });
    const v = renumber(got.layer);
    const [list, i] = D.locate(page().layers, l.id);
    change(() => { l.hidden = true; list.splice(i + 1, 0, v); s.sel = v.id; });
    note(`Traced into ${got.shapes} shapes. The picture is hidden underneath; show it again in the layers list to compare.`);
  } catch (e) {
    note(`Could not trace it: ${e.message}`, true);
  } finally {
    button.disabled = false;
  }
}

// A picture layer swapped for a print upscale of its picture (tool print-upscale), once the
// job is done; the layer's place, size and look stay. The job is followed while the page is open.
// Any tool on a layer's picture: the result over it at the same width, or in its place.
const toolOn = (l) => toolButton(() => ({ src: l.src, kind: "image", name: l.name || "Picture", collection: s.doc.set || "Designs",
  add: async (src, kind, name) => {
    const [iw, ih] = await sizeOf(src);
    add("image", { src, name, x: l.x, y: l.y, w: l.w, h: l.w * ih / iw });
    note("Added over the original. Save to keep it.");
  },
  replace: (src) => {
    const now = D.find(page(), l.id);
    if (!now) return note("That layer is no longer on this page; the result is in the Gallery.", true);
    change(() => { if (now.type === "panel") C.setPicture(now, src); else now.src = src; });
    note("Swapped in. Save to keep it.");
  } }), note);

async function upscaleLayer(l, button) {
  button.disabled = true;
  const id = l.id, from = l.src;
  try {
    const job = await send("POST", "/api/tools/print-upscale/run",
      { inputs: { image: from, scale: s.upscaleBy || "2" }, collection: "Designs", label: `${(l.name || "Picture").slice(0, 60)} for print` });
    note("Upscaling for print: it is in the Jobs queue and swaps in here when done.");
    for (;;) {
      await new Promise((r) => setTimeout(r, 5000));
      const j = await send("GET", `/api/jobs/${job.id}`);
      if (j.status === "done") break;
      if (["failed", "error", "cancelled"].includes(j.status)) throw new Error((j.log || []).slice(-1)[0] || j.status);
    }
    const now = D.find(page(), id);
    if (!now || now.src !== from) { note("Upscale done (kept in the Gallery); the layer had changed, so it was not swapped in."); return; }
    change(() => { now.src = `job:${job.id}/upscaled.png`; });
    note("Upscaled picture swapped in. Save to keep it.");
  } catch (e) {
    note(`Could not upscale it: ${e.message}`, true);
  } finally {
    button.disabled = false;
  }
}

function removeLayer(l) {
  const [list, i] = D.locate(page().layers, l.id);
  change(() => { list.splice(i, 1); s.sel = null; });
}

// by: +1 forward (towards the viewer), -1 back, Infinity / -Infinity to the front or back;
// within the layer's own list
function reorder(l, by) {
  const [list, i] = D.locate(page().layers, l.id);
  const j = Math.max(0, Math.min(list.length - 1, i + by));
  if (j === i) return;
  change(() => { list.splice(i, 1); list.splice(j, 0, l); });
}

// A layer dragged in the layers list onto another: in front of it (dropped on its top half) or
// behind it, in that layer's list, so a layer can also go into or out of a group. A group never
// goes inside itself.
function moveLayer(id, targetId, front) {
  if (id === targetId) return;
  const [from, i] = D.locate(page().layers, id) || [];
  if (!from) return;
  const l = from[i];
  if (l.type === "group" && D.locate(l.layers || [], targetId)) return;
  change(() => {
    from.splice(i, 1);
    const [list, j] = D.locate(page().layers, targetId);
    list.splice(front ? j + 1 : j, 0, l);
    s.sel = l.id;
  });
}

function sizeOf(src) {
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = () => resolve([img.naturalWidth, img.naturalHeight]);
    img.onerror = () => resolve([1, 1]);
    img.src = D.urlOf(src);
  });
}

// A picture fitted inside the page (at most 80 % of it), centred, or centred on `at`.
async function addPicture(src, name, at) {
  const [iw, ih] = await sizeOf(src);
  const pg = page();
  const k = Math.min(1, (pg.width * 0.8) / iw, (pg.height * 0.8) / ih) || 1;
  const w = iw * k, h = ih * k;
  const [cx, cy] = at || [pg.width / 2, pg.height / 2];
  add("image", { src, name: (name || "Picture").slice(0, 80), x: cx - w / 2, y: cy - h / 2, w, h });
}

async function addFile(file, at) {
  note(`Adding ${file.name || "the picture"}...`);
  try {
    const r = await fetch("/api/uploads", { method: "POST", credentials: "same-origin", body: file });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
    const { id } = await r.json();
    await addPicture(`upload:${id}`, (file.name || "Pasted picture").replace(/\.[a-z]+$/i, ""), at);
  } catch (e) { note(e.message, true); }
}

async function importPsd(file) {
  if (s.dirty) { note("Save or undo your changes first: opening a PSD makes a new design.", true); return; }
  note(`Opening ${file.name}...`);
  try {
    const r = await fetch(`/api/designs/import?name=${encodeURIComponent(file.name.replace(/\.psd$/i, ""))}`,
      { method: "POST", credentials: "same-origin", body: file });
    const out = await r.json();
    if (!r.ok) throw new Error(typeof out.detail === "string" ? out.detail : r.statusText);
    await open(out.id);
    history.replaceState(null, "", `#design/${out.id}`);
    const w = out.warnings || [];
    note(w.length ? `Opened, with ${w.length} note${w.length > 1 ? "s" : ""}: ${w.slice(0, 3).join("; ")}${w.length > 3 ? "..." : ""}` : "Opened.", w.length > 0);
  } catch (e) { note(e.message, true); }
}

// ---- pages ---------------------------------------------------------------------------------------

// A new page in another size, holding the current page's layers moved and scaled to it
// (Canva's resize): positions follow the page's proportions, sizes the smaller change.
function addPage(presetId) {
  const preset = s.presets.presets.find((p) => p.id === presetId);
  if (!preset) return;
  const from = page();
  const pg = D.blankPage(preset, s.presets);
  pg.background = D.clone(from.background);
  const sx = pg.width / from.width, sy = pg.height / from.height, k = Math.min(sx, sy);
  const place = (l) => {
    const c = renumber(D.clone(l));
    const fit1 = (x) => {
      if (x.type === "group") { x.layers.forEach(fit1); return; }
      const cx = (x.x + x.w / 2) * sx, cy = (x.y + x.h / 2) * sy;
      x.w *= k; x.h *= k; x.x = cx - x.w / 2; x.y = cy - x.h / 2;
      if (x.type === "text") { x.size = Math.round(x.size * k * 10) / 10; x.spacing = (x.spacing || 0) * k; }
      if (x.type === "shape") { x.radius = (x.radius || 0) * k; x.stroke_width = (x.stroke_width || 0) * k; }
      for (const fx of x.effects || []) { fx.size = (fx.size ?? 8) * k; fx.x = (fx.x || 0) * k; fx.y = (fx.y || 0) * k; }
    };
    fit1(c);
    return c;
  };
  pg.layers = from.layers.map(place);
  change(() => { s.doc.pages.push(pg); s.page = pg.id; s.sel = null; });
  fit(true);
  note(`Added ${preset.name} with this page's layers, resized. Adjust anything that no longer fits.`);
}

function removePage() {
  if (s.doc.pages.length < 2) { note("A design keeps at least one page.", true); return; }
  const i = s.doc.pages.findIndex((p) => p.id === s.page);
  change(() => { s.doc.pages.splice(i, 1); s.page = s.doc.pages[Math.max(0, i - 1)].id; s.sel = null; });
  fit(true);
}

// ---- the layers list (front at the top) ------------------------------------------------------------

function drawLayers() {
  if (!s.doc) return;
  const row = (l, depth) => {
    const on = l.id === s.sel;
    const label = l.name || (l.type === "text" ? (l.text || "").slice(0, 30) : l.type);
    const warn = s.checks.some((c) => c.layer === l.id && c.level !== "note");
    const item = el("li.design-layer" + (on ? ".on" : "") + (l.hidden ? ".hidden" : ""), { "data-depth": String(Math.min(depth, 3)),
      draggable: "true", title: "Drag up or down to change what is in front" },
      el("button.design-layer-name", { type: "button", "aria-pressed": String(on),
        onclick: () => { s.sel = l.id; drawLayers(); drawInspector(); schedule(); } },
        el("span.design-layer-kind", {}, KIND[l.type === "shape" ? l.shape || "rect" : l.type] || l.type), el("span.design-layer-label", {}, label),
        warn ? el("span.design-layer-warn", { title: "See the print check" }, "check") : null),
      el("button.small.design-toggle", { type: "button", "aria-pressed": String(!!l.hidden), title: l.hidden ? "Show" : "Hide",
        onclick: () => change(() => { l.hidden = !l.hidden; }) }, l.hidden ? "Show" : "Hide"),
      el("button.small.design-toggle", { type: "button", "aria-pressed": String(!!l.locked), title: l.locked ? "Unlock" : "Lock (cannot be picked on the page)",
        onclick: () => change(() => { l.locked = !l.locked; }) }, l.locked ? "Unlock" : "Lock"),
      el("button.small.danger.design-toggle", { type: "button", title: "Delete this layer (undo brings it back)", "aria-label": `Delete ${label}`,
        onclick: () => removeLayer(l) }, "\u00d7"));
    // drag to reorder: the drop line shows above (in front of) or below (behind) the row
    const half = (e) => e.clientY < item.getBoundingClientRect().top + item.offsetHeight / 2;
    item.addEventListener("dragstart", (e) => { e.dataTransfer.setData("application/x-forge-layer", l.id); e.dataTransfer.effectAllowed = "move"; item.classList.add("dragging"); });
    item.addEventListener("dragend", () => item.classList.remove("dragging"));
    item.addEventListener("dragover", (e) => {
      if (!e.dataTransfer.types.includes("application/x-forge-layer")) return;
      e.preventDefault();
      item.classList.toggle("drop-above", half(e));
      item.classList.toggle("drop-below", !half(e));
    });
    item.addEventListener("dragleave", () => item.classList.remove("drop-above", "drop-below"));
    item.addEventListener("drop", (e) => {
      const id = e.dataTransfer.getData("application/x-forge-layer");
      item.classList.remove("drop-above", "drop-below");
      if (!id) return;
      e.preventDefault();
      moveLayer(id, l.id, half(e));
    });
    const kids = l.type === "group" ? [...(l.layers || [])].reverse().map((c) => row(c, depth + 1)) : [];
    return [item, ...kids];
  };
  const rows = [...page().layers].reverse().flatMap((l) => row(l, 0));
  s.ui.layers.replaceChildren(...(rows.length ? rows : [el("li.design-hint", {}, "No layers yet: add text, a shape or a picture.")]));
}
const KIND = { balloon: "Bal", panel: "Pnl", effect: "FX", text: "T", image: "Pic", rect: "Rect", ellipse: "Oval", line: "Line", path: "Path", vector: "Vec", group: "Grp" };

// ---- Gallery pictures ------------------------------------------------------------------------------

async function loadBin(mine) {
  const items = await get("/api/gallery").catch(() => []);
  if (mine !== gen) return;
  const out = [];
  for (const i of items) {
    const name = i.label || i.file;
    if (i.kind === "image") out.push({ src: D.srcOf(i.job, i.file), name, file: i.file, thumb: i.thumb, tool: i.tool_name });
    for (const p of i.parts || []) {
      if (p.kind === "image" && p.thumb) out.push({ src: D.srcOf(i.job, p.file), name: `${name}: ${p.file}`, file: p.file, thumb: p.thumb, tool: i.tool_name });
    }
  }
  s.gallery = out;
  drawBin();
}

function drawBin() {
  const q = s.ui.search.value.trim().toLowerCase();
  const shown = s.gallery.filter((m) => !q || `${m.name} ${m.file} ${m.tool}`.toLowerCase().includes(q)).slice(0, 200);
  s.ui.bin.replaceChildren(...(shown.length ? shown.map((m) => el("button.design-pic", {
    type: "button", draggable: "true", title: `Add to the page (or drag onto it)\n${m.name}`,
    onclick: () => {
      const l = s.sel && D.find(page(), s.sel);
      if (l?.type === "panel") { change(() => C.setPicture(l, m.src)); note(`Put into ${l.name || "the panel"}; its last picture is kept in its versions.`); }
      else addPicture(m.src, m.name);
    },
    ondragstart: (e) => { e.dataTransfer.setData("application/x-forge-picture", JSON.stringify({ src: m.src, name: m.name })); e.dataTransfer.effectAllowed = "copy"; } },
  el("img", { src: m.thumb, alt: "", loading: "lazy" }))) : [el("p.design-hint", {}, "No pictures yet. Pictures the tools make appear here.")]));
}

// ---- the inspector ---------------------------------------------------------------------------------

const field = (label, control, title) => el("label.design-field", { title }, el("span", {}, label), control);

function num(value, onSet, { min = -1e6, max = 1e6, step = 1, digits = 1 } = {}) {
  return el("input", { type: "number", value: Math.round(+value * 10 ** digits) / 10 ** digits, min, max, step,
    onchange: (e) => { const v = +e.target.value; if (Number.isFinite(v)) change(() => onSet(Math.min(max, Math.max(min, v)))); } });
}

function slider(value, min, max, step, onSet) {
  return el("input", { type: "range", value, min, max, step, onchange: (e) => change(() => onSet(+e.target.value)) });
}

function pick(options, value, onSet) {
  return el("select", { onchange: (e) => change(() => onSet(e.target.value)) },
    options.map(([v, label]) => el("option", { value: v, selected: String(v) === String(value) }, label)));
}

function colourInput(value, onSet) {
  return el("input", { type: "color", value: (value || "#000000").slice(0, 7), onchange: (e) => change(() => onSet(e.target.value)) });
}

// A fill: none, a colour, or a two-stop gradient.
function fillControls(get, set, allowNone = true) {
  const f = get();
  const kind = f == null ? "none" : typeof f === "string" ? "colour" : f.type;
  const stops = typeof f === "object" && f ? f.stops : [[0, typeof f === "string" ? f : "#ff7a1a"], [1, "#1a6dff"]];
  const out = [field("Fill", pick([...(allowNone ? [["none", "None"]] : []), ["colour", "Colour"], ["linear", "Gradient"], ["radial", "Radial gradient"]], kind, (v) => {
    if (v === "none") set(null);
    else if (v === "colour") set(stops[0][1].slice(0, 7));
    else set({ type: v, angle: f?.angle ?? 90, stops: D.clone(stops) });
  }))];
  if (kind === "colour") out.push(field("Colour", colourInput(f, set)));
  if (kind === "linear" || kind === "radial") {
    out.push(field("From", colourInput(f.stops[0][1], (c) => { f.stops[0][1] = c; set(f); })),
      field("To", colourInput(f.stops.at(-1)[1], (c) => { f.stops.at(-1)[1] = c; set(f); })));
    if (kind === "linear") out.push(field("Angle", num(f.angle ?? 0, (v) => { f.angle = v; set(f); }, { min: -360, max: 360 }), "0 runs left to right, 90 top to bottom"));
  }
  return out;
}

function drawInspector() {
  if (!s.doc) return;
  const l = selected();
  const parts = l ? layerPanel(l) : pagePanel(page());
  parts.push(checkPanel());
  s.ui.inspector.replaceChildren(...parts.filter(Boolean));
}

// ---- templates and brand kits (server/forge/brands.py does the work) ----------------------------

const kit = () => s.brands.find((b) => b.id === (s.doc?.brand || s.brandPick)) || null;

async function fromTemplate(id) {
  if (s.dirty) { note("Save or drop your changes before starting another design.", true); return; }
  note("Making a design from the template...");
  try {
    const made = await send("POST", "/api/designs/from-template", { template: id, brand: kit()?.id || null });
    await open(made.id);
    history.replaceState(null, "", `#design/${made.id}`);
    refreshList();
    note(made.notes.length ? made.notes.join(" ") : "New design from the template. Change the words, then save.");
  } catch (e) { note(`Could not make it: ${e.message}`, true); }
}

async function applyKit(k) {
  try {
    const got = await send("POST", `/api/brands/${k.id}/apply`, { design: D.toJson(s.doc) });
    change(() => { s.doc.pages = got.design.pages; s.doc.colours = got.design.colours; s.doc.brand = k.id; });
    fixTextHeights();
    note(got.notes.length ? got.notes.join(" ") : `${k.name} applied: fonts, role colours and logo. Undo to go back.`);
  } catch (e) { note(`Could not apply it: ${e.message}`, true); }
}

async function saveKit(k) {
  try {
    const saved = await send("PUT", "/api/brands", { kit: k, base_rev: k.id ? k.rev : null });
    s.brands = [...s.brands.filter((b) => b.id !== saved.id), saved].sort((a, b) => a.name.localeCompare(b.name));
    s.brandPick = saved.id;
    note(`Brand kit "${saved.name}" saved.`);
    drawInspector();
    return saved;
  } catch (e) { note(`Could not save the kit: ${e.message}`, true); return null; }
}

async function kitFromDesign() {
  const draft = await send("POST", "/api/brands/suggest", { design: D.toJson(s.doc) });
  const saved = await saveKit(draft);
  if (saved) note(`Brand kit "${saved.name}" made from this design's colours and fonts. Adjust it below.`);
}

function fontPick(label, value, onSet) {
  const families = [...new Set(s.fonts.map((f) => f.family))];
  const fam = s.fonts.find((f) => f.ps === value)?.family;
  return field(label, el("select", { onchange: (e) => {
    const first = s.fonts.filter((f) => f.family === e.target.value);
    onSet((first.find((f) => !f.italic && f.weight === (label.startsWith("Heading") ? 700 : 400)) || first.find((f) => !f.italic) || first[0]).ps); } },
  families.map((f) => el("option", { value: f, selected: f === fam }, f))));
}

function brandPanel() {
  const k = kit();
  const out = [el("h3.design-head", {}, "Brand kit"),
    el("select", { "aria-label": "Brand kit", onchange: (e) => {
      if (e.target.value === "+") { kitFromDesign(); return; }
      s.brandPick = e.target.value;
      if (s.doc.brand && s.doc.brand !== e.target.value) change(() => { delete s.doc.brand; });
      drawInspector(); } },
    el("option", { value: "" }, "No kit"),
    s.brands.map((b) => el("option", { value: b.id, selected: b.id === k?.id }, b.name)),
    el("option", { value: "+" }, "New kit from this design..."))];
  if (!k) {
    out.push(el("p.design-hint", {}, "A kit holds colours, a heading and a body font, and logos. Templates from New design use it, and Apply restyles any design."));
    return out;
  }
  const edit = structuredClone(k);
  const later = (fn) => (v) => { fn(v); saveKit(edit); };
  out.push(
    el("div.design-swatches", {}, ...["primary", "secondary", "accent", "background", "text"].map((r) =>
      el("label.design-swatch", { title: r },
        el("input", { type: "color", value: edit.colours[r], onchange: (e) => later((v) => { edit.colours[r] = v; })(e.target.value) }),
        el("span", {}, r)))),
    fontPick("Heading font", edit.heading_font, later((v) => { edit.heading_font = v; })),
    fontPick("Body font", edit.body_font, later((v) => { edit.body_font = v; })),
    el("p.design-hint", {}, `${edit.logos.length ? `${edit.logos.length} logo${edit.logos.length > 1 ? "s" : ""}` : "No logo yet"}: select a picture layer and use "Use as the kit's logo".`),
    el("div.design-row", {},
      el("button.small", { type: "button", onclick: () => applyKit(k), title: "Fonts by role (or the largest text as heading), role colours, the logo slot" }, "Apply to this design")));
  return out;
}

function pagePanel(pg) {
  const unit = pg.print ? "mm" : "px";
  const toUnit = (v) => (pg.print ? D.pt2mm(v) : v), fromUnit = (v) => (pg.print ? v * 72 / 25.4 : v);
  return [
    el("h3.design-head", {}, "Page"),
    field("Name", el("input", { value: pg.name, onchange: (e) => change(() => { pg.name = e.target.value.slice(0, 60) || pg.name; }) })),
    field(`Width (${unit})`, num(toUnit(pg.width), (v) => { pg.width = fromUnit(v); }, { min: 1, max: 5080 })),
    field(`Height (${unit})`, num(toUnit(pg.height), (v) => { pg.height = fromUnit(v); }, { min: 1, max: 5080 })),
    el("label.design-check", {}, el("input", { type: "checkbox", checked: !!pg.print,
      onchange: (e) => change(() => { pg.print = e.target.checked; pg.bleed = pg.print ? (pg.bleed || s.presets.bleed) : 0; }) }),
    "For print (bleed, crop marks, 300 dpi checks)"),
    pg.print ? field("Bleed (mm)", num(D.pt2mm(pg.bleed || 0), (v) => { pg.bleed = v * 72 / 25.4; }, { min: 0, max: 25 })) : null,
    ...fillControls(() => pg.background, (v) => { pg.background = v; }),
    el("div.design-row", {},
      el("button.small", { type: "button", onclick: () => fit(true) }, "Fit in view"),
      el("button.small.danger", { type: "button", onclick: removePage, disabled: s.doc.pages.length < 2 }, "Delete page")),
    el("p.design-hint", {}, "Click a layer to change it. Drag to move, corners to resize, the top dot to turn. Alt turns snapping off; space and drag moves the view."),
    ...comicPagePanel(pg),
    ...brandPanel(),
    el("label.design-check", {}, el("input", { type: "checkbox", checked: !!s.doc.template,
      onchange: (e) => change(() => { s.doc.template = e.target.checked; }) }), "Offer this design as a template"),
  ];
}

function fontControls(l) {
  const fam = s.fonts.find((f) => f.ps === l.font) || s.fonts.find((f) => f.ps === D.DEFAULT_FONT);
  const families = [...new Set(s.fonts.map((f) => f.family))];
  const styles = s.fonts.filter((f) => f.family === fam?.family);
  return [
    field("Font", el("select", { onchange: (e) => change(() => {
      const first = s.fonts.filter((f) => f.family === e.target.value);
      l.font = (first.find((f) => !f.italic && f.weight === 400) || first[0]).ps; }) },
    families.map((f) => el("option", { value: f, selected: f === fam?.family }, f)))),
    field("Style", el("select", { onchange: (e) => change(() => { l.font = e.target.value; }) },
      styles.map((f) => el("option", { value: f.ps, selected: f.ps === l.font }, f.style)))),
    fam && !fam.embed ? el("p.design-hint.bad", {}, "This font's licence does not allow embedding it in PDFs.") : null,
  ];
}

// An effect layer: which effect, its controls, the moment of a moving one, and how strongly it shows.
function effectPanel(l) {
  return [
    el("h3.design-head", {}, "Effect"),
    field("Name", el("input", { value: l.name || "", onchange: (e) => change(() => { l.name = e.target.value.slice(0, 80); }) })),
    FX.effectPicker(l.plugin, (id) => change(() => { l.plugin = id; l.params = {}; l.name = id.split("/").pop(); }), { still: true }),
    ...FX.effectInputs(l.plugin, l.params, (params, final) => {
      if (final) change(() => { l.params = params; });
      else { l.params = params; touch(); schedule(); }
    }),
    field("Moment (s)", slider(+l.time || 0, 0, 20, 0.1, (v) => { l.time = v; })),
    field("Strength", slider(l.opacity ?? 1, 0, 1, 0.01, (v) => { l.opacity = v; })),
    el("p.design-hint", {}, "It changes everything below it on the page. Moving effects show the moment you pick; exports keep the picture made when you save."),
    el("div.design-row", {},
      el("button.small", { type: "button", onclick: () => reorder(l, Infinity), title: "In front of everything (Cmd-Shift-])" }, "To front"),
      el("button.small", { type: "button", onclick: () => reorder(l, 1), title: "One step towards the front (Cmd-])" }, "Forward"),
      el("button.small", { type: "button", onclick: () => reorder(l, -1), title: "One step towards the back (Cmd-[)" }, "Back"),
      el("button.small", { type: "button", onclick: () => reorder(l, -Infinity), title: "Behind everything (Cmd-Shift-[)" }, "To back"),
      el("button.small.danger", { type: "button", onclick: () => removeLayer(l), title: "Delete" }, "Delete")),
  ];
}

function layerPanel(l) {
  if (l.type === "effect") return effectPanel(l);
  const group = l.type === "group";
  const out = [
    el("h3.design-head", {}, { text: "Text", image: "Picture", shape: "Shape", vector: "Traced vector", group: "Group", panel: "Comic panel",
      balloon: l.shape === "caption" ? "Caption" : "Balloon" }[l.type]),
    field("Name", el("input", { value: l.name || "", onchange: (e) => change(() => { l.name = e.target.value.slice(0, 80); }) })),
  ];
  if (l.type === "text") {
    out.push(el("textarea.design-text", { rows: 4, "aria-label": "Words",
      oninput: (e) => { l.text = e.target.value; const h = K.textHeight(l); if (h != null) l.h = h; touch(); drawLayers(); schedule(); },
      onfocus: () => remember() }, l.text || ""),
    ...fontControls(l),
    field("Size (pt)", num(l.size, (v) => { l.size = v; }, { min: 1, max: 2000 })),
    field("Line height", num(l.line ?? 1.2, (v) => { l.line = v; }, { min: 0.5, max: 5, step: 0.05, digits: 2 })),
    field("Letter spacing", num(l.spacing || 0, (v) => { l.spacing = v; }, { min: -200, max: 2000, step: 0.1 })),
    field("Align", pick([["left", "Left"], ["centre", "Centre"], ["right", "Right"]], l.align || "left", (v) => { l.align = v; })),
    ...fillControls(() => l.fill, (v) => { l.fill = v; }, false),
    el("label.design-check", {}, el("input", { type: "checkbox", checked: !!l.stroke,
      onchange: (e) => change(() => { l.stroke = e.target.checked ? "#111111" : null; l.stroke_width = e.target.checked ? Math.max(1, Math.round(l.size / 16)) : 0; }) }),
    "Outline (for sound effects)"),
    l.stroke ? field("Outline colour", colourInput(l.stroke, (v) => { l.stroke = v; })) : null,
    l.stroke ? field("Outline width", num(l.stroke_width || 0, (v) => { l.stroke_width = v; }, { min: 0, max: 500, step: 0.5 })) : null);
  }
  if (l.type === "shape") {
    out.push(field("Shape", pick([["rect", "Rectangle"], ["ellipse", "Ellipse"], ["line", "Line"], ...(l.shape === "path" ? [["path", "Path"]] : [])],
      l.shape || "rect", (v) => { l.shape = v; })));
    if (l.shape !== "line") out.push(...fillControls(() => l.fill, (v) => { l.fill = v; }));
    out.push(el("label.design-check", {}, el("input", { type: "checkbox", checked: !!l.stroke,
      onchange: (e) => change(() => { l.stroke = e.target.checked ? "#111111" : null; l.stroke_width = e.target.checked ? Math.max(1, l.stroke_width || 2) : 0; }) }), "Outline"));
    if (l.stroke) out.push(field("Outline colour", colourInput(l.stroke, (v) => { l.stroke = v; })),
      field("Outline width", num(l.stroke_width || 0, (v) => { l.stroke_width = v; }, { min: 0, max: 1000, step: 0.5 })));
    if ((l.shape || "rect") === "rect") out.push(field("Corner radius", num(l.radius || 0, (v) => { l.radius = v; }, { min: 0 })));
  }
  if (l.type === "image") {
    out.push(field("Fit", pick([["fill", "Stretch to the box"], ["cover", "Fill the box (crop)"], ["contain", "Fit inside the box"]], l.fit || "fill", (v) => { l.fit = v; })),
      el("label.design-check", {}, el("input", { type: "checkbox", checked: !!l.flip, onchange: (e) => change(() => { l.flip = e.target.checked; }) }), "Mirror"),
      el("div.design-row", {}, el("button.small", { type: "button", title: "Back to the picture's own proportions",
        onclick: async () => { const [iw, ih] = await sizeOf(l.src); change(() => { l.h = l.w * ih / iw; }); } }, "Own proportions"), toolOn(l)),
      el("h3.design-head", {}, "Trace to vector"),
      el("p.design-hint", {}, "Paths instead of pixels: sharp at any size, in SVG and in print. Best for flat colour (logos, icons, flat illustration); a photo makes thousands of shapes."),
      el("div.design-row", {},
        el("select", { "aria-label": "Detail", onchange: (e) => { s.traceDetail = e.target.value; } },   // a setting, not an edit: no undo step
          [["low", "Fewer shapes"], ["medium", "Balanced"], ["high", "More detail"]].map(([v, label]) =>
            el("option", { value: v, selected: v === (s.traceDetail || "medium") }, label))),
        el("button.small", { type: "button", onclick: (e) => traceLayer(l, e.currentTarget) }, "Trace")),
      el("h3.design-head", {}, "Upscale for print"),
      el("p.design-hint", {}, "A larger copy with new fine detail (SDXL, on this machine: a few minutes, and it uses most of the memory). Colours and shapes stay as they are."),
      el("div.design-row", {},
        el("select", { "aria-label": "Enlarge", onchange: (e) => { s.upscaleBy = e.target.value; } },
          [["2", "2 x"], ["3", "3 x"], ["4", "4 x"]].map(([v, label]) => el("option", { value: v, selected: v === (s.upscaleBy || "2") }, label))),
        el("button.small", { type: "button", onclick: (e) => upscaleLayer(l, e.currentTarget) }, "Upscale")),
      kit() ? el("div.design-row", {}, el("button.small", { type: "button", onclick: () => {
        const k = structuredClone(kit());
        k.logos = [l.src, ...k.logos.filter((x) => x !== l.src)].slice(0, 12);
        saveKit(k); } }, "Use as the kit's logo")) : null);
  }
  if (l.type === "panel") out.push(...panelControls(l), l.src ? el("div.design-row", {}, toolOn(l)) : null);
  if (l.type === "balloon") out.push(...balloonControls(l));
  if (!group) {
    out.push(el("h3.design-head", {}, "Position"),
      el("div.design-grid", {},
        field("X", num(l.x, (v) => { l.x = v; })), field("Y", num(l.y, (v) => { l.y = v; })),
        field("Width", num(l.w, (v) => { l.w = Math.max(0, v); }, { min: 0 })),
        l.type === "text" ? null : field("Height", num(l.h, (v) => { l.h = Math.max(0, v); }, { min: 0 })),
        field("Turn (deg)", num(l.rotate || 0, (v) => { l.rotate = v; }, { min: -360, max: 360 }))));
  }
  out.push(el("h3.design-head", {}, "Look"),
    field("Opacity", slider(l.opacity ?? 1, 0, 1, 0.01, (v) => { l.opacity = v; })),
    field("Blend", pick(D.BLENDS.map((b) => [b, D.BLEND_LABEL[b] || b]), l.blend || "normal", (v) => { l.blend = v; })),
    ...effectControls(l),
    el("div.design-row", {},
      el("button.small", { type: "button", onclick: () => reorder(l, Infinity), title: "In front of everything (Cmd-Shift-])" }, "To front"),
      el("button.small", { type: "button", onclick: () => reorder(l, 1), title: "One step towards the front (Cmd-])" }, "Forward"),
      el("button.small", { type: "button", onclick: () => reorder(l, -1), title: "One step towards the back (Cmd-[)" }, "Back"),
      el("button.small", { type: "button", onclick: () => reorder(l, -Infinity), title: "Behind everything (Cmd-Shift-[)" }, "To back"),
      el("button.small", { type: "button", onclick: () => duplicate(l), title: "Cmd-D" }, "Duplicate"),
      el("button.small.danger", { type: "button", onclick: () => removeLayer(l), title: "Delete" }, "Delete")));
  return out;
}

const EFFECT_DEFAULTS = {
  shadow: { type: "shadow", colour: "#000000", size: 16, x: 0, y: 8, opacity: 0.5 },
  glow: { type: "glow", colour: "#00e5ff", size: 24, opacity: 0.9 },
  blur: { type: "blur", size: 8 },
};

function effectControls(l) {
  l.effects ||= [];
  const out = l.effects.map((fx, i) => el("fieldset.design-effect", {},
    el("legend", {}, { shadow: "Shadow", glow: "Glow", blur: "Blur" }[fx.type]),
    fx.type !== "blur" ? field("Colour", colourInput(fx.colour, (v) => { fx.colour = v; })) : null,
    field(fx.type === "blur" ? "Amount" : "Softness", num(fx.size ?? 8, (v) => { fx.size = v; }, { min: 0, max: 2000 })),
    fx.type === "shadow" ? field("Across", num(fx.x || 0, (v) => { fx.x = v; })) : null,
    fx.type === "shadow" ? field("Down", num(fx.y || 0, (v) => { fx.y = v; })) : null,
    fx.type !== "blur" ? field("Strength", slider(fx.opacity ?? 1, 0, 1, 0.01, (v) => { fx.opacity = v; })) : null,
    el("button.small.danger", { type: "button", onclick: () => change(() => { l.effects.splice(i, 1); }) }, "Remove")));
  out.push(el("select", { "aria-label": "Add an effect", onchange: (e) => {
    const t = e.target.value;
    if (t) change(() => { l.effects.push(D.clone(EFFECT_DEFAULTS[t])); });
  } }, el("option", { value: "" }, "Add an effect..."), el("option", { value: "shadow" }, "Shadow"),
  el("option", { value: "glow" }, "Glow"), el("option", { value: "blur" }, "Blur")));
  return out;
}

// ---- the print check, print colours, export --------------------------------------------------------

async function runCheck() {
  if (!s.doc?.id) return;
  s.checks = await get(`/api/designs/${s.doc.id}/check`).catch(() => []);
  drawLayers();
  drawInspector();
}

function checkPanel() {
  const mine = s.checks.filter((c) => c.page === s.page);
  if (!s.doc.id) return el("p.design-hint", {}, "Save to run the print check.");
  if (!mine.length) return el("div.design-checks", {}, el("h3.design-head", {}, "Check"), el("p.design-hint", {}, "Nothing to fix on this page (as saved)."));
  const order = { bad: 0, warn: 1, note: 2 };
  return el("div.design-checks", {}, el("h3.design-head", {}, "Check (as saved)"),
    el("ul", {}, mine.sort((a, b) => order[a.level] - order[b.level]).map((c) => el("li.design-check-item", { "data-level": c.level },
      el("button.design-layer-name", { type: "button", onclick: () => { s.sel = c.layer; drawAll(); } }, c.name || "Layer"), " ", c.message))));
}

async function toggleProof() {
  if (s.proofOn) { s.proofOn = false; schedule(); return; }
  if (s.dirty || !s.doc.id) { if (!(await save())) return; }
  const pg = page();
  note("Working out the print colours...");
  try {
    const scale = Math.min(3, Math.max(0.2, s.zoom * (window.devicePixelRatio || 1)));
    const r = await fetch(`/api/designs/${s.doc.id}/proof?page=${encodeURIComponent(pg.id)}&scale=${scale.toFixed(3)}`, { credentials: "same-origin" });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
    const img = K.ck().MakeImageFromEncoded(await r.arrayBuffer());
    s.proof?.img?.delete();
    s.proof = { page: pg.id, img };
    s.proofOn = true;
    note("Print colours: how CMYK printing will show this page (the print profile in settings). Press again to go back.");
    schedule();
  } catch (e) { note(e.message, true); }
}

// an export note that must not be missed (licences.py: non-commercial pictures in commercial work)
const warned = (notes) => (notes || []).some((n) => n.startsWith("WARNING"));

async function exportAs(keep) {
  if (s.dirty || !s.doc.id) { if (!(await save())) return; }
  const fmt = s.ui.format.value, pg = page();
  note(fmt === "print" ? "Making the print PDF (CMYK)..." : "Exporting...");
  try {
    if (keep) {
      const out = await send("POST", `/api/designs/${s.doc.id}/keep`, { format: fmt, page: pg.id });
      note(`Kept in the Gallery${out.notes?.length ? ` (${out.notes.join("; ")})` : ""}.`, warned(out.notes),
        el("a", { href: `#gallery/${encodeURIComponent(s.doc.set || "Designs")}/${out.job}` }, "Open in the Gallery"));
      loadBin(gen);
      return;
    }
    const r = await fetch(`/api/designs/${s.doc.id}/export?format=${fmt}&page=${encodeURIComponent(pg.id)}`, { credentials: "same-origin" });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
    const notes = JSON.parse(r.headers.get("X-Forge-Notes") || "[]");
    const name = (r.headers.get("Content-Disposition") || "").match(/filename="([^"]+)"/)?.[1] || `design.${fmt}`;
    const url = URL.createObjectURL(await r.blob());
    const a = el("a", { href: url, download: name });
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
    note(`Downloaded ${name}${notes.length ? ` (${notes.join("; ")})` : ""}.`, warned(notes));
  } catch (e) { note(e.message, true); }
}

// This page as a film, one clip per layer (server/forge/design_film.py).
async function animate() {
  if (s.dirty || !s.doc.id) { if (!(await save())) return; }
  note("Drawing each layer for the Video editor...");
  try {
    const film = await send("POST", `/api/designs/${s.doc.id}/film`, { page: page().id });
    location.hash = `#video/${film.id}`;
  } catch (e) { note(e.message, true); }
}

// ---- comic pages (js/design/comic.js) ----------------------------------------------------------------

// The front-most panel under a page point, if any.
function panelAt([x, y]) {
  const hits = [...D.walk(page().layers)].filter((l) => l.type === "panel" && !l.hidden && !l.locked
    && x >= l.x && x <= l.x + l.w && y >= l.y && y <= l.y + l.h);
  return hits.at(-1) || null;
}

function styleControls(st, set, inherited) {
  return [
    field("Look", pick(C.LOOKS, st.look, (v) => set({ ...st, look: v, strength: v === "manga" ? 0.75 : 0.55 }))),
    field("Strength", num(st.strength, (v) => set({ ...st, strength: v }), { min: 0.2, max: 0.95, step: 0.05, digits: 2 }),
      "How far the redraw may move from the picture: colour holds the subject up to about 0.55, manga up to about 0.75"),
    st.look === "manga" ? field("Spot colour", pick(C.SPOTS, st.spot, (v) => set({ ...st, spot: v })), "The one colour kept in a black-and-white panel") : null,
    field("Model", pick(C.MODELS, st.model, (v) => set({ ...st, model: v }))),
    inherited ? el("p.design-hint", {}, inherited) : null,
  ];
}

function panelControls(l) {
  const c = l.comic || {};
  const own = !!c.style;
  const st = C.styleOf(s.doc, l);
  const versions = c.versions || [];
  const setComic = (patch) => { l.comic = { ...(l.comic || {}), ...patch }; };
  return [
    l.src ? null : el("p.design-hint", {}, "Empty: drag a Gallery picture onto it, or select it and click a picture in the Gallery."),
    field("Script panel", el("input", { value: c.ref || "", placeholder: "e.g. 2.3", onchange: (e) => change(() => setComic({ ref: e.target.value.slice(0, 20) })) })),
    field("Zoom", slider(l.zoom ?? 1, 1, 4, 0.05, (v) => { l.zoom = v; })),
    el("div.design-grid", {},
      field("Focus across", slider(l.focus?.[0] ?? 0.5, 0, 1, 0.01, (v) => { l.focus = [v, l.focus?.[1] ?? 0.5]; })),
      field("Focus down", slider(l.focus?.[1] ?? 0.5, 0, 1, 0.01, (v) => { l.focus = [l.focus?.[0] ?? 0.5, v]; }))),
    field("Border", colourInput(l.border || "#000000", (v) => { l.border = v; })),
    field("Border width", num(l.border_width ?? 4, (v) => { l.border_width = v; }, { min: 0, max: 200, step: 0.5 })),
    field("Empty fill", colourInput(l.fill || "#e8e6ee", (v) => { l.fill = v; })),
    el("h3.design-head", {}, "Redraw style"),
    el("label.design-check", {}, el("input", { type: "checkbox", checked: own,
      onchange: (e) => change(() => setComic({ style: e.target.checked ? C.styleOf(s.doc, { comic: {} }) : null })) }),
    "Own style (instead of the issue's)"),
    ...(own ? styleControls(st, (v) => change(() => setComic({ style: v }))) : [el("p.design-hint", {},
      `The issue's style: ${C.LOOKS.find(([k]) => k === st.look)[1]}, strength ${st.strength}${st.look === "manga" ? `, spot ${st.spot}` : ""}.`)]),
    field("Tags for the redraw", el("textarea.design-text", { rows: 3, placeholder: "solo, hooded figure, face hidden in shadow, rooftop, night, rain",
      onchange: (e) => change(() => setComic({ tags: e.target.value.slice(0, 600) })) }, c.tags || ""),
      "Short tags: the model reads about 75 tokens, look tags first"),
    field("Avoid", el("input", { value: c.avoid || "", placeholder: "face, skin", onchange: (e) => change(() => setComic({ avoid: e.target.value.slice(0, 300) })) })),
    el("div.design-row", {}, el("button.small", { type: "button", disabled: !l.src, title: "Redraw this panel's picture in its style (heavy queue: a few minutes)",
      onclick: (e) => redrawPanel(l, e.currentTarget) }, "Redraw")),
    versions.length ? el("h3.design-head", {}, `Versions (${versions.length})`) : null,
    versions.length ? el("div.design-versions", {}, ...versions.map((v) => el("button.design-pic" + (v === l.src ? ".on" : ""), {
      type: "button", title: v === l.src ? "In the panel now" : "Use this version", "aria-pressed": String(v === l.src),
      onclick: () => change(() => { l.src = v; }) }, el("img", { src: D.urlOf(v), alt: "", loading: "lazy" })))) : null,
  ].filter(Boolean);
}

async function redrawPanel(l, button) {
  button.disabled = true;
  const id = l.id, from = l.src;
  try {
    note("Redrawing: it is in the Jobs queue and goes into the panel when done.");
    const src = await C.redraw(s.doc, l, (st) => { if (st === "running") note("Redrawing the panel now..."); });
    const now = D.find(page(), id);
    if (!now) { note("Redraw done (kept in the Gallery); the panel was deleted."); return; }
    change(() => C.setPicture(now, src));
    note(now.src === src && from !== src ? "Redrawn. The picture before it is kept in the panel's versions." : "Redrawn.");
  } catch (e) {
    note(`Could not redraw it: ${e.message}`, true);
  } finally {
    button.disabled = false;
  }
}

// The script these pages letter (server/forge/comic_script.py): lines changed here or there
// are brought together; a design without one can be tied to a script.
function scriptControls() {
  const sid = s.doc.comic?.script_id;
  const sync = async (script) => {
    if (s.dirty || !s.doc.id) { if (!(await save())) return; }
    try {
      note("Comparing lines with the script...");
      const out = await send("POST", `/api/designs/${s.doc.id}/script`, { script });
      setDoc(D.fromJson(await get(`/api/designs/${s.doc.id}`)), true);
      note(out.notes.length ? out.notes.join("; ") : "Script and pages already say the same.");
    } catch (e) { note(e.message, true); }
  };
  if (sid) return [el("div.design-row", {}, el("a.small", { href: `#scripts/${sid}` }, "Open its script"),
    el("button.small", { type: "button", title: "Lines changed here go to the script, lines changed there come here", onclick: () => sync(null) }, "Bring lines together"))];
  if (!s.doc.pages.some((p) => p.layers.some((l) => l.type === "panel"))) return [];
  const pick = el("select", { "aria-label": "Link a script", onchange: () => { if (pick.value) sync(pick.value); } }, el("option", { value: "" }, "Link its script..."));
  get("/api/scripts").then((list) => pick.append(...list.filter((x) => x.kind === "comic issue").map((x) => el("option", { value: x.id }, x.name)))).catch(() => {});
  return [el("div.design-row", {}, pick)];
}

function comicPagePanel(pg) {
  const st = { ...C.DEFAULT_STYLE, ...(s.doc.comic?.style || {}) };
  return [
    el("h3.design-head", {}, "Comic"),
    ...scriptControls(),
    el("div.design-row", {},
      el("select", { "aria-label": "Panel layout", onchange: (e) => {
        const id = e.target.value; e.target.value = "";
        if (!id) return;
        const panels = C.layoutPanels(pg, id);
        change(() => { pg.layers.push(...panels); s.sel = null; });
        note(`Added ${panels.length} empty panels. Drag Gallery pictures onto them.`);
      } }, el("option", { value: "" }, "Add a panel layout..."), C.LAYOUTS.map((l) => el("option", { value: l.id }, l.name)))),
    el("p.design-hint", {}, "The issue's redraw style: every panel uses it unless the panel has its own."),
    ...styleControls(st, (v) => change(() => { s.doc.comic = { ...(s.doc.comic || {}), style: v }; })),
  ];
}

// ---- lettering: balloons, captions, sound effects ------------------------------------------------------

function addSfx() {
  const pg = page(), size = Math.round(Math.min(pg.width, pg.height) / 8);
  add("text", { name: "Sound effect", text: "KRAK", font: "Bangers-Regular", size, align: "centre", rotate: -8,
    fill: { type: "linear", angle: 90, stops: [[0, "#fff36b"], [1, "#ff3d2e"]] }, stroke: "#111111", stroke_width: Math.max(1, size / 16),
    w: size * 4, h: size * 1.2, x: (pg.width - size * 4) / 2, y: (pg.height - size * 1.2) / 2 });
}

// Whether the words fit the balloon: lines used against lines with room.
function balloonFit(l) {
  const t = BL.words(l), trash = [];
  const font = K.makeFont ? K.makeFont(t.font || "InstrumentSans-Regular", t.size, trash) : null;
  if (!font) return null;
  const { lines, lh } = K.textLines(t, font);
  trash.forEach((x) => x.delete?.());
  const room = Math.floor((t.h + 0.01) / lh);
  return { ok: lines.length <= room && lines.every((ln) => ln.width <= t.w + 0.5), used: lines.length, room };
}

// The smallest balloon of the same proportions (and centre) that holds the words.
function fitBalloon(l) {
  const aspect = (l.w || 1) / (l.h || 1);
  let lo = 10, hi = 4000;
  for (let i = 0; i < 30; i++) {
    const mid = (lo + hi) / 2;
    const fit = balloonFit({ ...l, w: mid, h: mid / aspect });
    if (fit?.ok) hi = mid; else lo = mid;
  }
  change(() => {
    const cx = l.x + l.w / 2, cy = l.y + l.h / 2, tip = l.tail ? [l.x + l.tail[0], l.y + l.tail[1]] : null;
    l.w = Math.round(hi * 10) / 10; l.h = Math.round(hi / aspect * 10) / 10;
    l.x = cx - l.w / 2; l.y = cy - l.h / 2;
    if (tip) l.tail = [tip[0] - l.x, tip[1] - l.y];
  });
}

function balloonControls(l) {
  const fit = balloonFit(l);
  return [
    el("textarea.design-text", { rows: 3, "aria-label": "Words",
      oninput: (e) => { l.text = e.target.value; touch(); schedule(); },
      onchange: () => drawInspector(), onfocus: () => remember() }, l.text || ""),
    fit && !fit.ok ? el("p.design-warn", { role: "status" },
      `The words do not fit: ${fit.used} lines, room for ${fit.room}. Fit the balloon to the words, or cut some.`) : null,
    el("div.design-row", {}, el("button.small", { type: "button", onclick: () => fitBalloon(l), title: "Resize to just hold the words (same proportions and centre)" }, "Fit to words")),
    field("Shape", pick(BL.SHAPES, l.shape || "speech", (v) => {
      l.shape = v;
      if (v === "caption") l.tail = null;
      else if (!l.tail) l.tail = [l.w * 0.3, l.h * 1.6];
    })),
    ...fontControls(l),
    field("Size (pt)", num(l.size, (v) => { l.size = v; }, { min: 1, max: 2000 })),
    field("Line height", num(l.line ?? 1.15, (v) => { l.line = v; }, { min: 0.5, max: 5, step: 0.05, digits: 2 })),
    field("Words colour", colourInput(l.ink || "#111111", (v) => { l.ink = v; })),
    ...fillControls(() => l.bg ?? "#ffffff", (v) => { l.bg = v; }),
    field("Edge colour", colourInput(l.edge || "#111111", (v) => { l.edge = v; })),
    field("Edge width", num(l.edge_width ?? 1.5, (v) => { l.edge_width = v; }, { min: 0, max: 200, step: 0.25, digits: 2 })),
    l.shape === "caption" ? null : el("label.design-check", {}, el("input", { type: "checkbox", checked: !!l.tail,
      onchange: (e) => change(() => { l.tail = e.target.checked ? [l.w * 0.3, l.h * 1.6] : null; }) }), "Tail (drag its tip onto the speaker)"),
    l.tail ? field("Tail curve", slider(l.tail_bend ?? 0.15, -0.5, 0.5, 0.01, (v) => { l.tail_bend = v; })) : null,
    ["thought", "shout"].includes(l.shape) ? el("div.design-row", {}, el("button.small", { type: "button",
      onclick: () => change(() => { l.seed = Math.floor(Math.random() * 1e9); }), title: "A new irregular outline" }, "New outline")) : null,
    ...linkedControls(l),
  ].filter(Boolean);
}

// Linked balloons: more of the same speaker's words as lobes of this balloon, joined into one
// shape. Each part is dragged by the dot at its centre.
function linkedControls(l) {
  const parts = l.parts || [];
  const rows = parts.map((q, i) => {
    const fit = balloonFit(BL.partLayer(l, i));
    return el("div.design-part", {},
      el("div.design-row", {}, el("strong", {}, `Linked balloon ${i + 2}`),
        el("button.small", { type: "button", onclick: () => fitPart(l, i), title: "Resize to just hold the words (same proportions and centre)" }, "Fit to words"),
        el("button.small.danger", { type: "button", onclick: () => change(() => { l.parts.splice(i, 1); if (!l.parts.length) delete l.parts; }) }, "Remove")),
      el("textarea.design-text", { rows: 2, "aria-label": `Words of linked balloon ${i + 2}`,
        oninput: (e) => { q.text = e.target.value; touch(); schedule(); }, onchange: () => drawInspector(), onfocus: () => remember() }, q.text || ""),
      fit && !fit.ok ? el("p.design-warn", { role: "status" }, `These words do not fit: ${fit.used} lines, room for ${fit.room}.`) : null);
  });
  const add = el("button.small", { type: "button", disabled: parts.length >= BL.MAX_PARTS,
    title: "More words from the same speaker, joined to this balloon as one shape",
    onclick: () => change(() => {
      const last = parts.length ? parts[parts.length - 1] : { x: 0, y: 0, w: l.w, h: l.h };
      const w = Math.round(l.w * 0.85 * 10) / 10, h = Math.round(l.h * 0.85 * 10) / 10;
      l.parts = [...parts, { text: "", x: Math.round((last.x + last.w * 0.35) * 10) / 10, y: Math.round((last.y + last.h * 0.8) * 10) / 10, w, h }];
    }) }, "Add a linked balloon");
  return [el("h4.design-sub", {}, "Linked balloons"), ...rows, el("div.design-row", {}, add)];
}

function fitPart(l, i) {
  const q = l.parts[i], aspect = (q.w || 1) / (q.h || 1);
  let lo = 10, hi = 4000;
  for (let k = 0; k < 30; k++) {
    const mid = (lo + hi) / 2;
    const fit = balloonFit({ ...BL.partLayer(l, i), w: mid, h: mid / aspect });
    if (fit?.ok) hi = mid; else lo = mid;
  }
  change(() => {
    const cx = q.x + q.w / 2, cy = q.y + q.h / 2;
    q.w = Math.round(hi * 10) / 10; q.h = Math.round(hi / aspect * 10) / 10;
    q.x = Math.round((cx - q.w / 2) * 10) / 10; q.y = Math.round((cy - q.h / 2) * 10) / 10;
  });
}

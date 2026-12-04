// The Scene editor frame's start-up: three.js's editor built as its index.html builds it,
// then joined to the Scene page (js/scene.js) by postMessage. The frame is sandboxed (opaque
// origin): it never reaches /api; the page sends it everything and keeps what it sends back.
//
// Page -> frame: open {project, lighting}, lighting {...}, import {files: [File]},
//   material {name, maps: {basecolor, normal, roughness, metallic, ao, height}: Blob, onto},
//   picture {id, long}, model {id}, camera {id}
// Frame -> page: ready, changed {project}, settings {value}, file {name, blob} (the editor's own
//   exports and renders), picture {id, blob}, model {id, blob}, selection {name, mesh}, error {message}
import * as THREE from "three";
import { RGBELoader } from "three/addons/loaders/RGBELoader.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { GLTFExporter } from "three/addons/exporters/GLTFExporter.js";
import { WebGLPathTracer } from "three-gpu-pathtracer";
import { makeGround } from "./forgehorde-ground.js";
import * as realism from "./forgehorde-realism.js";

import { Editor } from "./js/Editor.js";
import { Viewport } from "./js/Viewport.js";
import { Toolbar } from "./js/Toolbar.js";
import { Script } from "./js/Script.js";
import { Player } from "./js/Player.js";
import { Sidebar } from "./js/Sidebar.js";
import { Menubar } from "./js/Menubar.js";
import { Resizer } from "./js/Resizer.js";
import { AddObjectCommand } from "./js/commands/AddObjectCommand.js";
import { SetMaterialCommand } from "./js/commands/SetMaterialCommand.js";
import { SetGeometryCommand } from "./js/commands/SetGeometryCommand.js";
import { MultiCmdsCommand } from "./js/commands/MultiCmdsCommand.js";

const send = (message) => window.parent.postMessage(message, "*");

const editor = new Editor();
window.editor = editor;   // the editor's console and APP scripts expect these
window.THREE = THREE;

// The editor saves files (exports, renders, project.json) through editor.utils; components
// take the functions at construction, so they are replaced before anything is built, as
// closures (they are called without `this`). The page keeps or downloads them.
const save = (blob, name) => send({ type: "file", name: name || "data.json", blob });
editor.utils = {
  ...editor.utils,   // formatNumber and the rest stay
  save,
  saveArrayBuffer: (buffer, name) => save(new Blob([buffer], { type: "application/octet-stream" }), name),
  saveString: (text, name) => save(new Blob([text], { type: "text/plain" }), name),
};

// ---- the ground (contact shadows, the HDR's floor): part of the lighting ----------------

const ground = makeGround();
let viewRenderer = null;
function refreshShadow() {
  if (viewRenderer && ground.group.parent) ground.shadow(viewRenderer, editor.scene);
}
// Added before the viewport is built, so the shadow is redrawn before the viewport draws.
editor.signals.rendererCreated.add((r) => { if (viewRenderer) ground.forget(viewRenderer); viewRenderer = r; refreshShadow(); });
for (const name of ["objectAdded", "objectRemoved", "objectChanged", "geometryChanged", "sceneGraphChanged"]) {
  editor.signals[name].add(refreshShadow);
}

const viewport = new Viewport(editor);
document.body.appendChild(viewport.dom);
for (const Part of [Toolbar, Script, Player, Sidebar, Menubar, Resizer]) document.body.appendChild(new Part(editor).dom);

window.addEventListener("resize", () => editor.signals.windowResize.dispatch());
editor.signals.windowResize.dispatch();

document.addEventListener("dragover", (e) => { e.preventDefault(); e.dataTransfer.dropEffect = "copy"; });
document.addEventListener("drop", (e) => {
  e.preventDefault();
  if (e.dataTransfer.types[0] === "text/plain") return;   // a drag inside the outliner
  if (e.dataTransfer.items) editor.loader.loadItemList(e.dataTransfer.items);
  else editor.loader.loadFiles(e.dataTransfer.files);
});

// ---- busy note ----------------------------------------------------------------------

const busy = Object.assign(document.createElement("div"), { id: "forge-busy", hidden: true });
document.body.appendChild(busy);
function working(text) { busy.textContent = text; busy.hidden = !text; }

// ---- lighting: our HDRs are named, not saved in the project ---------------------------

let lighting = { environment: "room", background: false, blur: 0, intensity: 1, ground: "none" };
const hdrs = new Map();
const rgbe = new RGBELoader();

function hdr(id) {
  if (!hdrs.has(id)) {
    hdrs.set(id, rgbe.loadAsync(`../hdri/${encodeURIComponent(id)}.hdr`).then((t) => {
      t.mapping = THREE.EquirectangularReflectionMapping;
      t.userData.forgeLighting = id;
      return t;
    }));
  }
  return hdrs.get(id);
}

async function applyLighting(next) {
  lighting = { ...lighting, ...next };
  const s = editor.signals, env = lighting.environment;
  if (env === "none") s.sceneEnvironmentChanged.dispatch("None");
  else if (env === "room") s.sceneEnvironmentChanged.dispatch("ModelViewer");
  let texture = null;
  if (env !== "none" && env !== "room") {
    working("Loading lighting...");
    try { texture = await hdr(env); } finally { working(""); }
    s.sceneEnvironmentChanged.dispatch("Equirectangular", texture);
  }
  if (texture && lighting.background) s.sceneBackgroundChanged.dispatch("Equirectangular", null, null, texture, lighting.blur, lighting.intensity, 0);
  else if (editor.scene.background?.userData?.forgeLighting || (editor.scene.background && !lighting.background)) {
    s.sceneBackgroundChanged.dispatch("None");
  }
  const mode = lighting.ground === "floor" && !texture ? "shadow" : (lighting.ground || "none");
  ground.set(mode, texture, editor.viewportCamera.position.y);
  if (mode !== "none" && ground.group.parent !== editor.scene) editor.scene.add(ground.group);
  if (mode === "none" && ground.group.parent) ground.group.removeFromParent();
  s.refreshSidebarEnvironment?.dispatch();
  s.sceneGraphChanged.dispatch();
}

// Runs fn with our lighting objects (the ground) out of the scene: projects and GLBs never hold them.
function withoutLighting(fn) {
  const parent = ground.group.parent;
  if (parent) parent.remove(ground.group);
  try { return fn(); } finally { if (parent) parent.add(ground.group); }
}

// The project without our lighting (an HDR as numbers is tens of MB), and without the
// room environment the editor saves by name already.
function project() {
  const scene = editor.scene;
  const kept = { environment: scene.environment, background: scene.background };
  if (scene.environment?.userData?.forgeLighting || scene.environment?.isRenderTargetTexture) scene.environment = null;
  if (scene.background?.userData?.forgeLighting) scene.background = null;
  try { return withoutLighting(() => editor.toJSON()); } finally { scene.environment = kept.environment; scene.background = kept.background; }
}

// ---- changes go to the page (it saves them) --------------------------------------------

let quiet = false, timer = null;
function changed() {
  if (quiet) return;
  clearTimeout(timer);
  timer = setTimeout(() => {
    editor.signals.savingStarted.dispatch();
    try { send({ type: "changed", project: project() }); }
    catch (e) { send({ type: "error", message: `could not save the scene: ${e.message}` }); }
    editor.signals.savingFinished.dispatch();
  }, 1200);
}
const sig = editor.signals;
for (const name of ["geometryChanged", "objectAdded", "objectChanged", "objectRemoved", "materialChanged", "sceneBackgroundChanged",
  "sceneFogChanged", "sceneGraphChanged", "scriptChanged", "historyChanged"]) sig[name].add(changed);
sig.objectSelected.add((o) => send({ type: "selection", name: o?.name || null, mesh: !!o?.isMesh }));

// ---- materials from the PBR maps tool -------------------------------------------------

function texture(blob, colour) {
  if (!blob) return Promise.resolve(null);
  const url = URL.createObjectURL(blob);
  return new THREE.TextureLoader().loadAsync(url).then((t) => {
    t.colorSpace = colour ? THREE.SRGBColorSpace : THREE.NoColorSpace;
    t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.anisotropy = 8;
    return t;
  });
}

async function material({ name, maps, onto }) {
  const [map, normalMap, roughnessMap, metalnessMap, aoMap, displacementMap] = await Promise.all([
    texture(maps.basecolor, true), texture(maps.normal), texture(maps.roughness), texture(maps.metallic), texture(maps.ao),
    texture(maps.height)]);
  // The height moves the surface itself (needs a finely divided mesh: the sphere is), a little,
  // centred so the object keeps its size.
  const relief = displacementMap ? 0.04 : 0;
  const m = new THREE.MeshStandardMaterial({ name, map, normalMap, roughnessMap, metalnessMap, aoMap, displacementMap,
    displacementScale: relief, displacementBias: -relief / 2, roughness: 1, metalness: metalnessMap ? 1 : 0 });
  const selected = editor.selected;
  if (onto === "selected" && selected?.isMesh) {
    editor.execute(new SetMaterialCommand(editor, selected, m));
    return;
  }
  const mesh = new THREE.Mesh(new THREE.SphereGeometry(1, 192, 96), m);
  mesh.name = name;
  mesh.position.y = 1;   // resting on the ground
  editor.execute(new AddObjectCommand(editor, mesh));
}

// How many times a material's maps repeat across the surface (the selected object's, or all).
function tiling(repeat) {
  const targets = editor.selected ? [editor.selected] : [editor.scene];
  for (const root of targets) root.traverse((o) => {
    for (const m of [].concat(o.material || [])) {
      for (const key of ["map", "normalMap", "roughnessMap", "metalnessMap", "aoMap", "displacementMap", "emissiveMap", "bumpMap"]) {
        const t = m[key];
        if (t) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(repeat, repeat); t.needsUpdate = true; }
      }
      editor.signals.materialChanged.dispatch(o, 0);
    }
  });
}

// ---- pictures and models --------------------------------------------------------------

// A still of the viewport's camera on a renderer of its own (the viewport's canvas keeps no
// picture between frames), with the editor's tone mapping and shadows. The room environment
// is a texture of the viewport's renderer, so it is made again here.
async function picture(long, samples = 0) {
  const view = viewport.dom.getBoundingClientRect();
  const aspect = view.width / Math.max(1, view.height);
  const w = aspect >= 1 ? long : Math.round(long * aspect), h = aspect >= 1 ? Math.round(long / aspect) : long;
  const r = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true, alpha: true });
  try {
    r.setPixelRatio(1);
    r.setSize(w, h, false);
    r.toneMapping = editor.config.getKey("project/renderer/toneMapping");
    r.toneMappingExposure = editor.config.getKey("project/renderer/toneMappingExposure");
    r.shadowMap.enabled = editor.config.getKey("project/renderer/shadows");
    r.shadowMap.type = editor.config.getKey("project/renderer/shadowType");
    const camera = editor.viewportCamera.clone();
    if (camera.isPerspectiveCamera) { camera.aspect = w / h; camera.updateProjectionMatrix(); }
    const scene = editor.scene, kept = scene.environment;
    let pmrem = null;
    if (kept?.isRenderTargetTexture) {
      pmrem = new THREE.PMREMGenerator(r);
      scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    }
    let out = r.domElement;
    try {
      ground.shadow(r, scene);
      if (samples > 0 && ground.group.parent && ground.group.visible) out = await traceOverGround(r, scene, camera, samples, w, h);
      else if (samples > 0) await pathTrace(r, scene, camera, samples);
      else r.render(scene, camera);
    } finally {
      scene.environment = kept;
      pmrem?.dispose();
      ground.forget(r);
      refreshShadow();
    }
    return await new Promise((ok) => out.toBlob(ok, "image/png"));
  } finally {
    r.dispose();
  }
}

// The path tracer has no shadow catcher, so with a ground the picture is made in two layers:
// the quick render (photo floor, contact shadows, background), then the objects alone traced
// on a transparent background and laid over it.
async function traceOverGround(r, scene, camera, samples, w, h) {
  r.render(scene, camera);
  const out = Object.assign(document.createElement("canvas"), { width: w, height: h });
  const ctx = out.getContext("2d");
  ctx.drawImage(r.domElement, 0, 0);
  const parent = ground.group.parent, background = scene.background;
  parent.remove(ground.group);
  scene.background = null;
  try {
    r.setClearColor(0x000000, 0);
    r.clear();
    await pathTrace(r, scene, camera, samples);
  } finally {
    parent.add(ground.group);
    scene.background = background;
  }
  ctx.drawImage(r.domElement, 0, 0);
  return out;
}

// Light traced bounce by bounce (three-gpu-pathtracer, MIT): soft shadows, reflections and
// light between objects that the viewport only approximates. A sample a frame, so the page
// stays responsive; the note shows progress.
async function pathTrace(r, scene, camera, samples) {
  if (scene.environment?.isRenderTargetTexture) {
    throw new Error("path tracing needs HDR lighting: pick one of the HDRs under Lighting");
  }
  const tracer = new WebGLPathTracer(r);
  try {
    tracer.renderDelay = 0;
    tracer.fadeDuration = 0;
    tracer.minSamples = 1;
    tracer.tiles.set(2, 2);
    tracer.filterGlossyFactor = 0.5;
    tracer.setScene(scene, camera);   // the async form needs a BVH worker, which the frame's policy keeps out
    const started = performance.now();
    while (tracer.samples < samples) {
      if (tracer.isCompiling) { await new Promise((ok) => setTimeout(ok, 50)); continue; }
      tracer.renderSample();
      if (Math.floor(tracer.samples) % 8 === 0) {
        working(`Tracing light: ${Math.floor(tracer.samples)} of ${samples} samples`);
        await new Promise((ok) => setTimeout(ok, 0));
      }
      if (performance.now() - started > 600000) break;   // ten minutes at most
    }
  } finally {
    // WebGLPathTracer.dispose() in 0.0.23 reads a field it never sets (_renderQuad), so its parts
    // are freed here instead.
    tracer._pathTracer?.dispose();
    tracer._lowResPathTracer?.dispose();
    tracer._quad?.dispose?.();
    tracer._quad?.material?.dispose?.();
  }
}

// ---- low-poly to realistic (forgehorde-realism.js) ----------------------------------------

function realismTarget() {
  const o = editor.selected;
  if (o && o !== editor.scene && o !== editor.camera) return o;
  return editor.scene;
}

async function withGroundAway(fn) {
  const parent = ground.group.parent;
  if (parent) parent.remove(ground.group);
  try { return await fn(); } finally { if (parent) parent.add(ground.group); }
}

async function realisticViews() {
  const target = realismTarget();
  const canvas = await withGroundAway(() => realism.views(editor.scene, target));
  return { blob: await new Promise((ok) => canvas.toBlob(ok, "image/png")), name: target.name || "the scene" };
}

async function realisticBake(blob) {
  const target = realismTarget();
  const baked = await withGroundAway(() => realism.bake(target, blob));
  const done = baked.filter((b) => b.texture);
  // the mesh gets its fresh UVs and a plain material with the painted texture (the old maps
  // belonged to the old UVs); the PBR maps tool can make the rest from the texture
  for (const { mesh, texture, geometry } of done) {
    const old = Array.isArray(mesh.material) ? mesh.material[0] : mesh.material;
    const m = new THREE.MeshStandardMaterial({ map: texture, roughness: old.roughness ?? 0.8, metalness: old.metalness ?? 0,
      name: `${old.name || mesh.name || "material"} (realistic)` });
    editor.execute(new MultiCmdsCommand(editor, [new SetGeometryCommand(editor, mesh, geometry),
      new SetMaterialCommand(editor, mesh, m)]), "Make realistic");
  }
  if (!done.length) throw new Error(baked.length ? "none of these meshes has UVs to paint" : "no meshes to paint");
  const skipped = baked.filter((b) => b.skipped).map((b) => b.mesh.name || "a mesh");
  // the same four views of the painted model, to set beside the redraw
  const after = await withGroundAway(() => realism.views(editor.scene, target));
  return { after: await new Promise((ok) => after.toBlob(ok, "image/png")), painted: done.length, skipped };
}

async function model() {
  const optimized = [];
  editor.scene.traverse((o) => { for (const a of o.animations || []) optimized.push(a.clone().optimize()); });
  const parent = ground.group.parent;
  if (parent) parent.remove(ground.group);
  let buffer;
  try { buffer = await new GLTFExporter().parseAsync(editor.scene, { binary: true, animations: optimized }); }
  finally { if (parent) parent.add(ground.group); }
  return new Blob([buffer], { type: "model/gltf-binary" });
}

// The viewport's camera and shape, for the Lit render (which draws the scene in its own frame).
function viewCamera() {
  const c = editor.viewportCamera, view = viewport.dom.getBoundingClientRect();
  c.updateMatrixWorld(true);
  return { camera: { position: c.position.toArray(), quaternion: c.quaternion.toArray(), fov: c.fov ?? 50, near: c.near, far: c.far },
    aspect: view.width / Math.max(1, view.height) };
}

// ---- messages from the Scene page ----------------------------------------------------

window.addEventListener("message", async (e) => {
  if (e.source !== window.parent) return;
  const m = e.data || {};
  try {
    if (m.type === "open") {
      quiet = true;
      try {
        editor.clear();
        if (m.project) await editor.fromJSON(m.project);
        await applyLighting(m.lighting || {});
      } finally { quiet = false; }
    } else if (m.type === "lighting") {
      await applyLighting(m.lighting);
      changed();
    } else if (m.type === "import") {
      editor.loader.loadFiles(m.files);
    } else if (m.type === "realistic-views") {
      working("Drawing four views...");
      try { send({ type: "realistic-views", id: m.id, ...(await realisticViews()) }); } finally { working(""); }
    } else if (m.type === "realistic-bake") {
      working("Painting the redrawn views onto the model...");
      try { send({ type: "realistic-bake", id: m.id, ...(await realisticBake(m.blob)) }); } finally { working(""); }
    } else if (m.type === "tiling") {
      tiling(Number(m.repeat) || 1);
    } else if (m.type === "material") {
      await material(m);
    } else if (m.type === "picture") {
      working("Drawing the picture...");
      try { send({ type: "picture", id: m.id, blob: await picture(m.long || 1920, m.samples || 0) }); } finally { working(""); }
    } else if (m.type === "model") {
      working("Writing the GLB...");
      try { send({ type: "model", id: m.id, blob: await model() }); } finally { working(""); }
    } else if (m.type === "camera") {
      send({ type: "camera", id: m.id, ...viewCamera() });
    }
  } catch (err) {
    send({ type: "error", id: m.id, message: err.message || String(err) });
  }
});

send({ type: "ready" });

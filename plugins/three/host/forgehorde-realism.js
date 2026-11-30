// Low-poly to realistic, in the Scene editor's frame: the selected object (or the whole scene)
// drawn from four sides into one 2 x 2 picture, redrawn as a photograph by the page (FLUX.2 Klein
// with that picture as its reference; one picture so the four views stay alike), then projected
// back onto the object's own texture.
//
//   views(target)        -> a 1024 x 1024 PNG: front, right / back, left; neutral room light,
//                           mid-grey background. Keeps the four cameras and their depth.
//   bake(target, grid)   -> each mesh with UVs gets a new base colour texture: every texel is
//                           placed where the four cameras saw it, takes the redrawn colour from
//                           the views that see it (nearer square-on counts more), keeps its old
//                           colour where none does, then the UV islands are grown a few texels
//                           so seams do not show. Returns [{mesh, texture, blob}].
//
// The projection runs on the GPU in UV space: each mesh drawn with its UVs as positions, so one
// fragment per texel, knowing its point and normal in the world.
import * as THREE from "three";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";

const VIEW = 512;                 // each view, so the grid is 1024
const TEXTURE = 2048;             // baked texture size
const LAYER = 7;                  // a camera layer only the target is on while views are drawn
const ELEVATION = THREE.MathUtils.degToRad(18);
const AZIMUTHS = [0, 90, 180, 270].map(THREE.MathUtils.degToRad);   // front, right, back, left
export const VIEW_NAMES = ["front", "right", "back", "left"];

let state = null;   // {renderer, cameras, depths, target}

function renderer() {
  if (!state?.renderer) {
    const r = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true, alpha: true });
    r.setPixelRatio(1);
    r.toneMapping = THREE.ACESFilmicToneMapping;
    return r;
  }
  return state.renderer;
}

function meshesOf(target) {
  const out = [];
  target.traverse((o) => { if (o.isMesh && o.visible && !o.userData.forgeLighting) out.push(o); });
  return out;
}

function onLayer(target, on) {
  target.traverse((o) => { if (on) o.layers.enable(LAYER); else o.layers.disable(LAYER); });
}

export function views(scene, target) {
  const r = renderer();
  const box = new THREE.Box3().setFromObject(target);
  if (box.isEmpty()) throw new Error("nothing to draw: select an object with a shape");
  const centre = box.getCenter(new THREE.Vector3());
  const radius = box.getBoundingSphere(new THREE.Sphere()).radius;
  const half = radius * 1.04;
  const cameras = AZIMUTHS.map((az) => {
    const c = new THREE.OrthographicCamera(-half, half, half, -half, radius * 0.01, radius * 6);
    const dir = new THREE.Vector3(Math.sin(az) * Math.cos(ELEVATION), Math.sin(ELEVATION), Math.cos(az) * Math.cos(ELEVATION));
    c.position.copy(centre).addScaledVector(dir, radius * 3);
    c.lookAt(centre);
    c.layers.set(LAYER);
    c.updateMatrixWorld();
    return c;
  });

  const pmrem = new THREE.PMREMGenerator(r);
  const room = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  const kept = { environment: scene.environment, background: scene.background };
  const depths = [];
  onLayer(target, true);
  try {
    scene.environment = room;
    scene.background = new THREE.Color(0x808080);
    r.setSize(VIEW * 2, VIEW * 2, false);
    r.setScissorTest(true);
    cameras.forEach((c, i) => {
      const x = (i % 2) * VIEW, y = i < 2 ? VIEW : 0;   // GL counts y from the bottom: front, right on top
      r.setViewport(x, y, VIEW, VIEW);
      r.setScissor(x, y, VIEW, VIEW);
      r.render(scene, c);
    });
    r.setScissorTest(false);
    const grid = document.createElement("canvas");
    grid.width = grid.height = VIEW * 2;
    grid.getContext("2d").drawImage(r.domElement, 0, 0);

    // depth from each camera, for what each one can see
    scene.background = null;
    for (const c of cameras) {
      const t = new THREE.WebGLRenderTarget(VIEW * 2, VIEW * 2);
      t.depthTexture = new THREE.DepthTexture(VIEW * 2, VIEW * 2);
      r.setRenderTarget(t);
      r.clear();
      r.render(scene, c);
      depths.push(t);
    }
    r.setRenderTarget(null);
    state?.depths?.forEach((t) => t.dispose());
    state = { renderer: r, cameras, depths, target };
    return grid;
  } finally {
    onLayer(target, false);
    scene.environment = kept.environment;
    scene.background = kept.background;
    room.dispose();
    pmrem.dispose();
  }
}

// ---- fresh UVs ---------------------------------------------------------------------------
// Low-poly models and three's own shapes often reuse UV space (every side of a box covers the
// whole square), so a projected bake would mix sides. The bake gives each mesh new UVs instead:
// every triangle laid flat at its true shape, sized by its area, packed into rows with a gap.
// Simple and overlap-free; best for models of a few thousand triangles.

const GAP = 3 / TEXTURE;          // texels between triangles

function flatTriangles(geometry) {
  const pos = geometry.attributes.position;
  const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3();
  const tris = [];
  for (let i = 0; i < pos.count; i += 3) {
    a.fromBufferAttribute(pos, i); b.fromBufferAttribute(pos, i + 1); c.fromBufferAttribute(pos, i + 2);
    const ab = b.clone().sub(a), ac = c.clone().sub(a);
    const len = ab.length() || 1e-9;
    const x = ab.clone().divideScalar(len);
    const cx = ac.dot(x), cy = Math.sqrt(Math.max(0, ac.lengthSq() - cx * cx));
    const pts = [[0, 0], [len, 0], [cx, cy]];
    const minX = Math.min(0, cx);
    for (const p of pts) p[0] -= minX;
    tris.push({ pts, w: Math.max(len, cx) - minX, h: cy });
  }
  return tris;
}

// Places every triangle at scale k into rows of width 1; returns the height used.
function pack(tris, k) {
  const order = [...tris.keys()].sort((i, j) => tris[j].h - tris[i].h);
  let x = GAP, y = GAP, row = 0;
  for (const i of order) {
    const t = tris[i], w = t.w * k, h = t.h * k;
    if (x + w + GAP > 1) { x = GAP; y += row + GAP; row = 0; }
    t.at = [x, y];
    x += w + GAP;
    row = Math.max(row, h);
  }
  return y + row + GAP;
}

export function unwrap(geometry) {
  const g = geometry.index ? geometry.toNonIndexed() : geometry.clone();
  if (!g.attributes.normal) g.computeVertexNormals();
  const tris = flatTriangles(g);
  let lo = 0, hi = 1e6;                       // the largest scale whose rows fit the square
  for (let n = 0; n < 40; n++) { const k = (lo + hi) / 2; if (pack(tris, k) <= 1) lo = k; else hi = k; }
  pack(tris, lo);
  const uv = new Float32Array(tris.length * 6);
  tris.forEach((t, i) => t.pts.forEach(([px, py], j) => {
    uv[i * 6 + j * 2] = t.at[0] + px * lo;
    uv[i * 6 + j * 2 + 1] = t.at[1] + py * lo;
  }));
  g.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
  g.clearGroups();
  return g;
}

// ---- projecting the redrawn views back ---------------------------------------------------

const VERTEX = /* glsl */`
  varying vec3 vWorld;
  varying vec3 vNormal;
  varying vec2 vUv;
  varying vec3 vColour;
  void main() {
    vUv = uv;
    #ifdef USE_COLOR
      vColour = color.rgb;
    #else
      vColour = vec3(1.0);
    #endif
    vec4 w = modelMatrix * vec4(position, 1.0);
    vWorld = w.xyz;
    vNormal = normalize(mat3(modelMatrix) * normal);
    gl_Position = vec4(uv * 2.0 - 1.0, 0.0, 1.0);   // the texel's own place in the texture
  }`;

const FRAGMENT = /* glsl */`
  uniform sampler2D grid;
  uniform sampler2D depth[4];
  uniform mat4 viewProj[4];
  uniform vec3 viewDir[4];
  uniform vec2 offset[4];
  uniform sampler2D original;
  uniform bool hasOriginal;
  uniform vec3 colour;
  varying vec3 vWorld;
  varying vec3 vNormal;
  varying vec2 vUv;
  varying vec3 vColour;

  vec4 seen(sampler2D d, mat4 vp, vec3 dir, vec2 off, vec3 n) {
    vec4 c = vp * vec4(vWorld, 1.0);
    vec3 ndc = c.xyz / c.w;
    vec2 s = ndc.xy * 0.5 + 0.5;
    if (any(lessThan(s, vec2(0.0))) || any(greaterThan(s, vec2(1.0)))) return vec4(0.0);
    float nearest = texture2D(d, s).r;
    float z = ndc.z * 0.5 + 0.5;
    if (z > nearest + 0.004) return vec4(0.0);           // hidden behind another part
    float facing = max(0.0, dot(n, -dir));
    float w = facing * facing * facing;                   // square-on views count most
    w *= smoothstep(0.0, 0.03, min(min(s.x, s.y), min(1.0 - s.x, 1.0 - s.y)));
    return vec4(texture2D(grid, off + s * 0.5).rgb * w, w);
  }

  void main() {
    vec3 n = normalize(vNormal);
    if (!gl_FrontFacing) n = -n;
    vec4 sum = seen(depth[0], viewProj[0], viewDir[0], offset[0], n)
             + seen(depth[1], viewProj[1], viewDir[1], offset[1], n)
             + seen(depth[2], viewProj[2], viewDir[2], offset[2], n)
             + seen(depth[3], viewProj[3], viewDir[3], offset[3], n);
    vec3 before = hasOriginal ? pow(texture2D(original, vUv).rgb, vec3(1.0 / 2.2))
                              : colour * pow(vColour, vec3(1.0 / 2.2));   // vertex colours are linear
    float k = smoothstep(0.0, 0.05, sum.a);               // unseen texels keep their colour
    vec3 after = sum.a > 0.0 ? sum.rgb / sum.a : before;
    gl_FragColor = vec4(mix(before, after, k), 1.0);
  }`;

// Grows each UV island outward over empty texels (alpha 0), `passes` texels, so filtering and
// mip maps never pull in the empty gaps.
function grow(img, size, passes) {
  const d = img.data;
  for (let p = 0; p < passes; p++) {
    const src = new Uint8ClampedArray(d);
    for (let y = 0; y < size; y++) {
      for (let x = 0; x < size; x++) {
        const i = (y * size + x) * 4;
        if (src[i + 3]) continue;
        let r = 0, g = 0, b = 0, n = 0;
        for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
          const xx = x + dx, yy = y + dy;
          if (xx < 0 || yy < 0 || xx >= size || yy >= size) continue;
          const j = (yy * size + xx) * 4;
          if (src[j + 3]) { r += src[j]; g += src[j + 1]; b += src[j + 2]; n++; }
        }
        if (n) { d[i] = r / n; d[i + 1] = g / n; d[i + 2] = b / n; d[i + 3] = 255; }
      }
    }
  }
}

export async function bake(target, gridBlob) {
  if (!state || state.target !== target) throw new Error("draw the views of this object first");
  const r = state.renderer;
  const url = URL.createObjectURL(gridBlob);
  const grid = await new THREE.TextureLoader().loadAsync(url);
  URL.revokeObjectURL(url);
  grid.colorSpace = THREE.NoColorSpace;   // sampled as stored: the bake writes sRGB values back out
  const uniforms = {
    grid: { value: grid },
    depth: { value: state.depths.map((t) => t.depthTexture) },
    viewProj: { value: state.cameras.map((c) => new THREE.Matrix4().multiplyMatrices(c.projectionMatrix, c.matrixWorldInverse)) },
    viewDir: { value: state.cameras.map((c) => c.getWorldDirection(new THREE.Vector3())) },
    offset: { value: [0, 1, 2, 3].map((i) => new THREE.Vector2((i % 2) * 0.5, i < 2 ? 0.5 : 0)) },
    original: { value: null },
    hasOriginal: { value: false },
    colour: { value: new THREE.Color(1, 1, 1) },
  };
  const material = new THREE.ShaderMaterial({ uniforms, vertexShader: VERTEX, fragmentShader: FRAGMENT,
    side: THREE.DoubleSide, depthTest: false, depthWrite: false });
  const target2 = new THREE.WebGLRenderTarget(TEXTURE, TEXTURE);
  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  const out = [];
  try {
    for (const mesh of meshesOf(target)) {
      if (!mesh.geometry.attributes.position) { out.push({ mesh, skipped: "no shape" }); continue; }
      const old = Array.isArray(mesh.material) ? mesh.material[0] : mesh.material;
      // unseen texels keep the old flat colour (the old texture belongs to the old UVs)
      uniforms.original.value = null;
      uniforms.hasOriginal.value = false;
      uniforms.colour.value = (old.color || new THREE.Color(1, 1, 1)).clone().convertLinearToSRGB();
      const geometry = unwrap(mesh.geometry);
      if (material.vertexColors !== !!geometry.attributes.color) {
        material.vertexColors = !!geometry.attributes.color;
        material.needsUpdate = true;
      }
      const flat = new THREE.Mesh(geometry, material);
      flat.matrixAutoUpdate = false;
      flat.matrix.copy(mesh.matrixWorld);
      flat.matrixWorld.copy(mesh.matrixWorld);
      const one = new THREE.Scene();
      one.add(flat);
      flat.updateMatrixWorld = () => {};   // keep the world matrix copied above
      r.setRenderTarget(target2);
      r.setClearColor(0x000000, 0);
      r.clear();
      const tone = r.toneMapping;
      r.toneMapping = THREE.NoToneMapping;
      r.render(one, camera);
      r.toneMapping = tone;
      const px = new Uint8Array(TEXTURE * TEXTURE * 4);
      r.readRenderTargetPixels(target2, 0, 0, TEXTURE, TEXTURE, px);
      r.setRenderTarget(null);

      // rows come bottom (v = 0) first; textures that flip (three's own) want v = 1 at the top
      const flipY = true;   // the fresh UVs follow three's own convention
      const canvas = document.createElement("canvas");
      canvas.width = canvas.height = TEXTURE;
      const ctx = canvas.getContext("2d");
      const img = ctx.createImageData(TEXTURE, TEXTURE);
      for (let y = 0; y < TEXTURE; y++) {
        const row = flipY ? TEXTURE - 1 - y : y;
        img.data.set(px.subarray(y * TEXTURE * 4, (y + 1) * TEXTURE * 4), row * TEXTURE * 4);
      }
      grow(img, TEXTURE, 8);
      ctx.putImageData(img, 0, 0);
      const texture = new THREE.CanvasTexture(canvas);
      texture.flipY = flipY;
      texture.colorSpace = THREE.SRGBColorSpace;
      texture.anisotropy = 8;
      const blob = await new Promise((ok) => canvas.toBlob(ok, "image/png"));
      out.push({ mesh, texture, blob, geometry });
    }
  } finally {
    target2.dispose();
    material.dispose();
    grid.dispose();
  }
  return out;
}

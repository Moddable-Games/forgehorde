// The Scene editor's ground, part of the lighting (never saved in the project or a GLB):
//   "shadow"  soft contact shadows under every object, on a see-through plane at y = 0
//   "floor"   the HDR's own floor projected onto the ground (three.js GroundedSkybox), so
//             objects stand in the photograph, with the same contact shadows
// Contact shadows follow three.js's webgl_shadow_contact example (MIT): the scene drawn from
// below as depth, darker where closer, blurred twice. Each renderer that draws the scene needs
// its own shadow texture, so `shadowFor(renderer)` makes one per renderer.
import * as THREE from "three";
import { GroundedSkybox } from "three/addons/objects/GroundedSkybox.js";
import { HorizontalBlurShader } from "three/addons/shaders/HorizontalBlurShader.js";
import { VerticalBlurShader } from "three/addons/shaders/VerticalBlurShader.js";

const SIZE = 40;          // the shadow plane, in scene units
const HEIGHT = 4;         // how far above the ground objects still cast a contact shadow
const RESOLUTION = 1024;
const BLUR = 1.6;
const DARKNESS = 2.4;
const OPACITY = 1;
// The floor is projected as if the photo were taken from `height` above it: it looks right seen
// from about that height, so the frame passes the viewing camera's height (1.5 to 30).
const FLOOR_RADIUS = 200;

export const GROUND_NAME = "Ground (from lighting)";

// ---- contact shadows -----------------------------------------------------------------

function shadowMaker(renderer) {
  const target = new THREE.WebGLRenderTarget(RESOLUTION, RESOLUTION);
  const blurTarget = new THREE.WebGLRenderTarget(RESOLUTION, RESOLUTION);
  target.texture.generateMipmaps = blurTarget.texture.generateMipmaps = false;

  const camera = new THREE.OrthographicCamera(-SIZE / 2, SIZE / 2, SIZE / 2, -SIZE / 2, 0, HEIGHT);
  camera.rotation.x = Math.PI / 2;   // looking up from the ground

  const depth = new THREE.MeshDepthMaterial();
  depth.userData.darkness = { value: DARKNESS };
  depth.onBeforeCompile = (shader) => {
    shader.uniforms.darkness = depth.userData.darkness;
    shader.fragmentShader = `uniform float darkness;\n${shader.fragmentShader.replace(
      "gl_FragColor = vec4( vec3( 1.0 - fragCoordZ ), opacity );",
      "gl_FragColor = vec4( vec3( 0.0 ), ( 1.0 - fragCoordZ ) * darkness );")}`;
  };
  depth.depthTest = depth.depthWrite = false;

  const horizontal = new THREE.ShaderMaterial(HorizontalBlurShader);
  const vertical = new THREE.ShaderMaterial(VerticalBlurShader);
  horizontal.depthTest = vertical.depthTest = false;
  const blurPlane = new THREE.Mesh(new THREE.PlaneGeometry(SIZE, SIZE).rotateX(Math.PI / 2));

  function blur(amount) {
    horizontal.uniforms.tDiffuse.value = target.texture;
    horizontal.uniforms.h.value = amount / 256;
    blurPlane.material = horizontal;
    renderer.setRenderTarget(blurTarget);
    renderer.render(blurPlane, camera);
    vertical.uniforms.tDiffuse.value = blurTarget.texture;
    vertical.uniforms.v.value = amount / 256;
    blurPlane.material = vertical;
    renderer.setRenderTarget(target);
    renderer.render(blurPlane, camera);
  }

  // Draws the shadow of everything in `scene` except `skip` (the ground itself).
  function update(scene, skip) {
    const kept = { background: scene.background, override: scene.overrideMaterial, visible: skip.visible,
      target: renderer.getRenderTarget(), alpha: renderer.getClearAlpha(), tone: renderer.toneMapping };
    try {
      skip.visible = false;
      scene.background = null;
      scene.overrideMaterial = depth;
      renderer.toneMapping = THREE.NoToneMapping;
      renderer.setClearAlpha(0);
      renderer.setRenderTarget(target);
      renderer.clear();
      renderer.render(scene, camera);
      scene.overrideMaterial = null;
      blur(BLUR);
      blur(BLUR * 0.4);
    } finally {
      scene.background = kept.background;
      scene.overrideMaterial = kept.override;
      skip.visible = kept.visible;
      renderer.toneMapping = kept.tone;
      renderer.setRenderTarget(kept.target);
      renderer.setClearAlpha(kept.alpha);
    }
    return target.texture;
  }

  function dispose() {
    target.dispose(); blurTarget.dispose(); depth.dispose(); horizontal.dispose(); vertical.dispose();
  }
  return { update, dispose };
}

// ---- the ground group ----------------------------------------------------------------

export function makeGround() {
  const group = new THREE.Group();
  group.name = GROUND_NAME;
  group.userData.forgeLighting = "ground";

  const plane = new THREE.Mesh(new THREE.PlaneGeometry(SIZE, SIZE).rotateX(Math.PI / 2),
    new THREE.MeshBasicMaterial({ transparent: true, opacity: OPACITY, depthWrite: false }));
  plane.scale.y = -1;            // the texture was drawn looking up
  plane.renderOrder = 1;
  plane.position.y = 0.001;
  plane.name = "Contact shadow";
  group.add(plane);

  const makers = new Map();      // renderer -> shadow maker
  let floor = null;

  return {
    group,
    // mode: "none" | "shadow" | "floor"; texture: the HDR (for "floor"); height: see FLOOR_RADIUS
    set(mode, texture, height = 5) {
      group.visible = mode !== "none";
      if (floor) { group.remove(floor); floor.geometry.dispose(); floor.material.dispose(); floor = null; }
      if (mode === "floor" && texture) {
        const h = Math.min(30, Math.max(1.5, height));
        floor = new GroundedSkybox(texture, h, FLOOR_RADIUS);
        floor.position.y = h - 0.001;
        floor.name = "Floor from the HDR";
        group.add(floor);
      }
    },
    get mode() { return !group.visible ? "none" : floor ? "floor" : "shadow"; },
    // Redraws the contact shadow with this renderer and shows it.
    shadow(renderer, scene) {
      if (!group.visible) return;
      if (!makers.has(renderer)) makers.set(renderer, shadowMaker(renderer));
      plane.material.map = makers.get(renderer).update(scene, group);
      plane.material.needsUpdate = true;
    },
    forget(renderer) {
      makers.get(renderer)?.dispose();
      makers.delete(renderer);
    },
  };
}

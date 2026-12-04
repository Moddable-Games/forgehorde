// Lit render: a still of the Scene editor's scene lit by directed-lighting (MIT, three.js r187,
// WebGPU): a sky with a sun at the chosen hour, sun shadows, sky reflections, fog and the look's
// colour grade, bloom and haze.
//
// Scene page -> frame: render {id, glb: Blob, camera: {position, quaternion, fov, near, far},
//                              look, hour, width, height}
// Frame -> Scene page: ready {lit: true, webgpu}, lit {id, blob}, error {id, message}
//
// Each render starts from nothing (renderer, scene, rig) and is disposed afterwards, so a look
// never leaks into the next picture. The kit's effects settle over frames (exposure, fog, shadow
// cascades), so a number of frames are drawn before the one that is kept.
import * as THREE from "three/webgpu";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { createRenderer, createDirectedLighting } from "directed-lighting";

const SETTLE_FRAMES = 90;
const send = (message) => window.parent.postMessage(message, "*");
const nextFrame = () => new Promise((ok) => requestAnimationFrame(() => ok()));

async function render({ glb, camera: view, look, hour, width, height }) {
  const { renderer } = await createRenderer();
  let rig = null;
  try {
    renderer.setPixelRatio(1);
    renderer.setSize(width, height, false);
    document.body.append(renderer.domElement);

    const scene = new THREE.Scene();
    const gltf = await new GLTFLoader().parseAsync(await glb.arrayBuffer(), "");
    scene.add(gltf.scene);

    const camera = new THREE.PerspectiveCamera(view.fov, width / height, view.near, view.far);
    camera.position.fromArray(view.position);
    camera.quaternion.fromArray(view.quaternion);
    camera.updateMatrixWorld(true);

    // query: null keeps the page's address out of it; look null is the kit's plain daylight
    rig = createDirectedLighting(renderer, scene, camera, {
      query: null, look: look || null, hour: Number.isFinite(hour) ? hour : 14.3, enableDust: false,
    });
    rig.prepareGLTF(gltf);
    for (let i = 0; i < SETTLE_FRAMES; i++) {
      rig.update(1 / 30);
      rig.render();
      await nextFrame();
    }
    rig.update(1 / 30);
    rig.render();
    // the canvas is read in the same task as the frame it shows, before it is presented
    return await new Promise((ok, no) => renderer.domElement.toBlob((b) => (b ? ok(b) : no(new Error("the frame could not be read"))), "image/png"));
  } finally {
    rig?.dispose?.();
    renderer.domElement.remove();
    renderer.dispose();
  }
}

window.addEventListener("message", async (e) => {
  if (e.source !== window.parent) return;
  const m = e.data || {};
  if (m.type !== "render") return;
  try {
    send({ type: "lit", id: m.id, blob: await render(m) });
  } catch (err) {
    send({ type: "error", id: m.id, message: `Lit render: ${err.message || err}` });
  }
});

send({ type: "ready", lit: true, webgpu: !!navigator.gpu });

// Parallax scene: reads scene.json (written by the ForgeHorde parallax tool)
// and moves each layer by its depth factor.
//
// In a browser the pointer (or a phone's tilt) steers the camera; with
// neither, it drifts slowly on its own, unless the viewer prefers reduced
// motion. As an OpenFilm page (window.film), the camera instead follows the
// tool's own looping move exactly at each time t, so the same t always draws
// the same picture, as OpenFilm requires and as the tool's MP4 render does.
//
// A figure layer (an animated WebP of a character standing on the foreground)
// is just another image moving with the foreground. Weather (weather.js, from
// scene.json "weather") is a canvas placed like a layer: fog just behind the
// foreground, everything else on top.
(function () {
  const scene = document.getElementById("scene");
  let data = null;
  let layers = [];
  let filming = false;
  let effects = [];   // weather.js effects: fog behind the ground, the rest in front
  const skies = [];   // [{ g: canvas 2D context, effects }]
  let phase = 0;    // loop phase for the weather, 0..1

  // The tool's camera moves (render.py motion()): x and y in -1..1, zoom 0..1.
  function motion(name, p) {
    const s = Math.sin(2 * Math.PI * p);
    const c = Math.cos(2 * Math.PI * p);
    if (name === "orbit") return { x: c, y: 0.5 * s, z: 0 };
    if (name === "circle") return { x: c, y: s, z: 0 };
    if (name === "push") return { x: 0, y: 0, z: (1 - c) / 2 };
    if (name === "rise") return { x: 0, y: s, z: 0 };
    return { x: s, y: 0, z: 0 };   // drift
  }

  // Place every layer for a camera at (x, y) with zoom z. Shifts are a share
  // of the scene's width (translate % of the picture's own width and height).
  function place(x, y, z) {
    for (const layer of layers) {
      const dx = x * data.reach * layer.factor * 100;
      const dy = y * data.reach * layer.factor * 100 * (data.width / data.height);
      const scale = 1 + data.zoom * z * Math.max(layer.factor, 0) + 0.01 * z;
      layer.img.style.transform = `translate3d(${dx}%, ${dy}%, 0) scale(${scale})`;
    }
    const px = data.reach * data.width;   // in the picture's own pixels, as weather.py draws it
    for (const s of skies) {
      s.g.clearRect(0, 0, data.width, data.height);
      for (const e of s.effects) e.draw(s.g, phase, x * px, y * px);
    }
  }

  const loaded = (async () => {
    data = await (await fetch("scene.json")).json();
    scene.style.setProperty("--aspect", data.width / data.height);
    scene.style.setProperty("--over", data.over);
    // far first, so nearer layers sit on top
    layers = data.layers.slice().reverse().map((layer) => {
      const img = new Image();
      img.src = layer.file;
      img.alt = "";
      scene.append(img);
      return { img, factor: layer.factor, figure: !!layer.figure };
    });
    effects = window.ParallaxWeather ? window.ParallaxWeather.make(data.weather, data.width, data.height, data.seconds) : [];
    // fog goes just behind the nearest ground layer (and any figure on it), the rest on top
    const ground = layers.filter((l) => !l.figure).pop();
    for (const behind of [true, false]) {
      const mine = effects.filter((e) => e.behind === behind);
      if (!mine.length) continue;
      const canvas = document.createElement("canvas");
      canvas.className = "weather";
      canvas.width = data.width;
      canvas.height = data.height;
      if (behind && ground) scene.insertBefore(canvas, ground.img);
      else scene.append(canvas);
      skies.push({ g: canvas.getContext("2d"), effects: mine });
    }
    await Promise.all([...layers.map((layer) => layer.img.decode()), ...effects.map((e) => e.ready)]);
    if (!filming) requestAnimationFrame(tick);
  })();

  // OpenFilm: frame(t) draws the moment t of the tool's loop.
  window.film = {
    ready: loaded,
    get duration() { return data ? data.seconds : 6; },
    frame(t) {
      filming = true;
      phase = (t / data.seconds) % 1;
      const m = motion(data.motion, phase);
      place(m.x, m.y, m.z);
    },
  };

  // Browser: pointer or tilt steers; idle drift otherwise.
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const target = { x: 0, y: 0 };
  const camera = { x: 0, y: 0 };
  let steered = 0;   // time of the last pointer or tilt input

  addEventListener("pointermove", (e) => {
    const box = scene.getBoundingClientRect();
    target.x = Math.max(-1, Math.min(1, ((e.clientX - box.left) / box.width) * 2 - 1));
    target.y = Math.max(-1, Math.min(1, ((e.clientY - box.top) / box.height) * 2 - 1));
    steered = performance.now();
  });
  addEventListener("deviceorientation", (e) => {
    if (e.gamma == null) return;
    target.x = Math.max(-1, Math.min(1, e.gamma / 25));
    target.y = Math.max(-1, Math.min(1, (e.beta - 45) / 25));
    steered = performance.now();
  });

  function tick(now) {
    if (filming) return;
    if (!calm && now - steered > 3000) {   // idle: slow drift
      target.x = Math.sin(now / 2400);
      target.y = 0.4 * Math.sin(now / 3700);
    }
    phase = (now / 1000 / data.seconds) % 1;
    camera.x += (target.x - camera.x) * 0.08;
    camera.y += (target.y - camera.y) * 0.08;
    place(-camera.x, -camera.y, 0);   // pointer right: near layers slide left
    requestAnimationFrame(tick);
  }
})();

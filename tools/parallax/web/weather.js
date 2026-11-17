// Weather over the parallax page: the browser twin of tools/parallax/weather.py.
// scene.json carries the preset already resolved (style, speed, wind, density,
// sheets), so the tables live only in weather.py. Particles (rain, snow, embers,
// leaves, ...) are two sheets, far and near, that follow the camera by their own
// amount; fog is a tileable noise picture (fog.png) drifting on a small circle,
// heavier towards the bottom, drawn behind the nearest layer.
//
// Everything is a function of the loop phase p in [0, 1), from a seeded random
// generator, so the same moment always draws the same picture (OpenFilm needs that).
window.ParallaxWeather = (function () {
  function rng(seed) {   // mulberry32
    let a = seed >>> 0;
    return () => {
      a = (a + 0x6d2b79f5) >>> 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  const uniform = (r, lo, hi) => lo + (hi - lo) * r();
  const whole = (v) => (v === 0 ? 0 : Math.sign(v) * Math.max(1, Math.round(Math.abs(v))));
  const TAU = 2 * Math.PI;

  // ---- particles ----------------------------------------------------------------
  function particles(cfg, w, h, seconds) {
    const st = cfg.style;
    const r = rng(cfg.seed);
    const per6 = seconds / 6;
    const tan = cfg.wind * cfg.slant;
    const sheets = cfg.sheets.map((sh) => {
      const n = Math.max(1, Math.floor(cfg.density * sh.share));
      const margin = st.size[1] * 2 + (st.sway || 0) + 20;
      const span = h + 2 * margin;
      const base = st.fall * cfg.speed * sh.fall * per6;
      const side = span * Math.abs(tan);
      const p = [];
      for (let k = 0; k < n; k++) {
        let turns = base ? whole(base) : 0;
        if (Math.abs(base) >= 3) turns += Math.floor(r() * 3) - 1;
        p.push({
          size: uniform(r, st.size[0], st.size[1]) * sh.scale,
          turns,
          x: uniform(r, -margin - (tan > 0 ? side : 0), w + margin + (tan < 0 ? side : 0)),
          y: r() * span,
          colour: st.colours[Math.floor(r() * st.colours.length)],
          a: uniform(r, st.alpha[0], st.alpha[1]) * sh.alpha,
          swayK: st.sway ? 1 + Math.floor(r() * 3) : 0,
          swayK2: 1 + Math.floor(r() * 2),
          ph: [r() * TAU, r() * TAU, r() * TAU],
          spin: st.spin ? (r() < 0.5 ? -1 : 1) * whole(st.spin * per6) : 0,
          flick: st.flicker ? Math.max(1, Math.floor(st.flicker * per6 * 0.6)) + Math.floor(r() * (st.flicker * per6 * 0.8 + 2)) : 0,
        });
      }
      return { ...sh, margin, span, p };
    });

    function draw(g, t, camX, camY) {
      g.globalCompositeOperation = st.blend === "add" ? "lighter" : "source-over";
      for (const s of sheets) {
        const ox = camX * s.camera, oy = camY * s.camera;
        for (const q of s.p) {
          let head, y;
          if (st.fall === 0) {   // hovering (fireflies)
            y = q.y - s.margin + oy + st.sway * s.scale * Math.cos(TAU * q.swayK2 * t + q.ph[1]);
            head = y;
          } else {
            head = (((q.y + t * q.turns * s.span + oy) % s.span) + s.span) % s.span;
            y = head - s.margin;
          }
          const x = q.x + head * tan + ox + (st.sway || 0) * s.scale * Math.sin(TAU * q.swayK * t + q.ph[0]);
          let a = q.a;
          if (st.flicker) a *= 0.5 + 0.5 * Math.sin(TAU * q.flick * t + q.ph[2]) ** 2;
          g.globalAlpha = Math.min(1, a);
          g.fillStyle = g.strokeStyle = q.colour;
          if (st.shape === "streak") {
            const ln = Math.hypot(1, tan);
            g.lineWidth = 1;
            g.beginPath();
            g.moveTo(x - (tan / ln) * q.size, y - q.size / ln);
            g.lineTo(x, y);
            g.stroke();
          } else if (st.shape === "flake") {
            const ang = q.ph[2] + TAU * q.spin * t;
            g.beginPath();
            g.ellipse(x, y, q.size / 2, Math.max(1, q.size * 0.45 * Math.abs(Math.cos(ang)) + 1) / 2, ang, 0, TAU);
            g.fill();
          } else {   // dot, glow
            if (st.shape === "glow") {
              g.shadowColor = q.colour;
              g.shadowBlur = 6 * s.scale + 3;
            }
            g.beginPath();
            g.arc(x, y, Math.max(0.5, q.size / 2), 0, TAU);
            g.fill();
            g.shadowBlur = 0;
          }
        }
      }
      g.globalAlpha = 1;
      g.globalCompositeOperation = "source-over";
      if (st.haze) {   // sand: a tint over everything
        g.globalAlpha = st.haze[1];
        g.fillStyle = st.haze[0];
        g.fillRect(0, 0, w, h);
        g.globalAlpha = 1;
      }
    }
    return { behind: false, ready: Promise.resolve(), draw };
  }

  // ---- fog: worked at the noise's own quarter size, then drawn scaled up -----------
  function fog(cfg, w, h) {
    const [tw, th] = cfg.tile;
    const img = new Image();
    img.src = cfg.noise;
    let noise = null;
    const small = document.createElement("canvas");
    small.width = Math.round(w / 4);
    small.height = Math.round(h / 4);
    const sg = small.getContext("2d");
    const out = sg.createImageData(small.width, small.height);
    const col = [1, 3, 5].map((i) => parseInt(cfg.colour.slice(i, i + 2), 16));
    // thickest where the visible ground starts (cfg.floor: per 4 px column, a share of the
    // height; weather.py Fog.floor), not at the frame's bottom behind a rooftop
    const weight = new Float32Array(small.width * small.height);
    for (let x = 0; x < small.width; x++) {
      const fl = cfg.floor ? cfg.floor[Math.min(cfg.floor.length - 1, x)] : 1;
      const top = fl * (1 - cfg.height);
      for (let y = 0; y < small.height; y++) {
        const r = Math.min(1, Math.max(0, (y / small.height - top) / Math.max(1e-3, (fl - top) * 0.7)));
        weight[y * small.width + x] = r * r * (3 - 2 * r);
      }
    }
    const ready = img.decode().then(() => {
      const c = document.createElement("canvas");
      c.width = tw;
      c.height = th;
      const g = c.getContext("2d");
      g.drawImage(img, 0, 0);
      const px = g.getImageData(0, 0, tw, th).data;
      noise = new Float32Array(tw * th);
      for (let i = 0; i < noise.length; i++) noise[i] = cfg.lo + (px[i * 4] / 255) * (cfg.hi - cfg.lo);
    });
    const sample = (x, y) => noise[(((Math.floor(y) % th) + th) % th) * tw + (((Math.floor(x) % tw) + tw) % tw)];

    function draw(g, t, camX, camY) {
      if (!noise) return;
      const a2 = TAU * t;
      const offs = [[1, 1.0], [-1, 0.6]].map(([sign, mul]) => [
        cfg.radius * mul * Math.cos(sign * a2) - (camX * 0.6) / 4,
        cfg.radius * mul * 0.35 * Math.sin(sign * a2) - (camY * 0.6) / 4,
      ]);
      const strength = cfg.opacity * Math.min(1.5, cfg.density);
      const d = out.data;
      for (let y = 0, i = 0; y < small.height; y++) {
        for (let x = 0; x < small.width; x++, i += 4) {
          const wy = weight[y * small.width + x];
          let a = 0;
          if (wy > 0) {
            const n = 0.6 * sample(x + offs[0][0], y + offs[0][1]) + 0.4 * sample(x + offs[1][0], y + offs[1][1]);
            a = Math.min(1, Math.max(0, 0.55 + 0.45 * n * cfg.density)) * wy * strength;
          }
          d[i] = col[0]; d[i + 1] = col[1]; d[i + 2] = col[2]; d[i + 3] = a * 255;
        }
      }
      sg.putImageData(out, 0, 0);
      g.imageSmoothingEnabled = true;
      g.drawImage(small, 0, 0, w, h);
    }
    return { behind: true, ready, draw };
  }

  return {
    // scene.json "weather": a list of effects (a mix), or one, or null
    make(cfgs, w, h, seconds) {
      if (!cfgs) return [];
      return (Array.isArray(cfgs) ? cfgs : [cfgs]).map((cfg) =>
        cfg.kind === "fog" ? fog(cfg, w, h) : particles(cfg, w, h, seconds));
    },
  };
})();

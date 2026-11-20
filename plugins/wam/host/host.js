// ForgeHorde's WAM host: one WAM instrument in a sandboxed frame of the Audio editor.
//
// The frame is served at /wam/legacy/<id>/host.html (WAM 1 synths, whose files load from
// paths relative to their own folder) or /wam/wam2/<id>/host.html (WAM 2 plug-ins), with
// sandbox="allow-scripts" and no same-origin, so the plug-in's code cannot reach the
// ForgeHorde API (no cookie, and the frame's Content-Security-Policy only allows /wam/).
// It talks to the editor by messages only:
//   frame -> editor  {wam: "ready", id, api, label, params: [{id, label, min, max, def, type, units}]} once loaded
//                    {wam: "state", state, label} when the preset or a setting changes
//                    {wam: "rendered", job, rate, channels: [Float32Array...]}
//                    {wam: "error", job?, message}
//   editor -> frame  {wam: "state", state}   the track's saved choice
//                    {wam: "render", job, events: [{t, p, v, on} | {t, param, value}], seconds}
// state: {bank, patch} for WAM 1 synths (bank name, patch index), {params} for WAM 2.
"use strict";

(() => {
  const parts = location.pathname.split("/");   // ["", "wam", "legacy" | "wam2", id, "host.html"]
  const API = parts[2] === "legacy" ? "wam1" : "wam2";
  const ID = parts[3];
  const RATE = 44100;
  const LEAD = 0.1;   // seconds of quiet before the first note of a render (cut off again)
  const root = document.getElementById("wam");
  const post = (m, transfer) => parent.postMessage(m, "*", transfer || []);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  let state = { bank: null, patch: 0, params: {} };
  let live = null;          // the instrument playing through the speakers: {ctx, inst}
  let patchNames = [];
  let yoshimiRoot = null;

  function loadScript(src) {
    return new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = src;
      s.onload = resolve;
      s.onerror = () => reject(new Error(`${src} did not load`));
      document.head.append(s);
    });
  }

  // ---- WAM 1 synths: each its own way of loading banks and choosing a patch ----------

  async function yoshimiBank(name) {
    yoshimiRoot ||= await (await fetch("banks/root.json")).json();
    return yoshimiRoot.find((b) => b.name === name);
  }

  const LEGACY = {
    obxd: { scripts: ["obxd.js"], cls: () => WAM.OBXD, banks: async () => WAM.OBXD.banklist,
      load: (n, b) => n.loadBank("presets/" + b), pick: (n, i) => n.selectPatch(i) },
    dexed: { scripts: ["dexed.js"], cls: () => WAM.DEXED, banks: async () => WAM.DEXED.banklist,
      load: (n, b) => n.loadBank(b), pick: (n, i) => n.setPatch(n.getPatch(i)) },
    noisemaker: { scripts: ["noisemaker.js"], cls: () => WAM.NOISEMAKER, banks: async () => WAM.NOISEMAKER.banklist,
      load: (n, b) => n.loadBank(b), pick: (n, i) => n.selectPatch(i) },
    dx7: { scripts: ["dx7-lib.js", "dx7-awn.js"], cls: () => DX7, banks: async () => banklist,   // eslint-disable-line no-undef
      load: (n, b) => { n.lib ||= new DX7Library(); return n.lib.load(b); },   // eslint-disable-line no-undef
      pick: (n, i) => n.setPatch(n.lib.bank[i]) },
    yoshimi: { scripts: ["../assets/lib/gunzip.js", "yoshimi.js"], cls: () => WAM.YOSHIMI,
      banks: async () => { await yoshimiBank(""); return yoshimiRoot.map((b) => b.name); },
      load: async (n, b) => { n.bank = await yoshimiBank(b); return n.bank.instruments.map((x) => x.replace(/\.xiz$/, "")); },
      pick: async (n, i) => {
        const data = new Uint8Array(await (await fetch(`banks/${n.bank.name}/${n.bank.instruments[i]}`)).arrayBuffer());
        let xml;
        try { xml = new TextDecoder().decode(new Zlib.Gunzip(data).decompress()); }   // eslint-disable-line no-undef
        catch { xml = new TextDecoder().decode(data); }
        n.sendMessage("set", "patch", xml);
      } },
  };

  // ---- an instance of the instrument, in the live context or an offline one ----------

  let sdk = null, Plugin = null;

  // {node, midi(bytes, time), timed, names?}: timed instruments (WAM 2) take events with a
  // time; WAM 1 synths play a message the moment it arrives.
  async function instance(ctx) {
    if (API === "wam1") {
      const L = LEGACY[ID], Cls = L.cls();
      await Cls.importScripts(ctx);
      const n = new Cls(ctx);
      const inst = { node: n, timed: false, midi: (bytes) => n.onMidi(bytes), param: () => {} };   // WAM 1: no automation
      if (state.bank) {
        inst.names = await L.load(n, state.bank);
        await L.pick(n, state.patch || 0);
      }
      return inst;
    }
    sdk ||= await import(new URL("/wam/sdk/index.js", location.href).href);
    Plugin ||= (await import(new URL("index.js", location.href).href)).default;
    const [group] = await sdk.initializeWamHost(ctx);
    const w = await Plugin.createInstance(group, ctx);
    const inst = { node: w.audioNode, timed: true,
      midi: (bytes, time) => w.audioNode.scheduleEvents({ type: "wam-midi", time: time ?? ctx.currentTime, data: { bytes } }),
      // a setting at a moment (automation lanes in the editor)
      param: (id, value, time) => w.audioNode.scheduleEvents({ type: "wam-automation", time: time ?? ctx.currentTime, data: { id, value, normalized: false } }) };
    await applyParams(inst);
    return inst;
  }

  async function applyParams(inst) {
    const values = {};
    for (const [id, value] of Object.entries(state.params || {})) values[id] = { id, value, normalized: false };
    if (Object.keys(values).length) await inst.node.setParameterValues(values);
  }

  function label() {
    if (API === "wam2") return "";   // the editor names it after the plug-in
    return `${state.bank || ""}: ${patchNames[state.patch || 0] || `patch ${(state.patch || 0) + 1}`}`;
  }

  let announceTimer = null;
  function announce() {
    clearTimeout(announceTimer);
    announceTimer = setTimeout(() => post({ wam: "state", state: JSON.parse(JSON.stringify(state)), label: label() }), 150);
  }

  // ---- rendering notes to sound (OfflineAudioContext, faster than real time) ----------

  // settings first at a moment, then note-offs, then note-ons
  const byTime = (a, b) => a.t - b.t || (b.param ? 1 : 0) - (a.param ? 1 : 0) || (a.on ? 1 : 0) - (b.on ? 1 : 0);
  const midiOf = (e) => (e.on ? [0x90, e.p, Math.max(1, Math.min(127, Math.round(e.v ?? 100)))] : [0x80, e.p, 0]);

  // Firefox's OfflineAudioContext has no suspend(), which the offline render needs to hand
  // each note to the instrument at its moment. There the notes are played through the live
  // instrument in real time (heard as they record) and its output is captured.
  async function renderLive(job, events, seconds) {
    if (!live) throw new Error("the instrument is still loading");
    const ctx = live.ctx;
    if (ctx.state !== "running") {
      await Promise.race([ctx.resume(), sleep(800)]);
      if (ctx.state !== "running") throw new Error("the browser has not let the instrument play yet: press a key on its keyboard once, then try again");
    }
    const total = Math.ceil((seconds + LEAD) * ctx.sampleRate);
    post({ wam: "progress", job, text: `This browser records in real time: ${Math.ceil(seconds)} s, playing as it records...` });
    const tap = ctx.createScriptProcessor(4096, 2, 2), hush = ctx.createGain();
    hush.gain.value = 0;
    const left = new Float32Array(total), right = new Float32Array(total);
    const start = ctx.currentTime + 0.3;
    let filled = 0, done;
    const finished = new Promise((r) => { done = r; });
    tap.onaudioprocess = (e) => {
      const from = Math.round((e.playbackTime - start) * ctx.sampleRate);
      const a = e.inputBuffer.getChannelData(0), b = e.inputBuffer.getChannelData(Math.min(1, e.inputBuffer.numberOfChannels - 1));
      for (let i = 0; i < a.length; i++) {
        const at = from + i;
        if (at >= 0 && at < total) { left[at] = a[i]; right[at] = b[i]; filled = Math.max(filled, at + 1); }
      }
      if (from + a.length >= total) done();
    };
    live.inst.node.connect(tap);
    tap.connect(hush).connect(ctx.destination);
    const sorted = [...events].sort(byTime);
    const pitches = new Set(sorted.filter((e) => !e.param).map((e) => e.p));
    const timers = sorted.map((e) => {
      const at = start + LEAD + e.t;
      if (e.param) { live.inst.param(e.param, +e.value, at); return null; }
      if (live.inst.timed) { live.inst.midi(midiOf(e), at); return null; }
      return setTimeout(() => live.inst.midi(midiOf(e)), Math.max(0, (at - ctx.currentTime) * 1000));
    });
    await finished;
    timers.forEach((t) => t && clearTimeout(t));
    pitches.forEach((p) => live.inst.midi([0x80, p, 0]));
    live.inst.node.disconnect(tap);
    tap.disconnect();
    const skip = Math.round(LEAD * ctx.sampleRate);
    const channels = [left.slice(skip, filled), right.slice(skip, filled)];
    post({ wam: "rendered", job, rate: ctx.sampleRate, channels }, channels.map((c) => c.buffer));
  }

  async function render(job, events, seconds) {
    if (!(seconds > 0 && seconds <= 900)) throw new Error("a render is 0 to 900 seconds long");
    if (typeof OfflineAudioContext.prototype.suspend !== "function") return renderLive(job, events, seconds);
    const ctx = new OfflineAudioContext(2, Math.ceil((seconds + LEAD) * RATE), RATE);
    const inst = await instance(ctx);
    inst.node.connect(ctx.destination);
    const sorted = events.map((e) => ({ ...e, t: e.t + LEAD })).sort(byTime);
    // Offline rendering runs far ahead of messages to the audio thread, and an instrument's
    // processor only starts with the render. So the render stops once just after it starts
    // (the instrument takes its patch and settings) and then at every event: each is sent
    // while the render waits (WAM 2 with that moment's time), then it carries on.
    const q = 128 / RATE, groups = new Map([[2 * q, []]]);
    for (const e of sorted) {
      const at = Math.max(3 * q, Math.round(e.t / q) * q);
      if (!groups.has(at)) groups.set(at, []);
      groups.get(at).push(e);
    }
    for (const [at, list] of groups) {
      ctx.suspend(at).then(async () => {
        for (const e of list) e.param ? inst.param(e.param, +e.value, ctx.currentTime) : inst.midi(midiOf(e), ctx.currentTime);
        await sleep(list.length ? 15 : 400);
        ctx.resume();
      });
    }
    const buf = await ctx.startRendering();
    const skip = Math.round(LEAD * RATE);
    const channels = [0, 1].map((c) => buf.getChannelData(Math.min(c, buf.numberOfChannels - 1)).slice(skip));
    post({ wam: "rendered", job, rate: RATE, channels }, channels.map((c) => c.buffer));
  }

  // ---- the frame's own controls: presets or settings, and a keyboard to try it ---------

  const make = (tag, props = {}, ...kids) => {
    const n = Object.assign(document.createElement(tag), props);
    n.append(...kids.flat().filter((k) => k != null));
    return n;
  };
  const field = (text, control) => make("label", { className: "field" }, text, control);

  async function wake() {
    if (live.ctx.state !== "running") await live.ctx.resume();
  }

  function keyboard() {
    let base = 48;
    const held = new Map();   // pitch -> key element
    const box = make("div", { className: "keys" });
    const octave = make("span", { className: "note" });
    const on = async (p, keyEl) => {
      if (held.has(p)) return;
      await wake();
      held.set(p, keyEl);
      keyEl?.classList.add("down");
      live.inst.midi([0x90, p, 100]);
    };
    const off = (p) => {
      if (!held.has(p)) return;
      held.get(p)?.classList.remove("down");
      held.delete(p);
      live.inst.midi([0x80, p, 0]);
    };
    const draw = () => {
      box.replaceChildren();
      const whites = [];
      for (let p = base; p <= base + 24; p++) if (![1, 3, 6, 8, 10].includes(p % 12)) whites.push(p);
      const w = 100 / whites.length;
      for (let p = base; p <= base + 24; p++) {
        const black = [1, 3, 6, 8, 10].includes(p % 12);
        const k = make("div", { className: black ? "key black" : "key", title: name(p) });
        if (black) {
          const left = whites.filter((x) => x < p).length;
          k.style.setProperty("left", `${left * w - w * 0.3}%`);
          k.style.setProperty("width", `${w * 0.6}%`);
        }
        k.addEventListener("pointerdown", (e) => { k.setPointerCapture(e.pointerId); on(p, k); });
        k.addEventListener("pointerup", () => off(p));
        k.addEventListener("pointercancel", () => off(p));
        box.append(k);
      }
      octave.textContent = `${name(base)} to ${name(base + 24)}`;
    };
    const LETTERS = "awsedftgyhujkolp";
    addEventListener("keydown", (e) => {
      if (e.repeat || e.target.tagName === "SELECT" || e.target.tagName === "INPUT") return;
      if (e.key === "z" || e.key === "x") { held.forEach((_, p) => off(p)); base = Math.max(12, Math.min(96, base + (e.key === "z" ? -12 : 12))); draw(); return; }
      const i = LETTERS.indexOf(e.key);
      if (i >= 0) on(base + 12 + i, null);
    });
    addEventListener("keyup", (e) => {
      const i = LETTERS.indexOf(e.key);
      if (i >= 0) off(base + 12 + i);
    });
    draw();
    return [box, make("p", { className: "note" }, octave, ". Play with the mouse, or click here and type A to K (Z and X: octave).")];
  }

  const NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
  const name = (p) => NAMES[p % 12] + (Math.floor(p / 12) - 1);

  function presetControls(banks) {
    const L = LEGACY[ID];
    const patchSel = make("select");
    const fill = () => patchSel.replaceChildren(...patchNames.map((n, i) =>
      make("option", { value: String(i), selected: i === (state.patch || 0), textContent: String(n).trim() || `Patch ${i + 1}` })));
    const bankSel = make("select", {}, banks.map((b) => make("option", { value: b, selected: b === state.bank, textContent: b.replace(/\.(fxb|syx|xml)$/, "") })));
    bankSel.addEventListener("change", async () => {
      state.bank = bankSel.value;
      state.patch = 0;
      patchNames = (await L.load(live.inst.node, state.bank)) || [];
      await L.pick(live.inst.node, 0);
      fill();
      announce();
    });
    patchSel.addEventListener("change", async () => {
      state.patch = +patchSel.value;
      await L.pick(live.inst.node, state.patch);
      announce();
    });
    fill();
    return [field("Bank", bankSel), field("Preset", patchSel)];
  }

  async function settingControls() {
    const info = await live.inst.node.getParameterInfo();
    const values = await live.inst.node.getParameterValues(false);
    const box = make("div", { className: "params" });
    for (const [id, p] of Object.entries(info)) {
      const now = state.params?.[id] ?? values[id]?.value ?? p.defaultValue;
      const set = async (v) => {
        state.params = { ...(state.params || {}), [id]: v };
        await live.inst.node.setParameterValues({ [id]: { id, value: v, normalized: false } });
        announce();
      };
      let control;
      if (p.type === "choice" && p.choices?.length) {
        control = make("select", {}, p.choices.map((c, i) => make("option", { value: String(i), selected: i === Math.round(now), textContent: String(c) })));
        control.addEventListener("change", () => set(+control.value));
      } else if (p.type === "boolean") {
        control = make("input", { type: "checkbox", checked: now >= 0.5 });
        control.addEventListener("change", () => set(control.checked ? 1 : 0));
      } else {
        const step = p.type === "int" ? 1 : (p.maxValue - p.minValue) / 200 || 0.01;
        control = make("input", { type: "range", min: p.minValue, max: p.maxValue, step, value: now });
        control.addEventListener("change", () => set(+control.value));
      }
      box.append(field(p.label || id, control));
    }
    return [box];
  }

  // ---- start: wait for the track's saved choice, load, show the controls ---------------

  let gotState;
  const firstState = new Promise((resolve) => { gotState = resolve; });

  async function start() {
    const saved = await Promise.race([firstState, sleep(3000).then(() => null)]);
    if (saved) state = { bank: null, patch: 0, params: {}, ...saved };
    let banks = [];
    if (API === "wam1") {
      if (!LEGACY[ID]) throw new Error(`ForgeHorde has no adapter for ${ID}`);
      await loadScript("../assets/lib/wam-controller.js");
      for (const s of LEGACY[ID].scripts) await loadScript(s);
      banks = await LEGACY[ID].banks();
      if (!banks.includes(state.bank)) { state.bank = banks[0]; state.patch = 0; }
    }
    live = { ctx: new AudioContext({ sampleRate: RATE }) };   // starts on the first key press
    live.inst = await instance(live.ctx);
    live.inst.node.connect(live.ctx.destination);
    patchNames = live.inst.names || [];
    const controls = API === "wam1" ? presetControls(banks) : await settingControls();
    root.replaceChildren(...controls, ...keyboard());
    // the settings automation can move (WAM 2 only: its parameters take timed events)
    let params = [];
    if (API === "wam2") {
      const info = await live.inst.node.getParameterInfo();
      params = Object.entries(info).map(([pid, q]) => ({ id: pid, label: q.label || pid, min: q.minValue, max: q.maxValue,
        def: q.defaultValue, type: q.type, units: q.units || "" })).filter((q) => Number.isFinite(q.min) && Number.isFinite(q.max) && q.max > q.min);
    }
    post({ wam: "ready", id: ID, api: API, label: label(), params });
    new ResizeObserver(() => post({ wam: "size", height: Math.ceil(root.getBoundingClientRect().height) })).observe(root);
    if (!saved) announce();   // the editor learns the default preset
  }

  addEventListener("message", (e) => {
    if (e.source !== parent) return;
    const m = e.data || {};
    if (m.wam === "state") gotState(m.state && typeof m.state === "object" ? m.state : null);
    else if (m.wam === "render") {
      render(m.job, Array.isArray(m.events) ? m.events : [], +m.seconds)
        .catch((err) => post({ wam: "error", job: m.job, message: String(err?.message || err) }));
    }
  });

  start().catch((err) => {
    root.replaceChildren(make("p", { className: "note bad", textContent: `This instrument did not load: ${err?.message || err}` }));
    post({ wam: "error", message: String(err?.message || err) });
  });
  post({ wam: "hello" });
})();

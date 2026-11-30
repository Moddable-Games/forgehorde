// Comic pages in the Design editor: panel layouts for a page, the issue's redraw style and
// each panel's own, and redrawing a panel's picture with the Redraw tool (tools/anime-redraw). A panel is
// a layer of type "panel" (server/forge/designs.py): a framed picture with zoom and focus,
// plus "comic" data the renderers ignore (script reference, prompt, tags, style, versions).
import { send } from "../api.js";
import { newLayer } from "./doc.js";

export const DEFAULT_STYLE = { look: "colour", strength: 0.55, spot: "red", model: "animagine" };
export const LOOKS = [["colour", "Colour anime"], ["manga", "Black-and-white manga"]];
export const SPOTS = [["none", "None (pure black and white)"], ["red", "Red"], ["cyan", "Cyan"], ["magenta", "Magenta"],
  ["gold", "Gold"], ["blue", "Blue"], ["green", "Green"]];
export const MODELS = [["animagine", "Animagine XL 4.0"], ["illustrious", "Illustrious XL v2.0"], ["anima", "Anima (Turbo LoRA)"], ["anima-aesthetic", "Anima (aesthetic)"]];

// Layouts as rows from top to bottom: each row is [height share, [width shares of its panels]].
export const LAYOUTS = [
  { id: "five", name: "Five: two, one wide, two", rows: [[1, [1, 1]], [1.25, [1]], [1, [1, 1]]] },
  { id: "four", name: "Four: two by two", rows: [[1, [1, 1]], [1, [1, 1]]] },
  { id: "six", name: "Six: three rows of two", rows: [[1, [1, 1]], [1, [1, 1]], [1, [1, 1]]] },
  { id: "tiers", name: "Three wide tiers", rows: [[1, [1]], [1, [1]], [1, [1]]] },
  { id: "wide-tall", name: "Wide, then a big and a narrow", rows: [[0.8, [1]], [1.6, [1.6, 1]]] },
  { id: "splash", name: "Splash (one panel)", rows: [[1, [1]]] },
];

// The panels of a layout for a page: a margin round the page, a gutter between panels,
// border width in proportion to the page.
export function layoutPanels(page, layoutId) {
  const lay = LAYOUTS.find((l) => l.id === layoutId);
  if (!lay) return [];
  const W = page.width, H = page.height, side = Math.min(W, H);
  const margin = Math.round(side * 0.05), gutter = Math.round(side * 0.022), border = Math.max(2, Math.round(side / 160));
  const total = lay.rows.reduce((a, [h]) => a + h, 0);
  const usableH = H - 2 * margin - gutter * (lay.rows.length - 1);
  const out = [];
  let y = margin, n = 0;
  for (const [hShare, widths] of lay.rows) {
    const h = usableH * hShare / total;
    const sum = widths.reduce((a, b) => a + b, 0);
    const usableW = W - 2 * margin - gutter * (widths.length - 1);
    let x = margin;
    for (const wShare of widths) {
      const w = usableW * wShare / sum;
      n += 1;
      out.push(newLayer("panel", page, { name: `Panel ${n}`, x, y, w, h, border_width: border }));
      x += w + gutter;
    }
    y += h + gutter;
  }
  return out;
}

// The style a panel is redrawn in: its own, else the issue's, else the default.
export function styleOf(doc, panel) {
  return { ...DEFAULT_STYLE, ...(doc.comic?.style || {}), ...(panel.comic?.style || {}) };
}

// A new picture for a panel: the current one goes into its versions (newest last) first.
export function setPicture(panel, src) {
  const versions = panel.comic?.versions ? [...panel.comic.versions] : [];
  for (const v of [panel.src, src]) if (v && !versions.includes(v)) versions.push(v);
  panel.comic = { ...(panel.comic || {}), versions: versions.slice(-24) };
  panel.src = src;
}

// Redraw the panel's picture with tools/anime-redraw in its style; resolves with the new
// picture's src once the job is done (the job runs in the heavy queue, one at a time).
export async function redraw(doc, panel, onStatus) {
  const st = styleOf(doc, panel);
  const tags = (panel.comic?.tags || "").trim() || "solo, scene, night, city, rain";
  const job = await send("POST", "/api/tools/anime-redraw/run", {
    inputs: { image: panel.src, prompt: tags, avoid: panel.comic?.avoid || "", model: st.model, look: st.look,
      spot: st.spot, strength: st.strength, compare: "no", seed: panel.comic?.seed ?? -1 },
    collection: "Comic redraws", label: `${(doc.name || "Comic").slice(0, 40)} ${panel.comic?.ref || panel.name || "panel"}` });
  onStatus?.("queued");
  for (;;) {
    await new Promise((r) => setTimeout(r, 5000));
    const j = await send("GET", `/api/jobs/${job.id}`);
    if (j.status === "done") return `job:${job.id}/${j.result.files[0]}`;
    if (["failed", "error", "cancelled"].includes(j.status)) throw new Error(j.error || (j.log || []).slice(-1)[0] || j.status);
    onStatus?.(j.status);
  }
}

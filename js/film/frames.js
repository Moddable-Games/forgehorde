// Frames of a film as pictures: single grabs and a contact sheet (a grid of frames with their
// times), drawn exactly as the render draws them (export.js: media ready, videos seeked).
// The Video editor's "Contact sheet" and "Grab frame" buttons, and agents through
// POST /api/films/<id>/frames (made on the server's headless page, js/bake.js), use this.
import * as D from "./doc.js";
import { ready, seekAll } from "./export.js";

const SHEET_W = 480;      // each frame's width on the sheet
const LABEL_H = 26;       // the time under each frame
const GAP = 8;

// `count` seconds spread over the film: the middle of each equal part.
export const spread = (doc, count) => Array.from({ length: count }, (_, i) => +(((i + 0.5) * doc.length) / count).toFixed(3));

const png = (canvas) => new Promise((ok) => canvas.toBlob(ok, "image/png"));

// {frames: [{t, blob}], sheet: blob}
export async function grab(engine, doc, times) {
  await ready(engine, doc);
  const canvas = document.createElement("canvas");
  canvas.width = doc.width;
  canvas.height = doc.height;
  const g = canvas.getContext("2d");
  const cols = Math.min(4, times.length), rows = Math.ceil(times.length / cols);
  const cellH = Math.round((SHEET_W * doc.height) / doc.width);
  const sheet = document.createElement("canvas");
  sheet.width = cols * SHEET_W + (cols + 1) * GAP;
  sheet.height = rows * (cellH + LABEL_H) + (rows + 1) * GAP;
  const sg = sheet.getContext("2d");
  sg.fillStyle = "#16161a";
  sg.fillRect(0, 0, sheet.width, sheet.height);
  sg.font = "600 15px Inter, system-ui, sans-serif";
  sg.textBaseline = "middle";
  const frames = [];
  engine.hold = true;
  try {
    for (const [i, t] of times.entries()) {
      const at = Math.min(Math.max(0, t), Math.max(0, doc.length - 1 / doc.fps));
      await seekAll(engine, doc, at);
      engine.draw(g, doc, at);
      frames.push({ t: at, blob: await png(canvas) });
      const x = GAP + (i % cols) * (SHEET_W + GAP), y = GAP + Math.floor(i / cols) * (cellH + LABEL_H + GAP);
      sg.drawImage(canvas, x, y, SHEET_W, cellH);
      sg.fillStyle = "#e8e6ef";
      sg.fillText(`${i + 1}   ${D.clock(at)}`, x + 4, y + cellH + LABEL_H / 2);
    }
  } finally {
    engine.hold = false;
  }
  return { frames, sheet: await png(sheet) };
}

// The grab kept in the Gallery (collection Films): {job, files}.
export async function keep(fid, result) {
  const b64 = async (blob) => {
    const bytes = new Uint8Array(await blob.arrayBuffer());
    let bin = "";
    for (let i = 0; i < bytes.length; i += 8192) bin += String.fromCharCode(...bytes.subarray(i, i + 8192));
    return btoa(bin);
  };
  const body = { sheet: await b64(result.sheet), frames: await Promise.all(result.frames.map(async (f) => ({ t: f.t, png: await b64(f.blob) }))) };
  const r = await fetch(`/api/films/${fid}/frames`, { method: "POST", credentials: "same-origin",
    headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) throw new Error(`frames not kept: ${(await r.text()).slice(0, 300)}`);
  return r.json();
}

// The Audio editor's LMMS dialog: the song to and from LMMS (download or save a project,
// read it back after editing it in LMMS), LMMS's own render to compare, stems, samples the
// song is missing, and the folders samples are looked for in.
// ctx: { s, note(text, bad, ...actions), reopen(), saveFirst() }
import { el, get, send } from "../api.js";
import * as D from "./doc.js";

const PLACE_KEY = "forge-lmms-place";
let busy = null;   // the running LMMS task, so a closed and reopened dialog keeps showing it

export async function openLmms(ctx, focus = "") {
  const dlg = ctx.s.ui.picker;
  const body = el("div.audio-lmms");
  dlg.replaceChildren(el("form.audio-picker-head", { method: "dialog" },
    el("h3", {}, "LMMS"), el("button.small", { type: "submit" }, "Close")), body);
  if (!dlg.open) dlg.showModal();
  const [info, placeList] = await Promise.all([get("/api/lmms").catch(() => ({ folders: [] })), get("/api/places").catch(() => [])]);
  const pick = folderPicker(placeList);
  const doc = ctx.s.doc;
  const missing = D.missing(doc);
  const status = el("p.audio-hint", { role: "status" });
  const say = (text, bad = false, ...more) => { status.className = "audio-hint" + (bad ? " bad" : ""); status.replaceChildren(text, ...more); };
  const name = el("input", { value: doc.name, "aria-label": "Project name" });
  const replace = el("input", { type: "checkbox" });

  const sections = [
    el("section.audio-lmms-part", {},
      el("h4", {}, "This song as an LMMS project"),
      el("p.audio-hint", {}, doc.lmms?.project
        ? "Written over the project it came from: anything only LMMS has (its instruments, other automation, the mixer) stays as it was."
        : "A new project: samplers become LMMS's sample player, synths TripleOscillator."),
      el("div.audio-head-row", {},
        el("button.small", { type: "button", onclick: () => download(ctx, say) }, "Download .mmp"),
        el("button.small", { type: "button", onclick: () => run(ctx, say, "render") }, "Render with LMMS to the Gallery"),
        el("button.small", { type: "button", onclick: () => run(ctx, say, "stems"),
          title: "LMMS renders each track on its own; switch a track to its render in its panel" }, "Make stems")),
      doc.lmms?.file ? el("p.audio-hint", {}, `LMMS file: ${doc.lmms.file}`,
        el("button.small", { type: "button", onclick: () => reload(ctx, say) }, "Reload from it")) : null),
    el("section.audio-lmms-part", {},
      el("h4", {}, "Save the project into a folder"),
      pick.node,
      el("label.audio-field", {}, "Name", name),
      el("label.audio-check", {}, replace, "Replace a file of that name"),
      el("button.small.primary", { type: "button", onclick: () => saveTo(ctx, say, pick, name.value, replace.checked) }, "Save .mmp here")),
  ];
  if (missing.length) {
    sections.push(el("section.audio-lmms-part" + (focus === "missing" ? ".on" : ""), {},
      el("h4", {}, `Missing samples (${missing.length})`),
      el("p.audio-hint", {}, "They stay silent until found. The project names each file by where it was when the song was made "
        + "(shown below). If ForgeHorde cannot reach that folder (macOS keeps it out of the Desktop, for one), choose the folder "
        + "here: your browser reads the files, and every sample whose name matches is found at once."),
      el("div.audio-head-row", {},
        folderButton((files) => useFiles(ctx, say, missing, files)),
        el("button.small", { type: "button", onclick: () => relink(ctx, say, pick) }, "Look in the folder chosen above")),
      el("ul.audio-missing", {}, ...missing.map((m) => el("li", {},
        el("span", {}, el("strong", {}, m.orig.split("/").pop()), ` (${m.tracks.join(", ")})`,
          m.orig.includes("/") ? el("code.audio-path", {}, m.orig) : null),
        fileButton((file) => useFiles(ctx, say, [m], [file], true)))))));
  }
  sections.push(el("section.audio-lmms-part", {},
    el("h4", {}, "Where samples are looked for"),
    el("ul.audio-folders", {}, ...(info.folders || []).map((f) => el("li", {},
      el("span", {}, el("code", {}, f.path), ` ${f.from}`),
      f.removable ? el("button.small", { type: "button", onclick: () => folderChange(ctx, "DELETE", { path: f.path }, focus) }, "Remove") : null))),
    el("button.small", { type: "button", onclick: () => folderChange(ctx, "POST", { place: pick.place(), path: pick.path() }, focus) },
      "Add the folder chosen above"),
    info.binary ? null : el("p.audio-hint.bad", {}, "LMMS is not installed here: export works, its renders do not.")));
  body.replaceChildren(status, ...sections);
  if (busy) follow(ctx, say, busy);
}

// ---- a folder in one of the save places -----------------------------------------------------

function folderPicker(placeList) {
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem(PLACE_KEY) || "{}"); } catch { /* storage off */ }
  const state = { place: placeList.some((p) => p.name === saved.place) ? saved.place : placeList[0]?.name || "", path: saved.path || "" };
  const where = el("span.audio-kind");
  const subs = el("div.audio-subfolders");
  const placeSel = el("select", { "aria-label": "Place", onchange: (e) => { state.place = e.target.value; state.path = ""; show(); } },
    ...placeList.map((p) => el("option", { value: p.name, selected: p.name === state.place }, p.name)));
  async function show() {
    try { localStorage.setItem(PLACE_KEY, JSON.stringify(state)); } catch { /* storage off */ }
    where.textContent = "/" + state.path;
    subs.replaceChildren("...");
    const r = await get(`/api/places/${encodeURIComponent(state.place)}/folders?path=${encodeURIComponent(state.path)}`)
      .catch(() => { state.path = ""; return { folders: [] }; });
    subs.replaceChildren(...[
      state.path ? el("button.small", { type: "button", onclick: () => { state.path = state.path.split("/").slice(0, -1).join("/"); show(); } }, "Up") : null,
      ...r.folders.slice(0, 80).map((f) => el("button.small", { type: "button", onclick: () => { state.path = [state.path, f].filter(Boolean).join("/"); show(); } }, f))].filter(Boolean));
  }
  if (state.place) show();
  return {
    node: el("div.audio-picker-place", {}, el("label.audio-field", {}, "Folder", placeSel, where), subs),
    place: () => state.place, path: () => state.path,
  };
}

function fileButton(onFile) {
  const input = el("input", { type: "file", hidden: true, accept: ".wav,.ogg,.flac,.mp3", onchange: (e) => e.target.files[0] && onFile(e.target.files[0]) });
  return el("span", {}, input, el("button.small", { type: "button", onclick: () => input.click() }, "Choose file"));
}

// ---- actions ------------------------------------------------------------------------------------

async function ready(ctx, say) {
  if (ctx.s.dirty || !ctx.s.doc.id) {
    say("Saving the song first...");
    if (!(await ctx.saveFirst())) { say("Save the song first.", true); return false; }
  }
  return true;
}

async function download(ctx, say) {
  if (!(await ready(ctx, say))) return;
  const r = await fetch(`/api/songs/${ctx.s.doc.id}/lmms/export`, { credentials: "same-origin" });
  if (!r.ok) return say(`Export failed (${r.status}).`, true);
  const warnings = JSON.parse(r.headers.get("X-Warnings") || "[]");
  const a = el("a", { href: URL.createObjectURL(await r.blob()), download: `${ctx.s.doc.name}.mmp` });
  document.body.append(a);
  a.click();
  a.remove();
  say(`Downloaded. It names samples by their full paths on this computer.${warnings.length ? " " + warnings.join("; ") : ""}`, warnings.length > 0);
}

async function saveTo(ctx, say, pick, name, replace) {
  if (!(await ready(ctx, say))) return;
  try {
    const r = await send("POST", `/api/songs/${ctx.s.doc.id}/lmms/save`, { place: pick.place(), path: pick.path(), name, replace });
    await ctx.reopen();
    say(`Saved ${r.file}. Open it in LMMS; after changing it there, Reload from it here.${r.warnings.length ? " " + r.warnings.join("; ") : ""}`, r.warnings.length > 0);
  } catch (e) { say(e.message, true); }
}

async function reload(ctx, say) {
  if (ctx.s.dirty) { say("Unsaved changes here would be lost: save or undo them first.", true); return; }
  say("Reading the LMMS file (LMMS samples new instruments: a few seconds each)...");
  try {
    const r = await send("POST", `/api/songs/${ctx.s.doc.id}/lmms/reload`);
    await ctx.reopen();
    ctx.note(`Reloaded from LMMS: ${r.tracks.length} tracks.${r.missing.length ? ` ${r.missing.length} samples missing.` : ""}`, r.missing.length > 0);
    openLmms(ctx, r.missing.length ? "missing" : "");
  } catch (e) { say(e.message, true); }
}

async function relink(ctx, say, pick) {
  if (!(await ready(ctx, say))) return;
  say("Looking...");
  try {
    const r = await send("POST", `/api/songs/${ctx.s.doc.id}/lmms/relink`, { place: pick.place(), path: pick.path() });
    if (r.found) await ctx.reopen();
    say(`Found ${r.found}.${r.missing.length ? ` Still missing: ${r.missing.length}.` : ""}`, r.missing.length > 0);
    if (r.found) openLmms(ctx, "missing");
  } catch (e) { say(e.message, true); }
}

// A folder chosen in the browser (its sub-folders too): the browser can read folders the
// server is kept out of.
function folderButton(onFiles) {
  const input = el("input", { type: "file", hidden: true, multiple: true, webkitdirectory: true,
    onchange: (e) => e.target.files.length && onFiles([...e.target.files]) });
  return el("span", {}, input, el("button.small.primary", { type: "button", onclick: () => input.click() }, "Choose the folder they are in"));
}

// Files from this computer for missing samples: each missing sample takes the file of the
// same name (`any`: the one file given, whatever its name), uploaded, and every use of the
// sample pointed there, as one undo step.
async function useFiles(ctx, say, missing, files, any = false) {
  const base = (p) => p.split(/[\\/]/).pop().toLowerCase();
  const byName = new Map(files.map((f) => [base(f.name), f]));
  const pairs = missing.map((m) => [m.orig, any ? files[0] : byName.get(base(m.orig))]).filter(([, f]) => f);
  if (!pairs.length) return say(`None of the ${missing.length} missing samples is in that folder.`, true);
  const found = new Map();
  for (const [orig, file] of pairs) {
    say(`Uploading ${file.name} (${found.size + 1} of ${pairs.length})...`);
    const r = await fetch("/api/uploads", { method: "POST", credentials: "same-origin", body: file });
    if (!r.ok) return say(`${file.name}: ${(await r.json().catch(() => ({}))).detail || `upload failed (${r.status})`}`, true);
    found.set(orig, `upload:${(await r.json()).id}`);
  }
  ctx.change(() => {
    for (const t of ctx.s.doc.tracks) {
      for (const c of t.clips || []) if (!c.src && found.has(c.orig)) { c.src = found.get(c.orig); delete c.path; }
      if (t.sampler && !t.sampler.src && found.has(t.sampler.orig)) { t.sampler.src = found.get(t.sampler.orig); delete t.sampler.path; }
    }
  });
  ctx.s.engine.loadAll(ctx.s.doc, () => ctx.redraw());
  await openLmms(ctx, "missing");
  const left = D.missing(ctx.s.doc).length;
  ctx.note(`Found ${found.size} sample${found.size === 1 ? "" : "s"}.${left ? ` Still missing: ${left}.` : " Nothing is missing now: save the song to keep it."}`, left > 0);
}

async function folderChange(ctx, method, body, focus) {
  await send(method, "/api/lmms/folders", body).catch((e) => ctx.note(e.message, true));
  openLmms(ctx, focus);
}

async function run(ctx, say, what) {
  if (busy) return say("LMMS is still busy with the last one.", true);
  if (!(await ready(ctx, say))) return;
  try {
    busy = await send("POST", `/api/songs/${ctx.s.doc.id}/lmms/${what}`, {});
    follow(ctx, say, busy);
  } catch (e) { say(e.message, true); }
}

async function follow(ctx, say, task) {
  const show = (t) => say(`LMMS ${t.what}: ${t.message || t.status}`, t.status === "failed");
  show(task);
  while (busy && busy.id === task.id) {
    await new Promise((r) => setTimeout(r, 2000));
    const t = await get(`/api/lmms/tasks/${task.id}`).catch(() => null);
    if (!t) { busy = null; return say("Lost track of LMMS (was the server restarted?).", true); }
    if (t.status === "running") { show(t); continue; }
    busy = null;
    if (t.status === "failed") return show(t);
    if (t.what === "render") {
      const files = t.result.files;
      const msg = "LMMS's render is in the Gallery (collection Songs), beside the editor's.";
      say(msg, false, el("a", { href: `#gallery/Songs/${t.result.job}` }, "Open in Gallery"));
      ctx.note(msg, false, ...files.filter((f) => /\.(mp3|wav)$/.test(f)).map((f) => el("a", { href: `/api/outputs/${t.result.job}/${f}`, download: f }, f)));
    } else {
      await ctx.reopen();
      ctx.note(`Stems ready for ${t.result.tracks} tracks: each track's panel switches between its notes and LMMS's render.`);
      say("Stems ready.");
    }
  }
}

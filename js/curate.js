// Curate: the Gallery as an inbox. Every file arrives in the inbox and waits for the owner:
// a title, a description and tags, then keep it, file it with a person or place (Define),
// or archive it. Only archived files can be deleted, and deleting is for good.
// Used by gallery.js: the status tabs, the selection bar and the editor in a file's details.
import { el, get, send } from "./api.js";

export const STATUSES = [["inbox", "Inbox"], ["kept", "Kept"], ["archived", "Archived"], ["all", "All"]];
const MOVES = { inbox: "Back to inbox", kept: "Keep", archived: "Archive" };
const MEANS = { inbox: "Back to the inbox, waiting for you", kept: "Done with it: out of the inbox, into Kept",
  archived: "Out of the way but not gone: into Archived, where it can also be deleted" };

// Where files are in use, as readable lines ("<file>: design “Issue 1”, ...").
const useLines = (uses) => Object.entries(uses).map(([k, where]) => `${k.split("/").pop()}: ${where.join("; ")}`);

// Delete for good, archived files only: the first click asks, the second deletes. The
// server refuses (409) while a file, or a part that would go with it, is used anywhere.
async function deleteFiles(items) {
  const r = await fetch("/api/gallery/delete", { method: "POST", credentials: "same-origin",
    headers: { "content-type": "application/json" }, body: JSON.stringify({ items: items.map(ref) }) });
  const out = await r.json().catch(() => ({}));
  if (r.status === 409) throw Object.assign(new Error("Still in use, so nothing was deleted."), { uses: out.detail?.uses || {} });
  if (!r.ok) throw new Error(typeof out.detail === "string" ? out.detail : `Delete failed (${r.status})`);
  return out;
}
function deleteButton(items, done, fail, parts = 0) {
  let asking = false;
  const extra = parts ? ` and ${parts} part${parts > 1 ? "s" : ""}` : "";
  const b = el("button.small.danger", { type: "button", title: "Remove from this computer. This cannot be undone.", onclick: async () => {
    if (!asking) { asking = true; b.textContent = items.length > 1 ? `Delete ${items.length} files for good? Click again` : `Delete this${extra} for good? Click again`; return; }
    b.disabled = true;
    try { done((await deleteFiles(items)).deleted.length); }
    catch (e) { b.disabled = false; asking = false; b.textContent = "Delete for good"; fail(e.message, e.uses); }
  } }, items.length > 1 ? `Delete ${items.length} for good` : "Delete for good");
  return b;
}

// In an archived file's details: where it is used (then no Delete), else Delete with its parts.
function deleteArea(i, after, say) {
  const box = el("div.curate-delete", {}, el("span.small.muted", {}, "Checking where it is used..."));
  get(`/api/gallery/uses?job=${encodeURIComponent(i.job)}&file=${encodeURIComponent(i.file)}`).then(({ uses, parts }) => {
    const lines = useLines(uses);
    if (lines.length) return box.replaceChildren(el("p.small.curate-inuse", {}, "In use, so it cannot be deleted: ", lines.join(". "), ". Archived is safe to keep it in."));
    box.replaceChildren(deleteButton([i], () => { i.status = "deleted"; after(); }, say, parts.length),
      parts.length ? el("span.small.muted", {}, ` Its run's other files (${parts.map((p) => p.split("/").pop()).join(", ")}) go with it.`) : "");
  }).catch((e) => box.replaceChildren(el("span.small", {}, e.message)));
  return box;
}
export const ref = (i) => ({ job: i.job, file: i.file });

// Apply a change to files and copy the stored result back onto the items in memory.
export async function change(items, body) {
  const out = await send("PATCH", "/api/gallery/items", { items: items.map(ref), ...body });
  out.forEach((r) => {
    const i = items.find((x) => x.job === r.job && x.file === r.file);
    if (i) Object.assign(i, { title: r.title, description: r.description, tags: r.tags, status: r.status, placed: r.placed });
  });
  return out;
}

export function statusTabs(items, current, pick) {
  const count = (s) => items.filter((i) => (s === "all" ? i.status !== "deleted" : i.status === s)).length;
  return el("div.curate-tabs", { role: "group", "aria-label": "Show" },
    STATUSES.map(([s, label]) => el("button.small" + (s === current ? ".on" : ""), {
      type: "button", "aria-pressed": String(s === current), onclick: () => pick(s) }, `${label} (${count(s)})`)));
}

// The tags in use, for suggestions in every tag field (one datalist on the page).
export async function tagList() {
  const list = el("datalist", { id: "curate-tags" });
  try { list.append(...(await get("/api/gallery/tags")).map((t) => el("option", { value: t.tag }))); } catch { /* none yet */ }
  return list;
}
const splitTags = (v) => v.split(",").map((t) => t.trim()).filter(Boolean);

// Pick a person or place and the kind of media, then file the chosen files there.
function fileWith(items, done) {
  const status = el("p.small.curate-status", { role: "status" });
  const book = el("select", { "aria-label": "File with" },
    el("option", { value: "cast" }, "a person (People)"), el("option", { value: "locations" }, "a place (Places)"));
  const NEW = "__new__";
  const fresh = el("input", { placeholder: "Name", "aria-label": "Name of the new one", maxlength: 80, hidden: true });
  const who = el("select", { "aria-label": "Which one", onchange: () => { fresh.hidden = who.value !== NEW; if (!fresh.hidden) fresh.focus(); } });
  const kind = el("select", { "aria-label": "As" });
  const load = async () => {
    const [list, meta] = await Promise.all([get(`/api/${book.value}`), get(`/api/${book.value}-meta`)]);
    who.replaceChildren(el("option", { value: NEW }, book.value === "cast" ? "New person..." : "New place..."),
      ...list.map((e) => el("option", { value: e.id }, e.name)));
    who.value = list[0]?.id || NEW;
    fresh.hidden = who.value !== NEW;
    const type = items[0]?.kind === "audio" ? "audio" : items[0]?.kind === "video" ? "video" : "image";
    kind.replaceChildren(...(meta.kinds[type] || []).map((k) => el("option", { value: k }, k)));
  };
  book.addEventListener("change", load);
  load().catch((e) => { status.textContent = e.message; });
  const go = el("button.primary.small", { type: "button", onclick: async () => {
    go.disabled = true;
    try {
      const isNew = who.value === NEW;
      if (isNew && !fresh.value.trim()) throw new Error("Give the new one a name.");
      const out = await send("POST", "/api/gallery/file", { items: items.map(ref), book: book.value, kind: kind.value,
        ...(isNew ? { new_name: fresh.value.trim() } : { id: who.value }) });
      out.forEach((r) => Object.assign(items.find((x) => x.job === r.job && x.file === r.file) || {}, r));
      status.textContent = `Filed with ${isNew ? fresh.value.trim() : who.selectedOptions[0]?.textContent}.`;
      done();
    } catch (e) { status.textContent = e.message; go.disabled = false; }
  } }, "File it");
  return el("div.curate-file", {}, el("span.label", {}, "File with"), book, who, fresh, el("span.label", {}, "as"), kind, go, status);
}

// The bar over the grid while choosing files: what to do with all of them at once.
export function selectionBar(chosen, shown, view, redraw) {
  const n = chosen.size;
  const picked = () => shown.filter((i) => chosen.has(`${i.job}/${i.file}`));
  const status = el("p.small.curate-status", { role: "status" });
  const act = (body, what) => async () => {
    try {
      await change(picked(), body);
      chosen.clear();
      redraw(`${what}.`);
    } catch (e) { status.textContent = e.message; }
  };
  const tag = el("input", { placeholder: "Tags, comma between", list: "curate-tags", "aria-label": "Tags to add" });
  const filing = el("div", { hidden: true });
  return el("div.curate-bar.panel", {},
    el("div.row", {},
      el("strong", {}, n ? `${n} chosen` : "Choose files"),
      el("button.small.ghost", { type: "button", onclick: () => { shown.forEach((i) => chosen.add(`${i.job}/${i.file}`)); redraw(); } }, `Choose all ${shown.length}`),
      n ? el("button.small.ghost", { type: "button", onclick: () => { chosen.clear(); redraw(); } }, "Choose none") : null,
      ),
    n ? el("div.row", {},
      Object.entries(MOVES).filter(([s]) => s !== view).map(([s, label]) =>
        el("button.small" + (s === "kept" ? ".primary" : ""), { type: "button", title: MEANS[s], onclick: act({ status: s }, label === "Keep" ? "Kept" : label === "Archive" ? "Archived" : "Back in the inbox") }, label)),
      view === "archived" ? deleteButton(picked(), (k) => { picked().forEach((x) => { x.status = "deleted"; }); chosen.clear(); redraw(`Deleted ${k} files for good.`); },
        (m, uses) => { status.replaceChildren(m, uses ? el("ul.small", {}, useLines(uses).map((l) => el("li", {}, l))) : "", uses ? "Unchoose those files, or remove them from where they are used, then try again." : ""); }) : null,
      el("span.curate-tagger", {}, tag, el("button.small", { type: "button", onclick: () => {
        const t = splitTags(tag.value);
        if (t.length) act({ add_tags: t }, `Tagged ${t.join(", ")}`)();
      } }, "Add tags")),
      el("button.small", { type: "button", "aria-expanded": "false", onclick: (e) => {
        filing.hidden = !filing.hidden;
        e.currentTarget.setAttribute("aria-expanded", String(!filing.hidden));
        if (!filing.hidden) filing.replaceChildren(fileWith(picked(), () => { chosen.clear(); redraw("Filed."); }));
      } }, "File with a person or place")) : null,
    filing, status);
}

// In a file's details: its title, description and tags, where it is, and what to do with it.
export function editor(i, after) {
  const title = el("input", { value: i.title || "", placeholder: i.label || i.file.split("/").pop(), "aria-label": "Title", maxlength: 200 });
  const description = el("textarea", { rows: 3, "aria-label": "Description", maxlength: 4000 }, i.description || "");
  const tags = el("input", { value: (i.tags || []).join(", "), placeholder: "Comma between tags", list: "curate-tags", "aria-label": "Tags" });
  const status = el("p.small.curate-status", { role: "status" });
  const save = async (extra = {}) => {
    try {
      await change([i], { title: title.value, description: description.value, tags: splitTags(tags.value), ...extra });
      status.textContent = extra.status ? `Details saved, moved to ${STATUSES.find(([s]) => s === i.status)[1]}.` : "Details saved.";
      after();
    } catch (e) { status.textContent = e.message; }
  };
  const filing = el("div", { hidden: true });
  return el("section.curate-edit.stack", {},
    el("p.small.muted", {}, "Now in: ", el("strong.curate-state", {}, STATUSES.find(([s]) => s === i.status)?.[1] || i.status)),
    el("label.field", {}, el("span.label", {}, "Title"), title),
    el("label.field", {}, el("span.label", {}, "Description"), description),
    el("label.field", {}, el("span.label", {}, "Tags"), tags),
    i.placed?.length ? el("p.small.muted", {}, "Filed with: ", i.placed.flatMap((p, k) => [k ? ", " : "",
      el("a", { href: `#${p.book === "cast" ? "cast" : "places"}/${p.id}` }, p.id),
      ` (${[p.kind, p.status === "kept" ? "approved" : "waiting for review"].filter(Boolean).join(", ")})`])) : null,
    el("div.row", {},
      el("button.primary.small", { type: "button", title: "Store the title, description and tags", onclick: () => save() }, "Save details"),
      Object.entries(MOVES).filter(([s]) => s !== i.status).map(([s, label]) =>
        el("button.small", { type: "button", title: `${MEANS[s]} (saves the details too)`, onclick: () => save({ status: s }) }, label)),
      i.status === "archived" ? deleteArea(i, after, (m, uses) => { status.textContent = uses ? `${m} ${useLines(uses).join(". ")}` : m; }) : null,
      el("button.small", { type: "button", onclick: () => {
        filing.hidden = !filing.hidden;
        if (!filing.hidden) filing.replaceChildren(fileWith([i], after));
      } }, "File with a person or place")),
    filing, status);
}

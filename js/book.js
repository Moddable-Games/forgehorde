// A book page (Define section): things the stories use, as their own objects (server/forge/book.py).
// People (cast.js, #cast) and Places (places.js, #places) are both books: #<page> lists the
// entries; #<page>/<id> opens one: how it looks in words, its characteristics, tags and Avoid
// list for the Redraw tool, and its media (pictures, sounds, videos, made anywhere), each kept
// or rejected here. Tools and agents use only kept items (GET /api/<book>/<id>/reference).
import { el, get, pageHead, send } from "./api.js";

const STATUS_TABS = [["waiting", "To review"], ["kept", "Kept"], ["rejected", "Rejected"], ["all", "All"]];

export const urlOf = (src) => (src.startsWith("job:")
  ? "/api/outputs/" + src.slice(4).split("/").map(encodeURIComponent).join("/")
  : "/api/uploads/" + encodeURIComponent(src));

// cfg: {api, hash, title, lede, noun, field ("character"/"place"), kinds: [[kind, label, type]],
//   faceKinds, groupBy (a kind grouped by its label, e.g. pose), addAs (default kind),
//   rolePlaceholder, describe (description hint), rules, voice (profile parts this book has),
//   empty, use (Generate's reference kind order)}
export function book(cfg) {
  const typeOf = Object.fromEntries(cfg.kinds.map(([k, , t]) => [k, t]));
  const kindLabel = Object.fromEntries(cfg.kinds);
  const kindOrder = (p) => cfg.kinds.findIndex(([k]) => k === p.kind);
  const Noun = cfg.noun[0].toUpperCase() + cfg.noun.slice(1);

  const face = (d) => {   // the picture that stands for the entry (as Book.face on the server)
    if (d.portrait) return d.portrait;
    const kept = d.media.filter((p) => p.status === "kept" && (p.type || "image") === "image");
    for (const k of cfg.faceKinds) {
      const hit = kept.find((p) => p.kind === k);
      if (hit) return hit.src;
    }
    return "";
  };

  async function list(view) {
    const add = el("button.primary", { onclick: () => newEntry(view) }, `New ${cfg.noun}`);
    view.append(pageHead(cfg.title, cfg.lede, add));
    const all = await get(cfg.api);
    if (!all.length) {
      view.append(el("p.empty", {}, cfg.empty));
      return;
    }
    view.append(el("div.cast-grid", {}, all.map(card)));
  }

  function card(c) {
    const n = c.media || c.pictures || { waiting: 0, kept: 0, rejected: 0 };
    return el("a.cast-card", { href: `${cfg.hash}/${c.id}` },
      portrait(c.portrait, c.name, "cast-card-portrait"),
      el("div.cast-card-text", {},
        el("h3", {}, c.name),
        c.role ? el("p", {}, c.role) : null,
        el("div.cast-counts", {},
          el("span", {}, `${n.kept} kept`),
          n.waiting ? el("span.pill.warn", {}, `${n.waiting} to review`) : null,
          c.rules?.hide_face ? el("span.pill", {}, "Face hidden") : null)));
  }

  function newEntry(view) {
    const name = el("input", { placeholder: "Name", "aria-label": "Name", maxlength: 80 });
    const role = el("input", { placeholder: cfg.rolePlaceholder, "aria-label": "Role", maxlength: 120 });
    const msg = el("p.error", { hidden: true });
    const make = el("button.primary", { onclick: async () => {
      if (!name.value.trim()) { msg.hidden = false; msg.textContent = `Give the ${cfg.noun} a name.`; return; }
      try {
        const d = await send("PUT", cfg.api, { [cfg.field]: { name: name.value, role: role.value, media: [] } });
        location.hash = `${cfg.hash}/${d.id}`;
      } catch (e) { msg.hidden = false; msg.textContent = e.message; }
    } }, `Add ${cfg.noun}`);
    const form = el("section.panel.cast-new", {}, el("h3", {}, `New ${cfg.noun}`), name, role, el("div.row", {}, make), msg);
    view.querySelector(".cast-new")?.remove();
    view.querySelector(".page-head").after(form);
    name.focus();
  }

  async function entry(view, id) {
    let [d, meta] = await Promise.all([get(`${cfg.api}/${encodeURIComponent(id)}`), get(`${cfg.api}-meta`)]);
    if (!d.media) d.media = d.pictures || [];
    let tab = d.media.some((p) => p.status === "waiting") ? "waiting" : "kept", kind = "";
    const head = el("div");
    const pictures = el("div.cast-pictures");
    const tabRow = el("nav.tabs");

    const drawHead = () => {
      const use = el("button", { onclick: () => useIn(d), title: `Open Generate with this ${cfg.noun}'s main kept picture as the reference, and the ${cfg.noun} in words in the prompt` }, "Use in Generate");
      head.replaceChildren(el("header.cast-head", {},
        portrait(face(d), d.name, "cast-head-portrait"),
        el("div", {}, el("p.cast-back", {}, el("a", { href: cfg.hash }, cfg.title)), el("h1", {}, d.name), d.role ? el("p.lede", {}, d.role) : null),
        el("div.page-actions", {}, use)));
    };

    const drawPictures = () => {
      const count = (s) => (s === "all" ? d.media : d.media.filter((p) => p.status === s)).length;
      tabRow.replaceChildren(...STATUS_TABS.map(([s, label]) =>
        el("a" + (s === tab ? ".on" : ""), { href: "#", onclick: (e) => { e.preventDefault(); tab = s; drawPictures(); } }, `${label} (${count(s)})`)));
      const shown = d.media.filter((p) => (tab === "all" || p.status === tab) && (!kind || p.kind === kind));
      if (!shown.length) {
        pictures.replaceChildren(el("p.empty", {}, tab === "waiting" ? "Nothing to review." : "Nothing here yet."));
        return;
      }
      // Grouped by kind (a pose by its label, so two tries of one pose sit side by side).
      const groups = new Map();
      for (const p of [...shown].sort((a, b) => kindOrder(a) - kindOrder(b) || a.label.localeCompare(b.label))) {
        const key = p.kind === cfg.groupBy ? `${kindLabel[p.kind]}: ${p.label || "unnamed"}` : kindLabel[p.kind];
        if (!groups.has(key)) groups.set(key, []);
        groups.get(key).push(p);
      }
      pictures.replaceChildren(...[...groups].map(([title, items]) =>
        el("section.cast-group", {}, el("h4", {}, title), el("div.cast-tiles", {}, items.map(tile)))));
    };

    const mark = async (p, change) => {
      d = await send("POST", `${cfg.api}/${d.id}/media/${p.id}`, change);
      drawPictures();
    };

    const tile = (p) => {
      const keep = el("button.small" + (p.status === "kept" ? ".on-ok" : ""), { onclick: () => mark(p, { status: p.status === "kept" ? "waiting" : "kept" }) }, "Keep");
      const reject = el("button.small" + (p.status === "rejected" ? ".on-bad" : ""), { onclick: () => mark(p, { status: p.status === "rejected" ? "waiting" : "rejected" }) }, "Reject");
      const cover = (p.type || "image") === "image" ? el("button.small", { onclick: async () => { d = await save({ ...d, portrait: p.src }); drawHead(); }, title: `Use as this ${cfg.noun}'s main picture` }, "Portrait") : null;
      const name = `${d.name}, ${p.label || kindLabel[p.kind]}`;
      const type = p.type || "image";
      const details = () => openDetails(p, name);
      const shown = type === "audio" ? el("div.cast-sound", {}, el("audio", { src: urlOf(p.src), controls: true, preload: "none", "aria-label": name }))
        : type === "video" ? el("video", { src: urlOf(p.src), controls: true, muted: true, loop: true, preload: "metadata", "aria-label": name })
        : el("button.cast-thumb", { type: "button", onclick: details, "aria-label": `Details of ${name}` }, el("img", { src: urlOf(p.src), alt: name, loading: "lazy" }));
      return el(`figure.cast-tile.${p.status}`, {}, shown,
        el("figcaption", {}, el("span.cast-tile-label", {}, p.label || kindLabel[p.kind]),
          el("div.cast-tile-actions", {}, keep, reject, cover,
            type === "image" ? null : el("button.small", { type: "button", onclick: details }, "Details")),
          p.note ? el("span.small.muted.cast-tile-note", { title: "Note (edit it in Details)" }, p.note) : null));
    };

    // The Gallery's details panel for one of this page's files: what to make from it, and for a
    // run's output how it was made and its curation. On top, this page's own part: its note here.
    const openDetails = async (p, name) => {
      const { openDetails: open } = await import("./gallery.js");
      const note = el("textarea", { rows: 2, maxlength: 400, "aria-label": "Note" }, p.note || "");
      const said = el("span.small.muted", { role: "status" });
      note.addEventListener("change", async () => {
        try { await mark(p, { note: note.value }); said.textContent = "Note saved."; }
        catch (e) { said.textContent = e.message; }
      });
      const here = el("section.cast-here.stack", {},
        el("p.small.muted", {}, `On ${d.name} as ${kindLabel[p.kind] || p.kind}, `, p.status === "kept" ? "kept" : p.status === "rejected" ? "rejected" : "waiting for review"),
        el("label.field", {}, el("span.label", {}, `Note on ${d.name}`), note), said);
      open(p.src, { kind: p.type || "image", name, extra: here });
    };

    const save = async (doc) => {
      try {
        return await send("PUT", cfg.api, { [cfg.field]: doc, base_rev: d.rev });
      } catch (e) {
        status.textContent = /changed/.test(e.message) ? "Changed elsewhere since this page opened: reload to see it." : e.message;
        throw e;
      }
    };

    const status = el("p.cast-status", { "aria-live": "polite" });
    const kindPick = el("select", { "aria-label": "Kind", onchange: (e) => { kind = e.target.value; drawPictures(); } },
      el("option", { value: "" }, "Everything"), ...cfg.kinds.map(([v, label]) => el("option", { value: v }, label)));

    drawHead();
    view.append(head, el("div.cast-layout", {},
      profile(d, meta, async (fields) => {
        d = await save({ ...d, ...fields });
        status.textContent = "Saved.";
        drawHead();
      }, status),
      el("section.cast-pics", {},
        el("div.cast-pics-head", {}, el("h2", {}, "Media"), kindPick, adder(async (added) => {
          d = await send("POST", `${cfg.api}/${d.id}/media`, { media: added });
          tab = "waiting";
          drawPictures();
        })),
        tabRow, pictures)));
    drawPictures();
  }

  // The words, characteristics, rules and voice: everything a tool needs besides the media.
  function profile(d, meta, onSave, status) {
    const field = (label, input, hint) => el("label.cast-field", {}, el("span", {}, label), input, hint ? el("small", {}, hint) : null);
    const f = {
      name: el("input", { value: d.name, maxlength: 80 }),
      role: el("input", { value: d.role, maxlength: 120 }),
      description: el("textarea", { rows: 4, maxlength: 2000 }, d.description),
      notes: el("textarea", { rows: 5, maxlength: 4000 }, d.notes),
      tags: el("input", { value: d.tags, maxlength: 600 }),
      avoid: el("input", { value: d.avoid, maxlength: 600 }),
      match: el("input", { value: d.match.join(", "), maxlength: 600 }),
    };
    if (cfg.rules) Object.assign(f, { hide_face: el("input", { type: "checkbox", checked: d.rules.hide_face }),
      neutral: el("input", { type: "checkbox", checked: d.rules.neutral }) });
    if (cfg.voice) Object.assign(f, { voice: el("input", { value: d.voice.voice, maxlength: 60 }),
      treatment: el("input", { value: d.voice.treatment, maxlength: 60 }), language: el("input", { value: d.voice.language, maxlength: 20 }) });
    // Characteristics: plain words; "not decided" or "never shown" keeps one out of prompts and captions.
    const traits = Object.fromEntries(meta.traits.map((t) => [t.key, el("input", { value: (d.traits || {})[t.key] || "", maxlength: 200,
      placeholder: t.hint || "", "aria-label": t.label })]));
    const go = el("button.primary", { onclick: () => onSave({
      name: f.name.value, role: f.role.value, description: f.description.value, notes: f.notes.value,
      ...(cfg.rules ? { rules: { hide_face: f.hide_face.checked, neutral: f.neutral.checked } } : {}),
      tags: f.tags.value, avoid: f.avoid.value, match: f.match.value.split(",").map((m) => m.trim()).filter(Boolean),
      ...(cfg.voice ? { voice: { ...d.voice, voice: f.voice.value, treatment: f.treatment.value, language: f.language.value } } : {}),
      traits: Object.fromEntries(Object.entries(traits).map(([k, i]) => [k, i.value.trim()]).filter(([, v]) => v)),
    }).catch(() => {}) }, "Save");
    return el("section.panel.cast-profile", {},
      el("h2", {}, "Profile"),
      field("Name", f.name), field("Role", f.role),
      field("Description", f.description, cfg.describe),
      cfg.rules ? el("fieldset.cast-rules", {}, el("legend", {}, "Rules"),
        el("label", {}, f.hide_face, " Face never shown"),
        el("label", {}, f.neutral, " No gendered words or tags")) : null,
      field("Notes", f.notes, "Anything else every picture must respect."),
      el("fieldset.cast-traits", {}, el("legend", {}, "Characteristics"),
        el("small", {}, "Plain words. Write “not decided” or “never shown” to keep one out of every prompt and caption."),
        el("div.cast-trait-grid", {}, meta.traits.map((t) => el("label.cast-field", {}, el("span", {}, t.label), traits[t.key])))),
      field("Redraw tags", f.tags, `Comma-separated tags added when the Redraw tool draws this ${cfg.noun}.`),
      field("Avoid", f.avoid, "What its pictures must never show."),
      field("Script words", f.match, `Words that name this ${cfg.noun} in a script, comma-separated.`),
      cfg.voice ? el("div.cast-voice", {}, field("Voice", f.voice), field("Treatment", f.treatment), field("Language", f.language)) : null,
      el("div.row", {}, go, status));
  }

  // Add media from this computer (pictures, sounds, videos made anywhere): uploaded, then
  // waiting for review. The kind picked says what the files are; its type sets which files fit.
  function adder(onAdd) {
    const msg = el("span.cast-status", { "aria-live": "polite" });
    const kind = el("select", { "aria-label": "Add as", onchange: () => { files.accept = ACCEPT[typeOf[kind.value]]; } },
      ...cfg.kinds.map(([v, label]) => el("option", { value: v, selected: v === cfg.addAs }, `As ${label.toLowerCase()}`)));
    const files = el("input", { type: "file", accept: ACCEPT.image, multiple: true, hidden: true,
      onchange: async (e) => {
        const added = [], refused = [];
        for (const file of e.target.files) {
          const r = await fetch("/api/uploads", { method: "POST", credentials: "same-origin", body: file });
          if (r.ok) added.push({ src: (await r.json()).id, type: typeOf[kind.value], kind: kind.value, label: file.name.replace(/\.[^.]+$/, "").slice(0, 60) });
          else refused.push(file.name);
        }
        e.target.value = "";
        msg.textContent = refused.length ? `Not added (not a picture, sound or video ForgeHorde reads): ${refused.join(", ")}` : "";
        if (added.length) await onAdd(added).catch((err) => { msg.textContent = err.message; });
      } });
    return el("div.cast-add", {}, kind, files, el("button", { onclick: () => files.click() }, "Add files"), msg);
  }

  // Generate, opened with the entry's main kept picture as the reference and the entry in words.
  // A person goes through Generate's Person box (js/person-pick.js), which fills the form and keeps their rules.
  async function useIn(d) {
    if (cfg.api === "/api/cast") {
      try { sessionStorage.setItem("forge-rerun", JSON.stringify({ tool: "image-models", inputs: { model: "flux2-klein-4b" }, person: d.id })); } catch { /* storage off */ }
      location.hash = "#tools/image-models";
      return;
    }
    const [{ picture }, { prompt }] = await Promise.all([get(`${cfg.api}/${d.id}/reference`), get(`${cfg.api}/${d.id}/prompt`)]);
    const inputs = { model: "flux2-klein-4b", prompt };
    if (picture) inputs.reference = picture.src;
    try { sessionStorage.setItem("forge-rerun", JSON.stringify({ tool: "image-models", inputs, collection: d.name })); } catch { /* storage off */ }
    location.hash = "#tools/image-models";
  }

  return { render: (view, [id] = []) => (id ? entry(view, id) : list(view)), Noun };
}

const ACCEPT = { image: "image/png,image/jpeg,image/webp,image/gif", audio: "audio/mpeg,audio/wav,audio/x-wav,audio/flac,audio/ogg,.mp3,.wav,.flac,.ogg",
  video: "video/mp4,video/webm" };

function portrait(src, name, cls) {
  return src
    ? el(`img.${cls}`, { src: urlOf(src), alt: name, loading: "lazy" })
    : el(`div.${cls}.blank`, { "aria-hidden": "true" }, (name || "?")[0].toUpperCase());
}

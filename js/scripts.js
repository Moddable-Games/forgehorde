// Scripts (Define section, #scripts): the stories in words, as Markdown (server/forge/scripts.py).
// A list of scripts beside one editor panel: the formatted text with a toolbar, or the raw
// Markdown (our Formatted | Markdown switch in the bar; the editor's own tabs are hidden). Stored as Markdown either way (vendored Toast UI Editor,
// js/vendor/toastui). Saves carry the rev they started from, so an agent's change in
// between is never lost.
import { el, get, send, pageHead } from "./api.js";
import { Editor } from "./vendor/toastui/editor.js";

const KINDS = ["comic issue", "scene", "episode", "lore", "notes"];
// The editor writes Markdown in its own house style; scripts keep ours, so a file opened
// and saved unchanged stays the same text (tools such as the comic planner read it):
// "-" bullets, "---" rules, at most one blank line in a row.
export function tidy(markdown) {
  return markdown
    .replace(/^(\s*)\* /gm, "$1- ")
    .replace(/^\*\*\*$/gm, "---")
    .replace(/\n{3,}/g, "\n\n")
    .replace(/\s+$/, "") + "\n";
}

// The editor's own stylesheets, added once.
function styles() {
  if (document.getElementById("toastui-css")) return;
  for (const [id, href] of [["toastui-css", "js/vendor/toastui/editor.css"], ["toastui-dark-css", "js/vendor/toastui/editor-dark.css"]])
    document.head.append(el("link", { id, rel: "stylesheet", href }));
}

export async function render(view, [id]) {
  const list = await get("/api/scripts");
  if (!id && list.length) { location.replace(`#scripts/${list[0].id}`); return; }
  const doc = id ? await get(`/api/scripts/${encodeURIComponent(id)}`).catch(() => null) : null;

  const side = el("nav.script-list", { "aria-label": "Scripts" },
    el("button.small", { type: "button", onclick: () => newScript() }, "New script"),
    list.length ? list.map((s) => el("a" + (s.id === id ? ".on" : ""), { href: `#scripts/${s.id}`, "aria-current": s.id === id ? "page" : null },
      el("strong", {}, s.name), el("span.small.muted", {}, `${s.kind}, ${s.words.toLocaleString()} words`)))
      : el("p.small.muted", {}, "No scripts yet."));

  view.append(pageHead("Scripts", "The stories in words: comic issues, scenes, the world's history. Write as formatted text with the toolbar, or switch to Markdown. The People and Places pages hold who and where; this is what happens."),
    el("div.script-layout", {}, side, doc ? el("div.script-main", {}, editor(doc), pagesBox(doc)) : el("p.empty", {}, id ? "No such script." : "Start a script with New script.")));
  return () => { window.removeEventListener("beforeunload", guard); if (dirty && flush) flush(); };
}

let dirty = false;
let flush = null;   // saves the open script; run when leaving the page with changes
const guard = (e) => { if (dirty) { e.preventDefault(); e.returnValue = ""; } };

let saveOpen = async () => true;   // saves the open script if it has changes; false when that failed

// A comic issue's pages (server/forge/comic_script.py): the script read as panels and lines,
// the designs built from it with their pictures, and every spoken line a click from a voice.
function pagesBox(doc) {
  if (doc.kind !== "comic issue") return "";
  const box = el("section.panel.panel-pad.stack.script-pages", {});
  const status = el("div.small", { role: "status" });
  const said = (notes, first) => status.replaceChildren(first, notes.length ? el("ul", {}, notes.map((n) => el("li", {}, n))) : "");
  const run = (words, fn) => async (e) => {
    e.target.disabled = true;
    try {
      if (!(await saveOpen())) throw new Error("Save the script first.");
      status.textContent = words;
      await fn();
    } catch (err) { status.replaceChildren(el("span.error", {}, err.message)); }
    e.target.disabled = false;
  };
  const voice = async (line) => {   // the line, in its speaker's own voice when People has one
    const people = await get("/api/cast").catch(() => []);
    const plain = (t) => t.toLowerCase().replace(/^the /, "");
    const found = people.find((p) => plain(p.name) === plain(line.who));
    const person = found && await get(`/api/cast/${found.id}`);
    const sample = person?.voice?.sample || person?.media.find((m) => m.kind === "voice" && m.status === "kept")?.src;
    sessionStorage.setItem("forge-rerun", JSON.stringify({ tool: "expressive-speech", collection: doc.name.slice(0, 80), label: line.text.slice(0, 80),
      inputs: { text: line.text, ...(sample ? { voice: sample } : {}) } }));
    location.hash = "#tools/expressive-speech";
  };
  const draw = async () => {
    let plan;
    try { plan = await get(`/api/scripts/${doc.id}/plan`); } catch (e) { box.replaceChildren(el("h2", {}, "Pages"), el("p.error", {}, e.message)); return; }
    const { issue, designs } = plan;
    const pictures = designs[0]?.panels || {};
    const src = (s) => (s.startsWith("job:") ? `/api/thumbs/${s.slice(4)}` : `/api/uploads/${s.replace(/^upload:/, "")}`);
    box.replaceChildren(el("div.row", {}, el("h2", {}, "Pages"),
      el("button.small" + (designs.length ? "" : ".primary"), { type: "button", title: "Lay the pages out as a new design: a panel for each panel, every line lettered", onclick: run("Laying out the pages...", async () => {
        const made = await send("POST", `/api/scripts/${doc.id}/pages`, {});
        said(made.notes, el("span", {}, "Made: ", el("a", { href: `#design/${made.id}` }, "open the pages"), "."));
        await draw();
      }) }, designs.length ? "Build again as a new design" : "Build the pages")), status,
    ...designs.map((d) => el("div.row", {}, el("a", { href: `#design/${d.id}` }, d.name),
      el("button.small", { type: "button", title: "Changed lines go both ways: script to page and page to script", onclick: run("Comparing lines...", async () => {
        const out = await send("POST", `/api/designs/${d.id}/script`, {});
        if (out.script_rev !== doc.rev && out.notes.some((n) => n.includes("script now says"))) {   // the text beside us is now the old one
          said(out.notes, el("span", {}, "The script has changed too: ", el("button.small", { type: "button", onclick: () => location.reload() }, "Show it")));
          return;
        }
        said(out.notes, out.notes.length ? "Brought together:" : "Script and page already say the same.");
        await draw();
      }) }, "Bring lines together"))),
    ...(issue.pages.length ? issue.pages.map((pg) => el("details", {}, el("summary", {}, `Page ${pg.number}${pg.title ? `: ${pg.title}` : ""}`, el("span.small.muted", {}, `  ${pg.panels.length} panels`)),
      el("ol.plain.script-panels", {}, pg.panels.map((p) => el("li", {},
        pictures[p.id] ? el("img", { src: src(pictures[p.id]), alt: "", loading: "lazy" }) : el("span.script-nopic", {}, p.id),
        el("div", {}, el("p", {}, el("strong", {}, p.id), p.notes ? ` (${p.notes}). ` : ". ", p.description),
          p.lines.map((l) => el("p.small.script-line", {}, el("span.muted", {}, `${l.who}: `), l.text,
            l.kind === "sfx" ? null : el("button.small.ghost", { type: "button", onclick: () => voice(l) }, "Voice it")))))))))
      : [el("p.small.muted", {}, "No pages found yet. A page starts with \"## Page 1: its title\", a panel with \"**Panel 1** (wide). What it shows.\", and its lines are \"- CAPTION: ...\" or \"- NAME: ...\".")]));
  };
  draw();
  return box;
}

async function newScript() {
  const made = await send("PUT", "/api/scripts", { script: { name: "Untitled script", kind: "notes", text: "# Untitled script\n" } });
  location.hash = `#scripts/${made.id}`;
}

function editor(doc) {
  styles();
  dirty = false;
  window.addEventListener("beforeunload", guard);
  let rev = doc.rev;
  const name = el("input.script-name", { value: doc.name, "aria-label": "Name", maxlength: 120 });
  const kind = el("select", { "aria-label": "Kind" }, KINDS.map((k) => el("option", { value: k, selected: k === doc.kind }, k)));
  const status = el("span.small.script-status", { role: "status" });
  const saveBtn = el("button.primary.small", { type: "button", onclick: () => save() }, "Save");
  const host = el("div.script-host");
  // Formatted (what it looks like) or Markdown (the text itself): one switch, in the bar.
  const MODES = [["wysiwyg", "Formatted"], ["markdown", "Markdown"]];
  const modeButtons = MODES.map(([m, label]) => el("button.small", { type: "button", "aria-pressed": "false",
    onclick: () => { if (ed) ed.changeMode(m); } }, label));
  const showMode = (m) => modeButtons.forEach((b, k) => b.setAttribute("aria-pressed", String(MODES[k][0] === m)));

  const mode = "wysiwyg";   // always opens formatted, so nobody has to know Markdown; Markdown is one click away
  // Changed means the words differ from the saved ones (switching mode or the editor's own
  // blank lines do not count).
  const words = (t) => t.split("\n").filter((l) => l.trim()).join("\n");
  let saved = { name: doc.name, kind: doc.kind, text: words(doc.text) };
  const changed = () => {
    dirty = name.value !== saved.name || kind.value !== saved.kind || (!!ed && words(tidy(ed.getMarkdown())) !== saved.text);
    status.textContent = dirty ? "Not saved" : "";
  };
  [name, kind].forEach((f) => f.addEventListener("input", changed));

  // The editor needs its box in the page, so it starts on the next frame.
  let ed = null;
  requestAnimationFrame(() => {
    ed = new Editor({
      el: host, hideModeSwitch: true, height: matchMedia("(max-width: 900px)").matches ? "75vh" : "max(420px, calc(100vh - 250px))", initialValue: doc.text, initialEditType: mode, previewStyle: "tab",
      autofocus: false,   // opening a script must not jump to its end
      usageStatistics: false,   // the package reports use to Google Analytics unless told not to
      theme: matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark",
      toolbarItems: [["heading", "bold", "italic", "strike"], ["hr", "quote"], ["ul", "ol", "task", "indent", "outdent"],
        ["table", "link"], ["code", "codeblock"]],   // no image button: it would paste pictures into the text
      events: {
        change: changed,
        changeMode: showMode,
      },
    });
    showMode(ed.isMarkdownMode() ? "markdown" : "wysiwyg");
    window.__scriptEditor = ed;   // for checks from the console
    dirty = false;
    status.textContent = "";
  });

  async function save() {
    if (!ed) return;
    saveBtn.disabled = true;
    try {
      const out = await send("PUT", "/api/scripts", { script: { id: doc.id, name: name.value, kind: kind.value, text: tidy(ed.getMarkdown()) }, base_rev: rev });
      rev = out.rev;
      saved = { name: out.name, kind: out.kind, text: words(out.text) };
      dirty = false;
      status.textContent = `Saved, version ${rev}`;
      document.querySelector(`.script-list a[href="#scripts/${doc.id}"] strong`)?.replaceChildren(out.name);
    } catch (e) {
      status.textContent = /changed since/.test(e.message)
        ? "Someone else saved this script since you opened it. Copy your changes, then reload the page to see theirs."
        : e.message;
    } finally { saveBtn.disabled = false; }
  }
  flush = save;
  saveOpen = async () => { if (dirty) await save(); return !dirty; };
  const section = el("section.script-editor", {},
    el("div.script-bar", {}, name, kind, el("div.script-modes", { role: "group", "aria-label": "Show the script as" }, modeButtons), saveBtn, status),
    doc.source ? el("p.small.muted", {}, `Imported from ${doc.source}. This copy is the one to edit now.`) : null,
    host);
  section.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "s") { e.preventDefault(); save(); }
  }, true);
  return section;
}

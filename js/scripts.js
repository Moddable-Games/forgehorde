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
    el("div.script-layout", {}, side, doc ? editor(doc) : el("p.empty", {}, id ? "No such script." : "Start a script with New script.")));
  return () => { window.removeEventListener("beforeunload", guard); if (dirty && flush) flush(); };
}

let dirty = false;
let flush = null;   // saves the open script; run when leaving the page with changes
const guard = (e) => { if (dirty) { e.preventDefault(); e.returnValue = ""; } };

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
  const section = el("section.script-editor", {},
    el("div.script-bar", {}, name, kind, el("div.script-modes", { role: "group", "aria-label": "Show the script as" }, modeButtons), saveBtn, status),
    doc.source ? el("p.small.muted", {}, `Imported from ${doc.source}. This copy is the one to edit now.`) : null,
    host);
  section.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "s") { e.preventDefault(); save(); }
  }, true);
  return section;
}

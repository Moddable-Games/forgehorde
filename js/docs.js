// Docs: the Markdown files in docs/, rendered.
import { el, link } from "./api.js";
import { render as md } from "./md.js";

const DOCS = [
  ["START.md", "Getting started"],
  ["API.md", "REST API"],
  ["MCP.md", "MCP"],
  ["PLUGINS.md", "Writing a tool"],
];

export async function render(view, [name]) {
  const pick = DOCS.find(([file]) => file === name) || DOCS[0];
  const r = await fetch(`/docs/${pick[0]}`);
  const text = r.ok ? await r.text() : `Missing: docs/${pick[0]}`;
  view.append(
    el("div.doc-tabs", {}, DOCS.map(([file, title]) => el("a.button" + (file === pick[0] ? ".on" : ""), { href: `#docs/${file}` }, title)),
      link("/api/docs", "Live API reference")),
    el("article.doc", {}, md(text)));
}

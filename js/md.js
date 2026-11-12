// A small Markdown renderer for model answers and docs: headings, lists,
// fenced code (with a copy button), tables, inline code, bold, italic and
// links. Builds DOM nodes from text, never innerHTML, so model output cannot
// inject markup.
import { el, link } from "./api.js";

export function render(text) {
  const root = el("div.md");
  const lines = String(text || "").split("\n");
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    const fence = line.match(/^```\s*([\w+-]*)/);
    if (fence) {
      const code = [];
      i++;
      while (i < lines.length && !lines[i].startsWith("```")) code.push(lines[i++]);
      i++;
      root.append(codeBlock(code.join("\n"), fence[1]));
      continue;
    }
    const heading = line.match(/^(#{1,4})\s+(.*)/);
    if (heading) {
      root.append(el(`h${Math.min(heading[1].length + 1, 4)}`, {}, inline(heading[2])));
      i++;
      continue;
    }
    if (/^\s*([-*]|\d+\.)\s+/.test(line)) {
      const ordered = /^\s*\d+\./.test(line);
      const list = el(ordered ? "ol" : "ul");
      while (i < lines.length && /^\s*([-*]|\d+\.)\s+/.test(lines[i])) {
        list.append(el("li", {}, inline(lines[i].replace(/^\s*([-*]|\d+\.)\s+/, ""))));
        i++;
      }
      root.append(list);
      continue;
    }
    if (/^\|.*\|\s*$/.test(line) && i + 1 < lines.length && /^\|[\s:|-]+\|\s*$/.test(lines[i + 1])) {
      const cells = (l) => l.trim().slice(1, -1).split("|").map((c) => c.trim());
      const table = el("table.list");
      table.append(el("tr", {}, cells(line).map((c) => el("th", {}, inline(c)))));
      i += 2;
      while (i < lines.length && /^\|.*\|\s*$/.test(lines[i])) {
        table.append(el("tr", {}, cells(lines[i]).map((c) => el("td", {}, inline(c)))));
        i++;
      }
      root.append(el("div.scroll-x", {}, table));
      continue;
    }
    if (!line.trim()) {
      i++;
      continue;
    }
    const para = [];
    while (i < lines.length && lines[i].trim() && !/^(```|#{1,4}\s|\s*([-*]|\d+\.)\s|\|)/.test(lines[i])) para.push(lines[i++]);
    if (!para.length) para.push(lines[i++]);
    root.append(el("p", {}, inline(para.join(" "))));
  }
  return root;
}

function codeBlock(code, lang) {
  const copy = el("button.small.copy", {
    onclick: async (e) => {
      try {
        await navigator.clipboard.writeText(code);
        e.target.textContent = "Copied";
        setTimeout(() => (e.target.textContent = "Copy"), 2000);
      } catch {
        e.target.textContent = "Select and copy";
      }
    },
  }, "Copy");
  return el("div.code", {}, el("div.code-head", {}, el("span.label", {}, lang || "code"), copy), el("pre", {}, el("code", {}, code)));
}

function inline(text) {
  const out = [];
  const pattern = /(`[^`]+`)|(\*\*[^*]+\*\*)|(\*[^*]+\*)|(\[[^\]]+\]\([^)\s]+\))/g;
  let last = 0;
  let m;
  while ((m = pattern.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const t = m[0];
    if (m[1]) out.push(el("code", {}, t.slice(1, -1)));
    else if (m[2]) out.push(el("strong", {}, t.slice(2, -2)));
    else if (m[3]) out.push(el("em", {}, t.slice(1, -1)));
    else {
      const [, label, href] = t.match(/\[([^\]]+)\]\(([^)]+)\)/);
      out.push(/^(https?:|#|\/)/.test(href) ? link(href, label) : label);
    }
    last = m.index + t.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

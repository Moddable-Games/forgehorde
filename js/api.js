// Talking to the ForgeHorde server. The browser on this machine is signed in by a
// cookie set when index.html loads; everything else sends a key.

export async function get(path) {
  const r = await fetch(path, { credentials: "same-origin" });
  if (!r.ok) throw new Error(await errorText(r));
  return r.json();
}

export async function send(method, path, body) {
  const r = await fetch(path, {
    method,
    credentials: "same-origin",
    headers: { "content-type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!r.ok) throw new Error(await errorText(r));
  return r.json();
}

// Streams an NDJSON response, calling onPiece for each parsed line.
export async function stream(path, body, onPiece, signal) {
  const r = await fetch(path, {
    method: "POST",
    credentials: "same-origin",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!r.ok) throw new Error(await errorText(r));
  const reader = r.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let cut;
    while ((cut = buffer.indexOf("\n")) >= 0) {
      const line = buffer.slice(0, cut).trim();
      buffer = buffer.slice(cut + 1);
      if (line) onPiece(JSON.parse(line));
    }
  }
}

async function errorText(r) {
  try {
    const j = await r.json();
    return typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail || j);
  } catch {
    return `${r.status} ${r.statusText}`;
  }
}

// Small DOM helper: el("div.class", {attr: value}, child, child...)
export function el(spec, attrs = {}, ...children) {
  const [tag, ...classes] = spec.split(".");
  const node = document.createElement(tag || "div");
  if (classes.length) node.className = classes.join(" ");
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (k === "text") node.textContent = v;
    else node.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    node.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return node;
}

// External links open in a new tab.
export function link(href, text) {
  const external = /^https?:/.test(href);
  return el("a", { href, target: external ? "_blank" : null, rel: external ? "noopener" : null }, text || href);
}

// The head of every page: title, one line on what the page is for, and the
// page's own actions on the right.
export function pageHead(title, lede, ...actions) {
  return el("header.page-head", {},
    el("div", {}, el("h1", {}, title), lede ? el("p.lede", {}, lede) : null),
    actions.length ? el("div.page-actions", {}, actions) : null);
}

// Tabs between views of one page: [[href, label], ...]; end = something to
// place at the far right of the tab row.
export function tabs(items, current, end) {
  return el("nav.tabs", {}, items.map(([href, label]) => el("a" + (href === current ? ".on" : ""), { href }, label)),
    end ? el("span.tabs-end", {}, end) : null);
}

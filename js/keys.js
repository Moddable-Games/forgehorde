// Keys and audit: make a scoped key for an agent (shown once, kept in the
// Keychain), revoke keys, and read the audit log of every call.
import { el, get, send } from "./api.js";

export async function render(view) {
  const [{ scopes, keys }, audit] = await Promise.all([get("/api/keys"), get("/api/audit?limit=150")]);
  const name = el("input", { placeholder: "agent name, e.g. claude-code", maxlength: 40 });
  const boxes = scopes.map((s) => el("label", {}, el("input", { type: "checkbox", value: s, checked: s !== "admin" ? true : null }), s));
  const shown = el("div", {});
  const make = el("button.primary", { onclick: async () => {
    const chosen = boxes.map((b) => b.querySelector("input")).filter((i) => i.checked).map((i) => i.value);
    try {
      const r = await send("POST", "/api/keys", { name: name.value.trim(), scopes: chosen });
      shown.replaceChildren(el("p", {}, `Key for ${r.name}. It is shown this once; it is also in the Keychain as `, el("code", {}, r.keychain), "."),
        el("div.key-shown", {}, r.key));
    } catch (e) {
      shown.replaceChildren(el("p.error", {}, e.message));
    }
  } }, "Make key");

  view.append(el("div", {}, el("h1", {}, "Keys"),
    el("p.lede", {}, "Each agent gets its own key with only the scopes it needs. Forge keeps a hash; the key itself lives in the Keychain. chat: talk to models · run-tools: start tools and bench runs · read-outputs: read results and conversations · admin: keys and the audit log.")),
    el("section.panel", {}, el("div.row", {}, name, el("div.checks", {}, boxes), make), shown),
    el("section.panel", {}, el("div.label", {}, "Keys"), keys.length ? el("div.scroll-x", {}, el("table.list", {},
      el("tr", {}, ["Name", "Scopes", "Created", "Last used", ""].map((h) => el("th", {}, h))),
      keys.map((k) => el("tr", {}, el("td", {}, k.name), el("td", {}, k.scopes.join(", ")), el("td.num", {}, k.created),
        el("td.num", {}, k.last_used || "never"),
        el("td", {}, el("button.small", { onclick: async () => {
          await send("DELETE", `/api/keys/${encodeURIComponent(k.name)}`);
          view.replaceChildren();
          render(view);
        } }, "Revoke")))))) : el("p.empty", {}, "No agent keys yet.")),
    el("section.panel", {}, el("div.label", {}, "Audit log (latest 150)"), el("div.scroll-x", {}, el("table.list", {},
      el("tr", {}, ["When", "Who", "Via", "Action", "Status", "ms"].map((h) => el("th", {}, h))),
      audit.map((a) => el("tr", {}, el("td.num", {}, a.at.replace("T", " ")), el("td", {}, a.who), el("td", {}, a.via),
        el("td", {}, a.action, a.detail ? el("div.lede", {}, a.detail) : null),
        el("td", {}, el("span.pill" + (a.status < 300 ? ".ok" : ".bad"), {}, a.status)), el("td.num", {}, a.ms)))))));
}

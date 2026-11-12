// Keys and audit: make a scoped key for an agent (shown once, kept in the
// Keychain), revoke keys, and read the audit log of every call.
import { el, get, pageHead, send } from "./api.js";

export async function render(view) {
  const { scopes, keys } = await get("/api/keys");
  const name = el("input", { placeholder: "e.g. rpgjs-agent", maxlength: 40 });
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

  view.append(pageHead("Keys", "Each agent gets its own key with only the scopes it needs. ForgeHorde keeps a hash; the key itself lives in the Keychain."),
    el("section.panel.stack", {},
      el("h2", {}, "Make a key"),
      el("div.key-form", {}, el("label.field", {}, el("span.label", {}, "Agent name"), name),
        el("div.field", {}, el("span.label", {}, "Scopes"), el("div.checks", {}, boxes)), make),
      el("dl.scope-list", {},
        el("dt", {}, "chat"), el("dd", {}, "list models, chat, save prompts"),
        el("dt", {}, "run-tools"), el("dd", {}, "start tools, bench runs and downloads"),
        el("dt", {}, "read-outputs"), el("dd", {}, "read jobs, files, conversations and bench runs"),
        el("dt", {}, "admin"), el("dd", {}, "make and revoke keys, read the logs")),
      shown),
    el("section.panel.flush", {}, el("div.panel-head", {}, el("h2", {}, "Agent keys")), keys.length ? el("div.scroll-x", {}, el("table.list", {},
      el("thead", {}, el("tr", {}, ["Name", "Scopes", "Created", "Last used", ""].map((h) => el("th", {}, h)))),
      el("tbody", {}, keys.map((k) => el("tr", {}, el("td", {}, el("strong", {}, k.name)), el("td", {}, k.scopes.join(", ")), el("td.when.num", {}, k.created),
        el("td.when.num", {}, k.last_used || "never"),
        el("td", {}, el("button.small.danger", { onclick: async () => {
          await send("DELETE", `/api/keys/${encodeURIComponent(k.name)}`);
          view.replaceChildren();
          render(view);
        } }, "Revoke"))))))) : el("p.empty.panel-pad", {}, "No agent keys yet. Make one above for each agent that needs ForgeHorde.")),
    el("p.lede", {}, "Every call each key makes is on the ", el("a", { href: "#logs/calls" }, "Logs page"), "."));
}

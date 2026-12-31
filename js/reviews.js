// "Waiting on you" on the Jobs page: reviews and decisions agents have asked the
// owner for, each with links to what to look at, a note and two answers. The
// answer is saved in ForgeHorde (data/reviews.json), where agents read it back.
// Decided reviews fold into a short list below.
import { el, get, send } from "./api.js";

const when = (t) => new Date(t * 1000).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

export async function reviewsPanel() {
  const [items, batches] = await Promise.all([get("/api/reviews").catch(() => []),
    get("/api/recipe-runs?waiting=true").catch(() => [])]);   // recipes with results to approve
  const open = items.filter((r) => r.status === "waiting");
  const done = items.filter((r) => r.status !== "waiting");
  const panel = el("section.panel.panel-pad.reviews", {},
    el("div.panel-head", {}, el("h2", {}, "Waiting on you"),
      el("span.pill" + (open.length + batches.length ? ".warn" : ".ok"), {}, open.length + batches.length ? `${open.length + batches.length} open` : "nothing open")),
    batches.length ? el("ul.plain.review-list", {}, batches.map((b) => el("li.review", {},
      el("strong", {}, `${b.recipe}: ${b.count} to approve`), el("p.small", {}, el("a", { href: `#recipes/run/${b.id}` }, b.collection))))) : null,
    open.length ? el("ul.plain.review-list", {}, open.map(card)) : batches.length ? null : el("p.empty.small", {}, "No reviews or decisions waiting."),
    done.length ? el("details", {}, el("summary.small", {}, `Decided (${done.length})`),
      el("ul.plain.review-list", {}, done.map(decided))) : null);
  return panel;
}

function card(r) {
  const note = el("textarea.review-note", { rows: 2, placeholder: "Note (what to change, or anything to keep in mind)" });
  const status = el("p.small.muted", {});
  const answer = (choice) => el("button" + (choice === "approved" ? ".primary" : ""), { type: "button", onclick: async () => {
    try {
      await send("POST", `/api/reviews/${r.id}`, { status: choice, note: note.value });
      item.replaceWith(decided({ ...r, status: choice, note: note.value, decided: Date.now() / 1000 }));
    } catch (e) {
      status.replaceChildren(el("span.error", {}, e.message));
    }
  } }, choice === "approved" ? "Approve" : "Needs changes");
  const item = el("li.review", {},
    el("strong", {}, r.title),
    el("p", {}, r.question),
    r.links.length ? el("p.small", {}, "Look at: ", r.links.flatMap((l, i) => [i ? ", " : "", el("a", { href: l.href }, l.label)])) : null,
    el("p.small.muted", {}, `Asked by ${r.who}, ${when(r.created)}`),
    note, el("div.row", {}, answer("approved"), answer("changes")), status);
  return item;
}

function decided(r) {
  return el("li.small", {},
    el("span.pill" + (r.status === "approved" ? ".ok" : ".warn"), {}, r.status === "approved" ? "approved" : "changes"),
    " ", r.title, r.note ? el("span.muted", {}, `: ${r.note}`) : null,
    el("span.muted", {}, ` (${when(r.decided)})`));
}

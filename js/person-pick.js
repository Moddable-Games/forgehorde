// The Person box on tools that draw characters (tool.json "people": true): pick someone from
// the People page and a kept pose, and the form takes them in. The prompt gets their tags and
// words (rules included), Avoid gets their avoid list, the reference picture is their kept
// pose or reference, and the run records them so the server checks their rules (cast.check_run).

import { el, get } from "./api.js";

// fields: the tool form's fields (name -> {spec, input, set}); collection: the collection box.
// startWith: a People id to pick at once: filled in from their own page (fillNow), or only
// picked again when an earlier run with them is edited or run again (its prompt has them already).
export function personBox(fields, collection, startWith, fillNow) {
  const who = el("select", { "aria-label": "Person" }, el("option", { value: "" }, "Nobody in particular"));
  const pose = el("select", { "aria-label": "Pose", disabled: true }, el("option", { value: "" }, "Their main picture"));
  const status = el("span.hint", {}, "Optional. Fills the prompt, the Avoid list and a kept picture from the People page, and keeps their rules.");
  const fill = el("button.small", { type: "button", disabled: true }, "Fill in");
  let chosen = null;          // the person the run is recorded with
  let added = { prompt: "" }; // what the last fill put in, so a new fill replaces it

  get("/api/cast").then((list) => {
    who.append(...list.map((p) => el("option", { value: p.id }, p.name)));
    if (!startWith || !list.some((p) => p.id === startWith)) return;
    who.value = startWith;
    pick().then(() => {
      if (fillNow) fill.click();
      else { chosen = startWith; status.textContent = `${who.selectedOptions[0].textContent}, as in the earlier run. Their rules are checked when the run is queued.`; }
    });
  }).catch((e) => { status.textContent = `People not loaded: ${e.message}`; });

  async function pick() {
    fill.disabled = pose.disabled = !who.value;
    pose.replaceChildren(el("option", { value: "" }, "Their main picture"));
    if (!who.value) { chosen = null; status.textContent = "Nobody picked: the run draws whoever the prompt describes."; return; }
    const d = await get(`/api/cast/${who.value}`);
    const labels = [...new Set((d.media || []).filter((m) => m.status === "kept" && m.kind === "pose" && m.label).map((m) => m.label))];
    pose.append(...labels.map((l) => el("option", { value: l }, l)));
    status.textContent = labels.length ? "" : "No kept poses yet: their main kept picture is used, if any.";
  }
  who.addEventListener("change", () => pick().catch((e) => { status.textContent = e.message; }));

  fill.addEventListener("click", async () => {
    const id = who.value;
    if (!id) return;
    try {
      const [words, { picture }] = await Promise.all([get(`/api/cast/${id}/prompt`),
        get(`/api/cast/${id}/reference?pose=${encodeURIComponent(pose.value)}`)]);
      const name = who.selectedOptions[0].textContent;
      const done = [];
      const words_in = fields.prompt || fields.words;   // Faceset asks who they are, not for a prompt
      const prompt = words_in?.input;
      if (prompt) {
        // A prompt read in CLIP's 77 tokens (SDXL, Redraw: max_tokens) takes their tags alone; longer readers get the words too.
        const parts = words_in.spec.max_tokens && words.tags ? [words.tags] : [words.tags, words.prompt];
        const block = parts.map((t) => (t || "").trim().replace(/[.,]$/, "")).filter(Boolean).join(". ") + ".";
        let rest = prompt.value;
        if (added.prompt && rest.startsWith(added.prompt)) rest = rest.slice(added.prompt.length);
        const has = rest.toLowerCase().includes(block.slice(0, -1).toLowerCase());   // already there (a default, a rerun)
        const next = has ? rest : rest.trim() ? `${block} ${rest.trim()}` : `${block} `;
        const most = Number(prompt.getAttribute("maxlength")) || Infinity;
        if (next.length > most) throw new Error(`Their words and the prompt come to ${next.length} characters, over this tool's ${most}. Shorten the prompt first.`);
        prompt.value = next;
        added.prompt = has ? "" : `${block} `;
        prompt.dispatchEvent(new Event("input"));   // the token counter follows
        done.push("prompt");
      }
      const avoid = (fields.avoid || fields.negative)?.input;
      if (avoid && words.avoid) {
        const have = avoid.value.split(",").map((w) => w.trim().toLowerCase()).filter(Boolean);
        const more = words.avoid.split(",").map((w) => w.trim()).filter((w) => w && !have.includes(w.toLowerCase()));
        if (more.length) { avoid.value = [avoid.value.trim(), more.join(", ")].filter(Boolean).join(", "); done.push("Avoid"); }
      }
      // The picture goes to a reference input, else into an empty picture input (the one to redraw, a video's start).
      const slot = fields.reference?.set ? fields.reference
        : Object.values(fields).find((f) => f.spec.type === "image" && f.set && !f.value());
      if (picture && slot) { slot.set(picture.src); done.push(pose.value ? `the ${pose.value} pose` : "their kept picture"); }
      const face = fields.face?.input;   // Faceset: a face that is never shown is drawn that way
      if (face && /face is always hidden/i.test(words.prompt || "")) { face.value = "hidden"; face.dispatchEvent(new Event("change")); done.push("Face never shown"); }
      if (!collection.value.trim()) collection.value = name;
      chosen = id;
      status.textContent = `${name}: ${done.join(", ") || "nothing to fill"}. Their rules are checked when the run is queued.`;
    } catch (e) { status.textContent = e.message; }
  });

  const node = el("fieldset.field.person-box", {}, el("legend.label", {}, "Person"),
    el("div.row", {}, who, pose, fill), status);
  return { node, value: () => (who.value && chosen === who.value ? chosen : null) };
}

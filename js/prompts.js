// Saved system prompts: a picker that fills a system prompt box, "Save as
// prompt" to keep what is in the box under a name, and Delete for a saved one
// you loaded. Shipped prompts (catalog/prompts.json) cannot be deleted; yours
// live in data/prompts.json. Used by Chat and Compare.
import { el, send } from "./api.js";

export function promptTools(box, prompts) {
  let loaded = null;                       // the saved prompt last loaded, if it is yours
  const picker = el("select", { "aria-label": "Saved system prompts", title: "Fills the system prompt box; sends nothing" });
  const saveButton = el("button", { title: "Keep what is in the system prompt box under a name", onclick: () => openForm() }, "Save as prompt");
  const deleteButton = el("button", { hidden: true, onclick: () => remove() }, "Delete");
  const name = el("input", { type: "text", maxlength: 80, placeholder: "Name for this prompt", "aria-label": "Prompt name" });
  const note = el("span.prompt-note", {});
  const form = el("form.prompt-save", { hidden: true },
    name, el("button.primary", { type: "submit" }, "Save"), el("button", { type: "button", onclick: () => closeForm() }, "Cancel"), note);

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!name.value.trim()) return name.focus();
    try {
      const saved = await send("POST", "/api/prompts", { name: name.value, text: box.value });
      prompts.splice(0, prompts.length, ...prompts.filter((p) => !(p.mine && p.name === saved.name)), saved);
      fill();
      loaded = saved;
      deleteButton.hidden = false;
      closeForm();
    } catch (err) {
      note.textContent = err.message;
    }
  });
  name.addEventListener("keydown", (e) => e.key === "Escape" && closeForm());

  picker.addEventListener("change", () => {
    const p = prompts.find((x) => x.id === picker.value);
    if (p) {
      box.value = p.text;
      box.dispatchEvent(new Event("input"));
    }
    loaded = p?.mine ? p : null;
    deleteButton.hidden = !loaded;
    deleteButton.title = loaded ? `Delete your saved prompt "${loaded.name}"` : "";
    picker.value = "";
  });

  function fill() {
    const shipped = prompts.filter((p) => !p.mine);
    const mine = prompts.filter((p) => p.mine);
    const options = [el("option", { value: "" }, "Load a system prompt…"), ...shipped.map((p) => el("option", { value: p.id }, p.name))];
    if (mine.length) options.push(el("optgroup", { label: "Yours" }, mine.map((p) => el("option", { value: p.id }, p.name))));
    picker.replaceChildren(...options);
  }

  function openForm() {
    if (!box.value.trim()) {
      box.focus();
      box.placeholder = "Write a system prompt here first, then save it";
      return;
    }
    note.textContent = "Saving under a name you already used replaces it.";
    name.value = loaded?.name || "";
    form.hidden = false;
    name.focus();
  }

  function closeForm() {
    form.hidden = true;
    note.textContent = "";
  }

  async function remove() {
    if (!loaded) return;
    if (deleteButton.dataset.armed !== loaded.id) {
      deleteButton.dataset.armed = loaded.id;
      deleteButton.textContent = "Sure? Delete";
      setTimeout(() => { delete deleteButton.dataset.armed; deleteButton.textContent = "Delete"; }, 3000);
      return;
    }
    await send("DELETE", `/api/prompts/${loaded.id}`);
    prompts.splice(0, prompts.length, ...prompts.filter((p) => p.id !== loaded.id));
    loaded = null;
    deleteButton.hidden = true;
    deleteButton.textContent = "Delete";
    fill();
  }

  fill();
  return { tools: el("div.prompt-tools", {}, picker, saveButton, deleteButton), form };
}


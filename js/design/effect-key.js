// What an effect layer's baked picture is made from: everything under it plus its own
// settings. The editor (bakeEffects in js/design.js) and the server's bake page
// (js/bake.js) both name a bake by the SHA-1 of this text, so a picture made by either
// is not made again by the other while nothing under the effect has changed.

export function effectKey(page, index) {
  const l = page.layers[index];
  return JSON.stringify([page.width, page.height, page.background, page.layers.slice(0, index), l.plugin, l.params || {}, +l.time || 0]);
}

export async function keyHash(text) {
  const d = await crypto.subtle.digest("SHA-1", new TextEncoder().encode(text));
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

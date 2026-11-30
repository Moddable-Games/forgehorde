// Runs before the editor. The frame has an opaque origin (sandboxed), where touching
// localStorage or IndexedDB throws. The editor keeps its settings in localStorage (Config.js)
// and its autosave in IndexedDB (Storage.js): settings live in memory here (the Scene page
// sends the saved ones and keeps changes), and without IndexedDB the editor's Storage turns
// itself off; the Scene page saves the scene instead (forgehorde.js).
(function () {
  // the editor's settings as the Scene page kept them (#settings=<base64 JSON>), else
  // the editor's defaults with filmic tone mapping (PBR materials and HDR lighting need it)
  const memory = {};
  const NAME = "threejs-editor";
  try {
    const m = location.hash.match(/settings=([^&]+)/);
    if (m) memory[NAME] = decodeURIComponent(escape(atob(decodeURIComponent(m[1]))));
  } catch (e) { /* a broken hash: defaults */ }
  if (!memory[NAME]) memory[NAME] = JSON.stringify({ "project/renderer/toneMapping": 4, "project/renderer/toneMappingExposure": 1 });
  const store = {
    getItem: (k) => (k in memory ? memory[k] : null),
    setItem: (k, v) => { memory[k] = String(v); if (k === NAME) window.parent.postMessage({ type: "settings", value: memory[k] }, "*"); },
    removeItem: (k) => { delete memory[k]; },
    clear: () => { for (const k of Object.keys(memory)) delete memory[k]; },
    key: (i) => Object.keys(memory)[i] ?? null,
    get length() { return Object.keys(memory).length; },
  };
  // Config.js reads and writes window.localStorage[name] directly, so the store is a Proxy
  // that turns property access into getItem / setItem.
  const proxy = new Proxy(store, {
    get: (t, k) => (k in t ? t[k] : memory[k]),
    set: (t, k, v) => { t.setItem(k, v); return true; },
    deleteProperty: (t, k) => { delete memory[k]; return true; },
  });
  try { Object.defineProperty(window, "localStorage", { value: proxy, configurable: true }); } catch (e) { console.warn("localStorage shim", e); }
  try { Object.defineProperty(window, "indexedDB", { value: undefined, configurable: true }); } catch (e) { console.warn("indexedDB shim", e); }
  window.__forgeSettings = memory;
})();

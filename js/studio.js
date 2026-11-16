// Studio: editors for the assets the tools make (roadmap 7, "one studio").
// This tab: Pixelorama's web build (beside our own Sprite editor, js/sprite.js, for comparison) (MIT) served locally at
// /studio/pixelorama/ (bin/get-pixelorama fetches it). It runs inside the page;
// pictures go in through its File > Open (or a file dropped on it) and come out
// as browser downloads.
import { el } from "./api.js";

const EDITOR = "/studio/pixelorama/";

export async function render(view) {
  const ok = await fetch(EDITOR, { method: "HEAD" }).then((r) => r.ok).catch(() => false);
  if (!ok) {
    view.append(el("div.studio-missing", {},
      el("h2", {}, "Pixel editor not installed"),
      el("p", {}, "Run bin/get-pixelorama (about 47 MB), then reload this page.")));
    return;
  }
  view.append(el("div.studio", {},
    el("div.studio-bar", {},
      el("span", {}, "Pixelorama. Open a picture with File > Open or drop one on the editor; saved work downloads to your browser."),
      el("a", { href: EDITOR, target: "_blank", rel: "noopener" }, "Open in its own tab")),
    el("iframe.studio-frame", { src: EDITOR, title: "Pixelorama pixel editor", allow: "clipboard-read; clipboard-write; fullscreen" })));
}

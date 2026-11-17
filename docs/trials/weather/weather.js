// Trial viewer: pick a rooftop, then a weather; the arrow keys step through them.
(async function () {
  const items = await (await fetch("weathers.json")).json();
  const scenes = ["C11", "B7"];
  let scene = scenes[0], index = 0;
  const player = document.getElementById("player");
  const now = document.getElementById("now");
  const list = document.getElementById("list");
  const nav = document.getElementById("scenes");

  function show() {
    player.src = scene + "/" + items[index].file;
    now.textContent = scene + ": " + items[index].name + " (" + (index + 1) + " of " + items.length + ")";
    for (const b of nav.children) b.setAttribute("aria-pressed", String(b.textContent === scene));
    list.querySelectorAll("button").forEach((b, k) => b.setAttribute("aria-pressed", String(k === index)));
  }
  for (const s of scenes) {
    const b = document.createElement("button");
    b.textContent = s;
    b.addEventListener("click", () => { scene = s; show(); });
    nav.append(b);
  }
  const sheet = document.createElement("button");
  sheet.textContent = "Contact sheet";
  sheet.addEventListener("click", () => window.open(scene + "/weathers.jpg", "_blank"));
  nav.append(sheet);
  items.forEach((it, k) => {
    const li = document.createElement("li");
    const b = document.createElement("button");
    b.textContent = it.name.replace("+", " + ");
    b.addEventListener("click", () => { index = k; show(); });
    li.append(b);
    list.append(li);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "ArrowRight") { index = (index + 1) % items.length; show(); }
    if (e.key === "ArrowLeft") { index = (index + items.length - 1) % items.length; show(); }
  });
  show();
})();

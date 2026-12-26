import { startViewer } from "./spin-viewer.js";

/** Colour and size selection. All labels and prices come from the server's data. */
export function startProduct(root) {
  const data = JSON.parse(root.querySelector("[data-product-data]").textContent);
  const $ = (s) => root.querySelector(s);
  const all = (s) => [...root.querySelectorAll(s)];
  const viewerEl = $("[data-viewer]");
  let color = viewerEl?.dataset.color ?? Object.keys(data.colors)[0];
  const stage = () => root.style.setProperty("--stage", data.colors[color].backdrop);
  stage();
  const viewer = viewerEl && startViewer(viewerEl, data.colors[color], (view) => {
    for (const b of all("[data-view]")) b.setAttribute("aria-pressed", String(b.dataset.view === String(view)));
  });

  for (const b of all("[data-view]")) {
    b.addEventListener("click", () => (b.dataset.view === "turn" ? viewer.showTurn() : viewer.showPhoto(Number(b.dataset.view))));
  }

  function showSize() {
    const input = $("input[name=variant]:checked");
    const s = input && data.colors[color].sizes[input.dataset.size];
    for (const b of all("[data-buy-button]")) b.disabled = !s;
    const stock = $("[data-stock]");
    if (!s) {
      if (stock) stock.textContent = stock.dataset.none;
      return;
    }
    $("[data-price]").textContent = s.price;
    const compare = $("[data-compare]");
    compare.textContent = s.compare;
    compare.hidden = !s.compare;
    const ruler = $("[data-ruler]");
    if (!ruler) return;
    $("[data-width]").textContent = s.width;
    $("[data-length]").textContent = s.length;
    stock.textContent = s.left > 3 ? stock.dataset.ready : stock.dataset.few.replace("#", s.left);
    placeMark(ruler, s.width);
  }

  // The scale is cropped at both ends on narrow screens, so measure from its centre.
  function placeMark(ruler, cm) {
    const from = Number(ruler.dataset.from), to = Number(ruler.dataset.to);
    const w = ruler.clientWidth, h = ruler.clientHeight;
    const units = (to - from) * 20, scale = Math.max(w / units, h / 44);
    const x = w / 2 + ((cm - from) * 20 - units / 2) * scale;
    $("[data-ruler-mark]").style.transform = `translateX(${x}px)`;
  }

  function showColor(key) {
    color = key;
    const c = data.colors[key];
    stage();
    for (const el of all("[data-color-name]")) el.textContent = c.name;
    viewer?.setColor(c);
    all(".thumb:not(.thumb-turn) img").forEach((img, i) => {
      const p = c.photos[i];
      img.closest("button").hidden = !p;
      if (p) [img.src, img.alt] = [p.thumb, p.alt];
    });
    for (const input of all("input[name=variant]")) {
      const s = c.sizes[input.dataset.size];
      input.disabled = !s?.left;
      if (s) input.value = s.id;
      if (input.disabled) input.checked = false;
    }
    if (all("input[name=variant]").length && !$("input[name=variant]:checked")) {
      const first = $("input[name=variant]:not(:disabled)");
      if (first) first.checked = true;
    }
    if ($("[data-price]")) showSize();
    const link = $("[data-hero-link]");
    if (link) link.href = `${root.dataset.link}?warna=${key}`;
    else history.replaceState(null, "", `?warna=${key}`);
  }

  root.addEventListener("change", (e) => {
    if (e.target.matches("[data-color-input]")) showColor(e.target.value);
    if (e.target.matches("input[name=variant]")) showSize();
  });
  const checked = $("[data-color-input]:checked");
  if (checked && checked.value !== color) showColor(checked.value); // restored by the back button
  if ($("[data-price]")) {
    showSize();
    addEventListener("resize", showSize);
  }
}

/** Gallery, colour and size. All labels and prices come from the server's data. */
export function startProduct(root) {
  const data = JSON.parse(root.querySelector("[data-product-data]").textContent);
  const $ = (s) => root.querySelector(s);
  const all = (s) => [...root.querySelectorAll(s)];
  const track = $("[data-track]"), turn = $("[data-turn]");
  let color = $("[data-color-input]:checked")?.value ?? Object.keys(data.colors)[0];
  let viewer = null;

  // Photos
  const thumbs = () => all("[data-thumb]");
  const mark = (i) => thumbs().forEach((b, k) => b.setAttribute("aria-pressed", String(k === i)));
  track.addEventListener("scroll", () => mark(Math.round(track.scrollLeft / track.clientWidth)), { passive: true });
  root.addEventListener("click", (e) => {
    const b = e.target.closest("[data-thumb]");
    if (!b) return;
    if (turn) turn.hidden = true;
    track.scrollTo({ left: Number(b.dataset.thumb) * track.clientWidth, behavior: "smooth" });
  });

  // The turntable loads only when it is asked for.
  $("[data-turn-open]")?.addEventListener("click", async () => {
    turn.hidden = false;
    const { startViewer } = await import("./spin-viewer.js");
    viewer ??= startViewer($("[data-viewer]"), data.colors[color], () => {});
    $("[data-tape]").focus({ preventScroll: true });
  });
  $("[data-turn-close]")?.addEventListener("click", () => { turn.hidden = true; $("[data-turn-open]").focus(); });

  function showSize() {
    const input = $("input[name=variant]:checked"), s = input && data.colors[color].sizes[input.dataset.size];
    for (const b of all("[data-buy-button]")) b.disabled = !s;
    const stock = $("[data-stock]");
    if (!s) { stock.textContent = stock.dataset.none; return; }
    $("[data-price]").textContent = s.price;
    for (const x of document.querySelectorAll("[data-price-copy]")) x.textContent = s.price;
    const old = $("[data-compare]");
    old.textContent = s.compare;
    old.hidden = !s.compare;
    if ($("[data-width]")) { $("[data-width]").textContent = s.width; $("[data-length]").textContent = s.length; }
    stock.textContent = s.left > 3 ? stock.dataset.ready : stock.dataset.few.replace("#", s.left);
  }

  function showColor(key) {
    color = key;
    const c = data.colors[key];
    $("[data-color-name]").textContent = c.name;
    track.replaceChildren(...c.photos.map((p) => {
      const slide = Object.assign(document.createElement("div"), { className: "slide" });
      slide.append(Object.assign(new Image(), { srcset: p.srcset, sizes: "(min-width: 900px) 600px, 100vw", src: p.src, alt: p.alt }));
      return slide;
    }));
    thumbs().forEach((b, i) => { b.hidden = !c.photos[i]; if (c.photos[i]) b.firstElementChild.src = c.photos[i].thumb; });
    track.scrollLeft = 0;
    if (turn) {
      const has = Boolean(c.model || c.frames.length);
      $("[data-turn-open]").hidden = !has;
      if (!has) turn.hidden = true; else viewer?.setColor(c);
    }
    for (const input of all("input[name=variant]")) {
      const s = c.sizes[input.dataset.size];
      input.disabled = !s?.left;
      input.closest(".size").classList.toggle("out", input.disabled);
      if (s) input.value = s.id;
      if (input.disabled) input.checked = false;
    }
    if (!$("input[name=variant]:checked")) { const first = $("input[name=variant]:not(:disabled)"); if (first) first.checked = true; }
    showSize();
    history.replaceState(null, "", `?warna=${key}`);
  }

  root.addEventListener("change", (e) => {
    if (e.target.matches("[data-color-input]")) showColor(e.target.value);
    if (e.target.matches("input[name=variant]")) showSize();
  });
  showSize();

  // Size finder: compares one measurement with every size, sold out ones included.
  const fit = $("[data-fit]");
  fit?.querySelector("input").addEventListener("input", (e) => {
    const out = fit.querySelector("output"), mine = Number(e.target.value);
    if (!(mine >= 20)) { out.textContent = ""; return; }
    const sizes = Object.entries(data.colors[color].sizes).filter(([, s]) => s.width);
    const [size, s] = sizes.reduce((a, b) => (Math.abs(b[1].width - mine) < Math.abs(a[1].width - mine) ? b : a));
    const gap = Math.abs(s.width - mine);
    out.textContent = (gap === 0 ? out.dataset.same : gap > 4 ? out.dataset.far : out.dataset.near).replace("{size}", size).replace("{gap}", String(gap).replace(".", ","));
    const input = all("input[name=variant]").find((x) => x.dataset.size === size);
    if (gap <= 4 && input && !input.disabled) { input.checked = true; showSize(); }
  });

  // On a phone the buy button follows once the real one has scrolled away.
  const bar = document.querySelector("[data-sticky]"), row = $("[data-buy-row]");
  if (bar && row) {
    new IntersectionObserver(([x]) => { bar.hidden = x.isIntersecting || x.boundingClientRect.top > 0; }).observe(row);
    bar.querySelector("[data-sticky-add]").addEventListener("click", () => row.querySelector("button").click());
  }
}

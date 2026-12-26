import { startProduct } from "./product.js";

document.documentElement.classList.add("js");
const $ = (s, root = document) => root.querySelector(s);
const $$ = (s, root = document) => [...root.querySelectorAll(s)];
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const toastBox = $("[data-toast]");
let toastTimer;

function toast(text) {
  ($$("dialog[open]").at(-1) ?? document.body).append(toastBox);
  toastBox.textContent = text;
  toastBox.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toastBox.hidden = true; }, 3200);
}
for (const n of ["htmx:sendError", "htmx:responseError"]) document.body.addEventListener(n, () => toast(document.body.dataset.error));
for (const el of $$("[data-product]")) startProduct(el);
for (const b of $$("[data-nojs]")) b.hidden = true;
if (matchMedia("(min-width: 900px)").matches) for (const d of $$("[data-open-wide]")) d.open = true;

// Dialogs. Links that open one still work as links without JavaScript.
document.addEventListener("click", (e) => {
  const opener = e.target.closest("[data-dialog]");
  if (opener && !e.metaKey && !e.ctrlKey) {
    e.preventDefault();
    const d = $(`#${opener.dataset.dialog}`);
    d.showModal();
    return $("[autofocus]", d)?.focus();
  }
  const d = e.target.closest("dialog");
  if (d && (e.target === d || e.target.closest("[data-close]"))) d.close();
});
const drawer = $("#cart");
const openCart = () => { if (!drawer.open) drawer.showModal(); };
$("[data-cart-link]")?.addEventListener("click", openCart);
document.body.addEventListener("cart-open", async () => { await fly(); openCart(); });
document.body.addEventListener("cart-count", (e) => {
  const badge = $("[data-cart-count]");
  if (!badge) return;
  badge.textContent = e.detail.value;
  badge.hidden = !e.detail.value;
});

// The photo goes to the bag, so it is clear what was added.
async function fly() {
  const from = $("[data-track] img"), to = $("[data-bag]"), added = $("#cart-body .added");
  if (!from || !to || !added || calm.matches || drawer.open) return;
  const a = from.getBoundingClientRect(), b = to.getBoundingClientRect();
  if (a.bottom < 0 || !b.width) return;
  const box = document.createElement("div");
  box.className = "flyer";
  box.append(Object.assign(new Image(), { src: from.currentSrc, alt: "" }));
  Object.assign(box.style, { left: `${a.left + a.width / 2 - 80}px`, top: `${Math.max(80, a.top + a.height / 2 - 100)}px`, width: "160px", height: "200px" });
  document.body.append(box);
  const x = b.left + b.width / 2 - (a.left + a.width / 2), y = b.top + 12 - (Math.max(80, a.top + a.height / 2 - 100) + 100);
  await box.animate([{ transform: "none" }, { transform: `translate(${x * 0.45}px, ${y * 0.75 - 40}px) scale(.55) rotate(6deg)`, offset: 0.55 }, { transform: `translate(${x}px, ${y}px) scale(.08)` }], { duration: 560, easing: "cubic-bezier(.4, 0, .3, 1)" }).finished;
  box.remove();
  to.classList.remove("full");
  requestAnimationFrame(() => to.classList.add("full"));
}

// The clicked photo grows into the product page.
document.addEventListener("click", (e) => {
  const photo = e.target.closest("[data-product-link]")?.querySelector(".card-art");
  if (photo) photo.style.viewTransitionName = "product-photo";
});
addEventListener("pageshow", (e) => { if (e.persisted) for (const x of $$(".card-art")) x.style.viewTransitionName = ""; });

// Motion on the home page can be stopped, and stays stopped.
const motion = $("[data-motion]");
if (motion) {
  const apply = (off) => {
    document.body.classList.toggle("still", off);
    $("span", motion).textContent = off ? motion.dataset.start : motion.dataset.stop;
    motion.setAttribute("aria-pressed", String(off));
  };
  let off = localStorage.getItem("still") === "1";
  apply(off);
  motion.addEventListener("click", () => { off = !off; localStorage.setItem("still", off ? "1" : "0"); apply(off); });
}

for (const form of $$("[data-autosubmit]")) {
  form.addEventListener("change", () => form.requestSubmit());
  form.addEventListener("submit", () => { for (const x of form.elements) if (!x.value || (x.name === "urut" && x.value === "baru")) x.disabled = true; });
}

// Checkout: every change asks the server for new totals.
const checkout = $("[data-checkout]");
if (checkout) {
  const f = checkout.elements;
  if (matchMedia("(max-width: 899px)").matches && !$("#voucher-error")) $(".summary", checkout).open = false;
  const requote = () => htmx.ajax("POST", checkout.dataset.quote, { source: checkout, target: "#summary", swap: "innerHTML" });
  checkout.addEventListener("change", (e) => { if (e.target.matches("[data-requote]")) requote(); });
  checkout.addEventListener("click", (e) => {
    const place = e.target.closest("[data-place]");
    if (e.target.closest("[data-requote-now]")) requote();
    if (place) {
      f.place.value = place.dataset.place;
      $("[data-place-label]").textContent = place.dataset.label;
      choosing(false);
      requote();
      f.street.focus();
    }
    if (e.target.closest("[data-place-change]")) { f.place.value = ""; choosing(true); f.cari.focus(); }
    if (e.target.closest("[data-manual-on]")) manual(true);
    if (e.target.closest("[data-manual-off]")) manual(false);
  });
  checkout.addEventListener("keydown", (e) => {
    if (e.key !== "Enter" || !["voucher", "cari"].includes(e.target.name) || e.target.type === "checkbox") return;
    e.preventDefault();
    if (e.target.name === "voucher") requote();
  });
  function choosing(on) {
    $("[data-place-chosen]").hidden = on;
    $("[data-place-search]").hidden = !on;
    $("#place-out").replaceChildren();
  }
  function manual(on) {
    f.manual.value = on ? "1" : "";
    $("[data-manual]").hidden = !on;
    $("[data-place-box]").hidden = on;
    if (on) f.district.focus();
    requote();
  }
}

// A second tap on a slow connection does nothing. The server also checks the idempotency key.
for (const form of $$("[data-once]")) {
  form.addEventListener("submit", (e) => {
    if (form.dataset.sent) return e.preventDefault();
    form.dataset.sent = "1";
    e.submitter?.setAttribute("aria-busy", "true");
  });
}
addEventListener("pageshow", () => {
  for (const form of $$("[data-once]")) { delete form.dataset.sent; $("[aria-busy]", form)?.removeAttribute("aria-busy"); }
});

document.addEventListener("click", async (e) => {
  const button = e.target.closest("[data-copy]");
  if (!button) return;
  try { await navigator.clipboard.writeText(button.dataset.copy); toast(button.dataset.done); } catch { getSelection().selectAllChildren($("b", button.parentElement)); }
});

const until = $("[data-until]");
if (until) {
  const end = Date.parse(until.dataset.until), pad = (n) => String(n).padStart(2, "0");
  const tick = () => {
    const s = Math.floor((end - Date.now()) / 1000);
    until.textContent = s > 0 ? `(${pad(Math.floor(s / 3600))}:${pad(Math.floor(s / 60) % 60)}:${pad(s % 60)})` : until.dataset.over;
    if (s > 0) setTimeout(tick, 1000);
  };
  tick();
}
$("form [aria-invalid='true']")?.focus();
document.addEventListener("input", (e) => {
  if (!e.target.matches("[aria-invalid]")) return;
  e.target.removeAttribute("aria-invalid");
  document.getElementById(e.target.getAttribute("aria-describedby"))?.remove();
});

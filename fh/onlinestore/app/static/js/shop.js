import { startProduct } from "./product.js";

document.documentElement.classList.add("js");
const $ = (s, root = document) => root.querySelector(s);
const toastBox = $("[data-toast]");
let toastTimer;

function toast(text) {
  toastBox.textContent = text;
  toastBox.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toastBox.hidden = true; }, 3200);
}

for (const el of document.querySelectorAll("[data-product]")) startProduct(el);

// Cart drawer
const drawer = $("#cart");
const openCart = () => { if (!drawer.open) drawer.showModal(); };
$("[data-cart-link]")?.addEventListener("click", openCart);
drawer.addEventListener("click", (e) => {
  if (e.target === drawer || e.target.closest("[data-close]")) drawer.close();
});
document.body.addEventListener("cart-open", openCart);
document.body.addEventListener("cart-count", (e) => {
  const badge = $("[data-cart-count]");
  badge.textContent = e.detail.value;
  badge.hidden = !e.detail.value;
});
for (const name of ["htmx:sendError", "htmx:responseError"]) {
  document.body.addEventListener(name, () => toast(document.body.dataset.error));
}

// The clicked photo grows into the product page.
document.addEventListener("click", (e) => {
  const photo = e.target.closest("[data-product-link]")?.querySelector(".card-photo");
  if (photo) photo.style.viewTransitionName = "product-photo";
});
$(".product .viewer")?.style.setProperty("view-transition-name", "product-photo");
addEventListener("pageshow", (e) => {
  if (e.persisted) for (const el of document.querySelectorAll(".card-photo")) el.style.viewTransitionName = "";
});

for (const form of document.querySelectorAll("[data-autosubmit]")) {
  form.addEventListener("change", () => form.requestSubmit());
}

// A second tap on a slow connection does nothing. The server also checks the idempotency key.
for (const form of document.querySelectorAll("[data-once]")) {
  form.addEventListener("submit", (e) => {
    if (form.dataset.sent) return e.preventDefault();
    if (e.submitter?.hasAttribute("hx-post")) return;
    form.dataset.sent = "1";
    e.submitter?.setAttribute("aria-busy", "true");
  });
}
addEventListener("pageshow", () => {
  for (const form of document.querySelectorAll("[data-once]")) {
    delete form.dataset.sent;
    form.querySelector("[aria-busy]")?.removeAttribute("aria-busy");
  }
});

document.addEventListener("click", async (e) => {
  const button = e.target.closest("[data-copy]");
  if (!button) return;
  try {
    await navigator.clipboard.writeText(button.dataset.copy);
    toast(button.dataset.done);
  } catch {
    getSelection().selectAllChildren(button.parentElement.querySelector("b"));
  }
});

const until = $("[data-until]");
if (until) {
  const end = Date.parse(until.dataset.until);
  const pad = (n) => String(n).padStart(2, "0");
  const tick = () => {
    const s = Math.floor((end - Date.now()) / 1000);
    until.textContent = s > 0 ? `(${pad(Math.floor(s / 3600))}:${pad(Math.floor(s / 60) % 60)}:${pad(s % 60)})` : until.dataset.over;
    if (s > 0) setTimeout(tick, 1000);
  };
  tick();
}

$("[aria-invalid='true']")?.focus();
document.addEventListener("input", (e) => {
  if (!e.target.matches("[aria-invalid]")) return;
  e.target.removeAttribute("aria-invalid");
  document.getElementById(e.target.getAttribute("aria-describedby"))?.remove();
});

import { api, confirmWithPasskey, login, problem, register, supported } from "./passkey.js";

const $ = (s, root = document) => root.querySelector(s);
const $$ = (s, root = document) => [...root.querySelectorAll(s)];
const base = document.body.dataset.admin;
const rupiah = (n) => `Rp${Math.round(n).toLocaleString("id-ID")}`;
const digits = (v) => Number(String(v).replace(/\D/g, "")) || 0;

// Feedback
const toastBox = $("[data-toast]");
let toastTimer;
export function toast(text) {
  if (!text) return;
  toastBox.textContent = text;
  // A modal dialog covers everything outside it, so the message moves into the open one.
  ($$("dialog[open]").at(-1) ?? document.body).append(toastBox);
  toastBox.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toastBox.hidden = true; }, 3600);
}
if (toastBox.dataset.now) {
  toast(toastBox.dataset.now);
  history.replaceState(null, "", location.pathname + location.hash);
}
document.body.addEventListener("toast", (e) => toast(e.detail.value));
for (const n of ["htmx:sendError", "htmx:responseError"]) document.body.addEventListener(n, () => toast(document.body.dataset.offline));

// A slow link should still show that the tap was received.
const progress = $("[data-progress]");
addEventListener("beforeunload", () => { progress.hidden = false; });
addEventListener("pageshow", () => { progress.hidden = true; });

// Dialogs
function openDialog(d) {
  d.showModal();
  $("[autofocus]", d)?.focus();
}
document.addEventListener("click", (e) => {
  const opener = e.target.closest("[data-dialog]");
  if (opener) return openDialog($(`#${opener.dataset.dialog}`));
  const d = e.target.closest("dialog");
  if (d && (e.target === d || e.target.closest("[data-close], [data-no]"))) d.close();
});

function ask(text, action, danger) {
  const d = $("#ask"), yes = $("[data-yes]", d);
  $("#ask-text").textContent = text;
  yes.textContent = action;
  yes.classList.toggle("danger", danger);
  d.showModal();
  return new Promise((done) => {
    let ok = false;
    yes.onclick = () => { ok = true; d.close(); };
    d.addEventListener("close", () => done(ok), { once: true });
  });
}

// Proof of identity before money or security changes. The server checks it too.
async function identity(forPasskey = false) {
  const state = await (await fetch(`${base}/confirm?for_passkey=${forPasskey}`)).json();
  if (state.fresh) return true;
  const d = $("#identity"), key = $("[data-identity-passkey]", d), fold = $("[data-identity-password]", d), out = $("[data-identity-error]", d);
  key.hidden = !(state.passkey && supported);
  fold.open = key.hidden;
  out.textContent = "";
  d.showModal();
  return new Promise((done) => {
    let ok = false;
    const attempt = async (run) => {
      out.textContent = "";
      try { await run(); ok = true; d.close(); } catch (e) { out.textContent = problem(e); }
    };
    key.onclick = () => attempt(confirmWithPasskey);
    $("form", d).onsubmit = (e) => { e.preventDefault(); attempt(() => api("/confirm/password", new FormData(e.target))); };
    d.addEventListener("close", () => { $("form", d).reset(); done(ok); }, { once: true });
  });
}

document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-confirm]");
  if (!b || b.dataset.sure) return;
  e.preventDefault();
  e.stopImmediatePropagation();
  if (!(await ask(b.dataset.confirm, b.textContent.trim() || b.getAttribute("aria-label"), b.classList.contains("danger")))) return;
  b.dataset.sure = "1";
  b.click();
  delete b.dataset.sure;
}, true);

document.addEventListener("submit", async (e) => {
  const form = e.target;
  if (!form.matches("[data-sensitive]") || form.dataset.sure) return;
  e.preventDefault();
  e.stopImmediatePropagation();
  try {
    if (!(await identity())) return;
  } catch { return toast(document.body.dataset.offline); }
  form.dataset.sure = "1";
  form.requestSubmit();
}, true);

// Passkeys
for (const box of $$("[data-passkey-add]")) {
  const kept = box.dataset.dismiss && localStorage.getItem(box.dataset.dismiss);
  if (!supported || kept) { $("[data-no-passkey]")?.toggleAttribute("hidden", supported); continue; }
  box.hidden = false;
  const button = $("button:not([data-later])", box), out = $(".field-error", box);
  $("[data-later]", box)?.addEventListener("click", () => { localStorage.setItem(box.dataset.dismiss, "1"); box.remove(); });
  button.addEventListener("click", async () => {
    out.textContent = "";
    button.setAttribute("aria-busy", "true");
    try {
      if ($("#identity") && !(await identity(true))) return;
      await register();
      location.href = box.dataset.then ?? `${base}/security?saved`;
    } catch (e) { out.textContent = problem(e); } finally { button.removeAttribute("aria-busy"); }
  });
}
const loginBox = $("[data-passkey-login]");
if (loginBox) {
  const fold = $("[data-password-login]");
  if (!supported) fold.open = true;
  else {
    loginBox.hidden = false;
    let waiting = new AbortController();
    // Offers the passkey inside the email field's own suggestions.
    PublicKeyCredential.isConditionalMediationAvailable?.().then((yes) => yes && login({ mediation: "conditional", signal: waiting.signal }).then((r) => { location.href = r.go; })).catch(() => {});
    const button = $("button", loginBox), out = $(".field-error", loginBox);
    button.addEventListener("click", async () => {
      waiting.abort();
      out.textContent = "";
      button.setAttribute("aria-busy", "true");
      try { location.href = (await login()).go; } catch (e) { out.textContent = problem(e); button.removeAttribute("aria-busy"); }
    });
  }
}

// Order side panel. Links stay links: with a modifier key they open the full page.
const panel = $("#panel");
function openPanel(href) {
  $("#panel-body").replaceChildren($("#panel-wait").content.cloneNode(true));
  if (!panel.open) panel.showModal();
  panel.scrollTop = 0;
  $("#find")?.close();
  htmx.ajax("GET", href, { target: "#panel-body", swap: "innerHTML" });
}
document.addEventListener("click", (e) => {
  if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
  const link = e.target.closest("a[data-panel]") ?? (e.target.closest("a, button, input") ? null : e.target.closest("[data-row]")?.querySelector("a[data-panel]"));
  if (!link) return;
  e.preventDefault();
  openPanel(link.href);
});

// Quick find
const find = $("#find");
if (find) {
  const input = $("input", find), menu = $("#find-out").innerHTML;
  const items = () => $$(".find-item", find);
  const mark = (i) => items().forEach((x, k) => { x.classList.toggle("on", k === i); if (k === i) x.scrollIntoView({ block: "nearest" }); });
  let at = 0;
  const open = () => { if (find.open) return; input.value = ""; $("#find-out").innerHTML = menu; find.showModal(); input.focus(); mark((at = 0)); };
  for (const b of $$("[data-find-open]")) b.addEventListener("click", open);
  addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); open(); }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s" && $(".dirty")) { e.preventDefault(); $(".dirty").requestSubmit(); }
  });
  input.addEventListener("keydown", (e) => {
    const n = items().length;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); mark((at = (at + (e.key === "ArrowDown" ? 1 : n - 1)) % Math.max(1, n))); }
    if (e.key === "Enter") { e.preventDefault(); items()[at]?.click(); }
  });
  $("#find-out").addEventListener("htmx:afterSwap", () => mark((at = 0)));
}

// Sales chart: pointer or arrow keys read one day at a time.
function readBar(chart, bars, i) {
  bars.forEach((b, k) => b.classList.toggle("on", k === i));
  const tip = $("[data-tip]", chart), b = bars[i];
  tip.hidden = !b;
  if (!b) return;
  $("b", tip).textContent = b.dataset.total;
  $("span", tip).textContent = `${b.dataset.date}, ${b.dataset.n}`;
  const box = chart.getBoundingClientRect(), r = $(".hit", b).getBoundingClientRect();
  tip.style.left = `${Math.max(0, Math.min(box.width - tip.offsetWidth, r.left - box.left + r.width / 2 - tip.offsetWidth / 2))}px`;
  chart.dataset.at = i;
}
document.addEventListener("pointermove", (e) => {
  const chart = e.target.closest?.("[data-chart]");
  if (!chart) return;
  const bars = $$("[data-bar]", chart), bar = e.target.closest("[data-bar]");
  if (bar) readBar(chart, bars, bars.indexOf(bar));
});
document.addEventListener("pointerout", (e) => {
  const chart = e.target.closest?.("[data-chart]");
  if (chart && !chart.contains(e.relatedTarget)) readBar(chart, $$("[data-bar]", chart), -1);
});
document.addEventListener("focusout", (e) => { if (e.target.matches("[data-chart]")) readBar(e.target, $$("[data-bar]", e.target), -1); });
document.addEventListener("keydown", (e) => {
  if (!e.target.matches("[data-chart]") || !["ArrowLeft", "ArrowRight"].includes(e.key)) return;
  e.preventDefault();
  const bars = $$("[data-bar]", e.target), now = Number(e.target.dataset.at ?? bars.length);
  readBar(e.target, bars, Math.max(0, Math.min(bars.length - 1, (now < 0 ? bars.length : now) + (e.key === "ArrowRight" ? 1 : -1))));
});

// Small shared behaviour
document.addEventListener("click", async (e) => {
  const copy = e.target.closest("[data-copy]");
  if (copy) {
    try { await navigator.clipboard.writeText(copy.dataset.copy); toast("Tersalin"); } catch { toast(copy.dataset.copy); }
  }
  const fill = e.target.closest("[data-fill]");
  if (fill) {
    const field = fill.closest("form").elements[fill.dataset.fill];
    field.value = fill.dataset.value;
    (fill.dataset.fill === "courier" ? fill.closest("form").elements.tracking : field).focus();
  }
});
document.addEventListener("change", (e) => e.target.closest("[data-submit-on-change]")?.requestSubmit());

function choose(group, run) {
  group?.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    for (const x of $$("button", group)) x.setAttribute("aria-pressed", String(x === b));
    run(b.value);
  });
}

// Client-side filters
for (const group of new Set([...$$("[data-filter]")].map((x) => x.dataset.filter))) {
  const list = $(group), field = $(`[data-filter="${group}"]`);
  let state = "";
  const run = () => {
    const words = field.value.toLowerCase().split(/\s+/);
    let n = 0;
    for (const li of list.children) {
      li.hidden = !words.every((w) => li.dataset.text.includes(w)) || (state && !li.dataset.state.split(" ").includes(state));
      n += !li.hidden;
    }
    $("[data-filter-none]").hidden = n > 0;
  };
  field.addEventListener("input", run);
  choose($(`[data-filter-state="${group}"]`), (v) => { state = v; run(); });
}

// Unsaved changes
for (const form of $$("[data-dirty]")) {
  const snap = () => JSON.stringify([...new FormData(form)].filter(([k]) => k !== "_csrf"));
  const first = snap();
  const check = () => form.classList.toggle("dirty", snap() !== first);
  const later = () => setTimeout(check);
  form.addEventListener("input", later);
  form.addEventListener("reset", () => setTimeout(() => { if (form.dataset.draft) localStorage.removeItem(`draft:${form.dataset.draft}`); form.dispatchEvent(new CustomEvent("restored")); check(); }));
  for (const el of form.elements) if (!form.contains(el)) el.addEventListener("input", later);
  form.addEventListener("submit", () => { form.dataset.leaving = "1"; });
  addEventListener("beforeunload", (e) => { if (form.classList.contains("dirty") && !form.dataset.leaving) e.preventDefault(); });
  form.addEventListener("recheck", check);
}

// Product: drafts, languages, live card, fill a column
const details = $("[data-draft]");
if (details) {
  const key = `draft:${details.dataset.draft}`;
  if (toastBox.dataset.now) localStorage.removeItem(key);
  const kept = JSON.parse(localStorage.getItem(key) ?? "null");
  const mirror = () => {
    $("[data-mirror-to=name]").textContent = details.elements.name_id.value;
    const prices = $$("[data-column=price]").map((x) => digits(x.value)).filter(Boolean);
    if (prices.length) $("[data-mirror-to=price]").textContent = rupiah(Math.min(...prices));
  };
  if (kept) {
    for (const [name, value] of Object.entries(kept)) if (details.elements[name]) details.elements[name].value = value;
    $("[data-draft-note]").hidden = false;
    mirror();
    details.dispatchEvent(new CustomEvent("recheck"));
  }
  details.addEventListener("input", (e) => {
    const column = e.target.dataset.fillColumn;
    if (column) for (const x of $$(`[data-column=${column}]`)) x.value = e.target.value;
    mirror();
    localStorage.setItem(key, JSON.stringify(Object.fromEntries([...new FormData(details)].filter(([k]) => !["_csrf", "featured"].includes(k)))));
  });
  details.addEventListener("restored", () => { mirror(); $("[data-draft-note]").hidden = true; });
  const show = (lang) => { for (const x of $$("[data-lang]")) x.hidden = x.dataset.lang !== lang; };
  show("id");
  choose($("[data-langs]"), show);
}

// Stock grid
const stock = $("[data-stock]");
if (stock) {
  const save = $("[data-stock-save]"), sum = $("[data-stock-sum]");
  const check = () => {
    let changed = 0, net = 0;
    for (const input of $$("[data-was]", stock)) {
      const d = digits(input.value) - Number(input.dataset.was);
      input.parentElement.classList.toggle("changed", d !== 0);
      input.parentElement.classList.toggle("zero", digits(input.value) === 0);
      changed += d !== 0;
      net += d;
    }
    save.classList.toggle("on", changed > 0);
    sum.textContent = `${changed} varian berubah, ${net >= 0 ? "+" : ""}${net}`;
    stock.dataset.changed = changed || "";
  };
  stock.addEventListener("click", (e) => {
    const b = e.target.closest("[data-step] button");
    if (!b) return;
    const input = $("input", b.parentElement);
    input.value = Math.max(Number(input.dataset.min), digits(input.value) + Number(b.value));
    check();
  });
  stock.addEventListener("input", check);
  stock.addEventListener("focusin", (e) => { if (e.target.matches("[data-was]")) e.target.select(); });
  stock.addEventListener("keydown", (e) => {
    if (!e.target.matches("[data-was]") || !["ArrowUp", "ArrowDown"].includes(e.key)) return;
    e.preventDefault();
    e.target.value = Math.max(Number(e.target.dataset.min), digits(e.target.value) + (e.key === "ArrowUp" ? 1 : -1));
    check();
  });
  stock.addEventListener("submit", () => { stock.dataset.changed = ""; });
  addEventListener("beforeunload", (e) => { if (stock.dataset.changed) e.preventDefault(); });
  check();
}

// Photo order: drag on a computer, the star button anywhere
for (const list of $$("[data-sort]")) {
  let moving = null;
  const send = async () => {
    const body = new FormData();
    body.append("ids", $$("[data-id]", list).map((x) => x.dataset.id).join(","));
    try { await api(list.dataset.sort.replace(base, ""), body); toast("Urutan foto tersimpan"); } catch (e) { toast(problem(e)); }
  };
  list.addEventListener("dragstart", (e) => { moving = e.target.closest("[data-id]"); moving?.classList.add("drag"); e.dataTransfer.effectAllowed = "move"; });
  list.addEventListener("dragover", (e) => {
    const over = e.target.closest("[data-id]");
    if (!moving) return;
    e.preventDefault();
    if (!over || over === moving) return;
    const r = over.getBoundingClientRect();
    over[e.clientX > r.left + r.width / 2 ? "after" : "before"](moving);
  });
  list.addEventListener("dragend", () => { if (!moving) return; moving.classList.remove("drag"); moving = null; send(); });
  list.addEventListener("click", (e) => {
    const li = e.target.closest("[data-first]")?.closest("li");
    if (li && li !== list.firstElementChild) { list.prepend(li); send(); }
  });
}

// Uploads: shrink in the browser, send one at a time, retry when the connection drops.
async function shrink(file) {
  if (!file.type.startsWith("image/")) return file;
  const img = await createImageBitmap(file);
  const k = Math.min(1, 2000 / Math.max(img.width, img.height));
  if (k === 1 && file.size < 1_500_000) return file;
  const c = Object.assign(document.createElement("canvas"), { width: Math.round(img.width * k), height: Math.round(img.height * k) });
  c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
  return new Promise((done) => c.toBlob((b) => done(b ?? file), "image/webp", 0.88));
}
async function send(url, fields, file) {
  const body = new FormData();
  for (const [k, v] of Object.entries(fields)) body.append(k, v);
  try { body.append("file", await shrink(file), file.name); } catch { return "File ini tidak bisa dibaca sebagai foto."; }
  for (let attempt = 0; ; attempt++) {
    try {
      const r = await fetch(url, { method: "POST", body, headers: { "X-CSRF-Token": document.body.dataset.csrf } });
      if (r.ok) return "";
      return r.status === 422 ? await r.text() : `HTTP ${r.status}`;
    } catch {
      if (attempt === 4) return document.body.dataset.offline;
      await new Promise((done) => setTimeout(done, 1000 * 2 ** attempt));
    }
  }
}
const up = $("[data-upload]");
if (up) {
  const zone = $("[data-drop]", up), list = $("[data-upload-list]", up), picker = up.elements.file;
  async function take(all) {
    const files = [...all].sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }));
    list.replaceChildren();
    let failed = 0;
    for (const [i, file] of files.entries()) {
      const glb = file.name.toLowerCase().endsWith(".glb");
      const kind = glb ? "model_glb" : up.elements.kind.value;
      const fields = { kind, color: up.elements.color.value, ...(kind === "spin_frame" ? { position: i } : {}) };
      const li = list.appendChild(document.createElement("li"));
      const run = async () => {
        li.className = "";
        li.textContent = `Mengunggah ${i + 1} dari ${files.length}: ${file.name}`;
        const wrong = await send(up.dataset.upload, fields, file);
        li.className = wrong ? "bad" : "";
        li.textContent = wrong ? `${file.name}: ${wrong} ` : `${file.name} tersimpan`;
        if (wrong) li.appendChild(Object.assign(document.createElement("button"), { type: "button", textContent: list.dataset.retry, onclick: run }));
        return wrong;
      };
      if (await run()) failed++;
    }
    picker.value = "";
    if (!failed && files.length) location.href = `${location.pathname}?saved#foto`;
  }
  picker.addEventListener("change", () => take(picker.files));
  for (const n of ["dragenter", "dragover"]) zone.addEventListener(n, (e) => { e.preventDefault(); zone.classList.add("over"); });
  for (const n of ["dragleave", "drop"]) zone.addEventListener(n, () => zone.classList.remove("over"));
  zone.addEventListener("drop", (e) => { e.preventDefault(); take(e.dataTransfer.files); });
}

// Voucher builder: says in words what the code will do.
const voucher = $("[data-voucher]");
if (voucher) {
  const out = $("[data-voucher-text]"), label = $("[data-value-label]").closest(".field").querySelector("span");
  const run = () => {
    const f = voucher.elements, kind = f.kind.value, value = digits(f.value.value), min = digits(f.min_spend.value), max = digits(f.max_discount.value);
    label.textContent = kind === "percent" ? "Potongan (persen)" : "Potongan (rupiah)";
    if (!f.code.value || !value) { out.textContent = out.dataset.idle; return; }
    const spend = Math.max(min, 200000);
    let cut = kind === "percent" ? Math.floor((spend * Math.min(100, value)) / 100) : value;
    if (max) cut = Math.min(cut, max);
    const what = kind === "shipping" ? `ongkirnya berkurang sampai ${rupiah(cut)}` : `jadi ${rupiah(Math.max(0, spend - cut))}, hemat ${rupiah(Math.min(cut, spend))}`;
    out.textContent = `Belanja ${rupiah(spend)} dengan kode ${f.code.value.toUpperCase()} ${what}.`;
  };
  voucher.addEventListener("input", run);
  run();
}

// Shipping simulator
const ship = $("[data-shipping]");
if (ship) {
  const out = $("[data-sim-out]");
  const run = () => {
    const kg = Math.max(1, Math.ceil(digits($("[data-sim=grams]").value) / 1000)), spend = digits($("[data-sim=spend]").value);
    const min = digits(ship.elements.free_min_spend.value), cap = digits(ship.elements.free_max_subsidy.value);
    out.replaceChildren(...$$("[data-zone]").map((x) => {
      const cost = digits(x.value) * kg, off = min && spend >= min ? Math.min(cost, cap || cost) : 0;
      const li = document.createElement("li"), b = document.createElement("b");
      li.append(x.dataset.zone);
      if (off) b.append(Object.assign(document.createElement("s"), { textContent: rupiah(cost) }));
      b.append(cost - off ? rupiah(cost - off) : "Gratis");
      li.append(b);
      return li;
    }));
  };
  ship.addEventListener("input", run);
  ship.addEventListener("restored", run);
  run();
}

// Appearance: live preview and live contrast
const theme = $("[data-theme-form]");
if (theme) {
  const frame = $("[data-preview]"), box = frame.parentElement;
  const light = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)).reduce((s, c, i) => s + c * [0.2126, 0.7152, 0.0722][i], 0);
  const ratio = (a, b) => { const [x, y] = [light(a), light(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
  const paint = () => {
    const f = theme.elements, ink = $("input[name=preset]:checked", theme).dataset.ink, root = frame.contentDocument?.documentElement;
    for (const k of ["primary", "accent", "accent2", "accent3", "bg"]) root?.style.setProperty(`--c-${k}`, f[k].value);
    const on = (c) => Math.max(ratio("#ffffff", c), ratio(ink, c));
    const score = { primary: Math.min(on(f.primary.value), ratio(f.primary.value, f.bg.value)), accent: ratio(ink, f.accent.value), accent2: ratio(ink, f.accent2.value), accent3: ratio(ink, f.accent3.value), bg: ratio(ink, f.bg.value) };
    for (const [k, v] of Object.entries(score)) {
      const o = $(`[data-ratio=${k}]`);
      o.textContent = `${v.toFixed(1).replace(".", ",")} ${v >= 4.5 ? "terbaca" : "kurang"}`;
      o.classList.toggle("bad", v < 4.5);
    }
  };
  theme.addEventListener("input", (e) => {
    if (e.target.name === "preset") for (const k of ["primary", "accent", "accent2", "accent3", "bg"]) theme.elements[k].value = e.target.dataset[k].toLowerCase();
    paint();
  });
  theme.addEventListener("restored", paint);
  frame.addEventListener("load", paint);
  paint();
  let wide = false;
  const fit = () => {
    const k = wide ? box.clientWidth / 1280 : 1;
    Object.assign(frame.style, wide ? { width: "1280px", height: `${box.clientHeight / k}px`, transform: `scale(${k})` } : { width: "", height: "", transform: "" });
  };
  choose($("[data-preview-size]"), (v) => { wide = v === "wide"; box.className = `preview-box ${v}`; fit(); });
  new ResizeObserver(fit).observe(box);
}

// Pages: one at a time
const tabs = $("[data-pages]");
if (tabs) {
  const show = (key) => { for (const x of $$("[data-page]")) x.hidden = x.dataset.page !== key; };
  show($("[aria-pressed=true]", tabs).value);
  choose(tabs, show);
}

// Courier: pick the origin and try a destination from search results
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-pick-place]");
  if (!b) return;
  const box = b.closest("[data-place-field]");
  box.querySelector("input[type=hidden]").value = b.dataset.pickPlace;
  box.querySelector("[data-picked]").textContent = b.dataset.label;
  box.querySelector("[data-place-results]").replaceChildren();
  box.querySelector("input[type=search]").value = "";
  box.closest("form")?.dispatchEvent(new Event("input", { bubbles: true }));
});

const side = document.querySelector("[data-side]");
if (side && matchMedia("(min-width: 60rem)").matches) side.open = true;

document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-confirm]");
  if (b && !confirm(b.dataset.confirm)) e.preventDefault();
});

// Product form: keep unsaved typing in this browser, so a dropped connection loses nothing.
const form = document.querySelector("[data-draft]");
if (form) {
  const key = `draft:${form.dataset.draft}`;
  if (location.search.includes("saved")) localStorage.removeItem(key);
  const kept = JSON.parse(localStorage.getItem(key) ?? "null");
  if (kept) {
    for (const [name, value] of Object.entries(kept)) if (form.elements[name]) form.elements[name].value = value;
    form.querySelector("[data-draft-note]").hidden = false;
  }
  form.addEventListener("input", () => {
    const data = Object.fromEntries([...new FormData(form)].filter(([k]) => k !== "_csrf" && k !== "featured"));
    localStorage.setItem(key, JSON.stringify(data));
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

async function send(url, csrf, fields, file) {
  const body = new FormData();
  for (const [k, v] of Object.entries(fields)) body.append(k, v);
  body.append("file", await shrink(file), file.name);
  for (let attempt = 0; ; attempt++) {
    try {
      const r = await fetch(url, { method: "POST", body, headers: { "X-CSRF-Token": csrf } });
      if (r.ok) return "";
      return r.status === 422 ? await r.text() : `HTTP ${r.status}`;
    } catch (e) {
      if (attempt === 4) return e.message;
      await new Promise((done) => setTimeout(done, 1000 * 2 ** attempt));
    }
  }
}

const up = document.querySelector("[data-upload]");
up?.addEventListener("submit", async (e) => {
  e.preventDefault();
  const list = up.querySelector("[data-upload-list]");
  const button = up.querySelector("button");
  const files = [...up.elements.file.files].sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }));
  const fields = { kind: up.elements.kind.value, color: up.elements.color.value };
  button.disabled = true;
  list.replaceChildren();
  let failed = 0;
  for (const [i, file] of files.entries()) {
    const li = list.appendChild(document.createElement("li"));
    li.textContent = `${i + 1}/${files.length} ${file.name}…`;
    const extra = fields.kind === "spin_frame" ? { position: i } : {};
    const run = async () => {
      const problem = await send(up.dataset.upload, up.dataset.csrf, { ...fields, ...extra }, file);
      li.className = problem ? "bad" : "";
      li.textContent = problem ? `${file.name}: ${problem} ` : `${i + 1}/${files.length} ${file.name}`;
      if (problem) {
        const again = li.appendChild(Object.assign(document.createElement("button"), { type: "button", className: "link", textContent: up.dataset.retry }));
        again.addEventListener("click", run);
      }
      return problem;
    };
    if (await run()) failed++;
  }
  button.disabled = false;
  if (!failed) location.search = "?saved";
});

// Live theme preview inside the phone frame.
const theme = document.querySelector("[data-theme-form]");
if (theme) {
  const frame = document.querySelector("[data-preview]");
  const paint = () => {
    const root = frame.contentDocument?.documentElement;
    for (const k of ["primary", "accent", "bg"]) root?.style.setProperty(`--c-${k}`, theme.elements[k].value);
  };
  theme.addEventListener("input", (e) => {
    if (e.target.name === "preset") for (const k of ["primary", "accent", "bg"]) theme.elements[k].value = e.target.dataset[k].toLowerCase();
    paint();
  });
  frame.addEventListener("load", paint);
}

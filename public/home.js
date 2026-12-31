// One line runs through the page: washing line, family tree, washing line.
// Scroll draws it, and anything pegged to it swings with the scroll.
// The cards come from projects.json; they share as many washing lines as they need.
const $ = (s, el = document) => el.querySelector(s), all = (s, el = document) => [...el.querySelectorAll(s)];
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const ease = (t) => 1 - (1 - t) ** 3;
const still = calm.matches;
if (!still) document.documentElement.classList.add("js");

const yard = $("[data-yard]"), rope = $("[data-rope]"), cards = all("[data-hang]"), spare = $("[data-spare]");
const plain = all("[data-line]").map((el) => ({ el, rope: $(".rope path", el), shot: $("[data-shot]", el) }));
const washing = $("[data-washing]"), rope2 = $("[data-rope2]"), photos = all("[data-photo]");
const tree = $("[data-tree]"), kin = $("[data-scene=kinroot]"), shop = $("[data-scene=klype]");
const steps = all("[data-at]", tree).map((el) => {
  const [from, to] = el.dataset.at.split(" ").map(Number);
  if (el.tagName === "path" && !still) { el.setAttribute("pathLength", 1); el.style.strokeDasharray = "1 1"; }
  return { el, from, to, inner: el.firstElementChild };
});
// The later scenes share one set of moves, each driven by how far its section has scrolled.
const drawn = all("[data-draw]").map((el) => {
  const parts = all("[data-at]", el).map((part) => {
    const [from, to] = part.dataset.at.split(" ").map(Number);
    if (part.tagName === "path" && !still) { part.setAttribute("pathLength", 1); part.style.strokeDasharray = "1 1"; }
    return { el: part, from, to, inner: part.firstElementChild };
  });
  return { el, parts, pan: $("[data-pan]", el), walk: $("[data-walk]", el), turn: $("[data-turn]", el), live: $("[data-live]", el), wipe: $("[data-wipe]", el), was: -1 };
});
const swing = new Map([...cards, spare, ...photos, ...plain.map((p) => p.shot)].map((el, i) => [el, { a: 0, v: 0, k: 46 + (i % 3) * 9 }]));
let ropes = [rope], spots = [], perRow = 2, rowHeight = 0;
let w = 0, vh = 0, tx = 0, top1 = 40, sag1 = 60, top2 = 40, sag2 = 60, born = performance.now(), last = born, lastY = scrollY, wind = 0, awake = false;

// Height of a sagging line at x (0 to 1).
const dip = (t, sag) => 4 * sag * t * (1 - t);
const line = (top, sag) => `M0 ${top}Q${w / 2} ${top + sag * 2} ${w} ${top}`;

// Where each card hangs: two on a phone line, up to six on a wide line, plus a spare peg if there is room.
function arrange() {
  const narrow = w <= 820, n = cards.length;
  perRow = narrow ? 2 : n < 5 ? 4 : w < 1100 ? 3 : 6;
  const rows = Math.ceil(n / perRow), room = n < rows * perRow, wide = rows > 1 ? perRow : n + (room ? 1 : 0);
  if (!narrow) yard.style.setProperty("--cw", n < 3 ? "25vw" : `${88 / wide}vw`); else yard.style.removeProperty("--cw");
  const at = (i) => narrow ? w * [0.26, 0.74][i % 2] : n < 3 ? [tx, w * 0.7, w * 0.93][i] : (w * ((i % perRow) + 0.5)) / wide;
  spots = [...cards, spare].map((_, i) => ({ x: at(i), row: Math.floor(i / perRow) }));
  spare.hidden = !room;
  rowHeight = cards[0].offsetHeight + sag1 + 64;
  while (ropes.length < rows) { const more = rope.cloneNode(); rope.parentElement.append(more); ropes.push(more); }
  ropes.forEach((r, i) => r.setAttribute("d", i < rows ? line(top1 + i * rowHeight, sag1) : ""));
  yard.style.minHeight = top1 + rows * rowHeight - 24 + "px";
  return rows;
}
function measure() {
  w = document.documentElement.clientWidth; vh = innerHeight;
  const box = tree.getBoundingClientRect(), scale = Math.min(box.width / 600, box.height / 560);
  tx = box.left + box.width / 2;
  document.documentElement.style.setProperty("--tx", tx + "px");
  const stick = tree.parentElement.getBoundingClientRect(), gap = (box.height - 560 * scale) / 2;
  $(".kinroot .over").style.height = box.top - stick.top + gap + 1 + "px";
  $("[data-under]").style.height = stick.bottom - box.bottom + gap + 1 + "px";
  sag1 = clamp(w * 0.05, 22, 70); sag2 = clamp(w * 0.06, 26, 84);
  rope2.setAttribute("d", line(top2, sag2));
  const y = top1 + (arrange() - 1) * rowHeight + dip(tx / w, sag1);
  $("[data-thread=hero]").style.height = yard.clientHeight - y + "px";
  $("[data-to-rope]").style.height = washing.offsetTop + top2 + dip(tx / w, sag2) + "px";
  for (const s of drawn) s.was = -1;
  draw(performance.now());
}
const progress = (el) => { const r = el.getBoundingClientRect(); return clamp(-r.top / Math.max(1, r.height - vh)); };

function hang(el, x, top, sag, lift = 0) {
  const t = clamp(x / w), slope = Math.atan((4 * sag * (1 - 2 * t)) / w);
  el.style.transform = `translate(${x - el.offsetWidth / 2}px, ${top + dip(t, sag) + lift}px) rotate(${swing.get(el).a + slope * 14}deg)`;
}
function step({ el, from, to, inner }, p) {
  const t = clamp((p - from) / (to - from));
  if (inner) { el.style.opacity = t; inner.style.transform = `scale(${0.7 + 0.3 * ease(t)})`; }
  else if (!still) el.style.strokeDashoffset = 1 - t;
}
function scene(s) {
  const p = still ? 1 : progress(s.el);
  if (p === s.was) return;
  s.was = p;
  for (const part of s.parts) step(part, p);
  if (s.pan) s.pan.style.transform = `translateX(${(w - s.pan.getBoundingClientRect().width) * p}px)`;
  if (s.walk) { const [from, to] = s.walk.dataset.walk.split(" ").map(Number); s.walk.setAttribute("transform", `translate(${from + (to - from) * p} ${still ? 0 : -Math.abs(Math.sin(p * 90)) * 3})`); }
  if (s.turn) { const [from, to, deg] = s.turn.dataset.turn.split(" ").map(Number); s.turn.style.transform = `rotate(${deg * (1 - clamp((p - from) / (to - from)))}deg)`; }
  if (s.live) s.live.classList.toggle("live", p >= Number(s.live.dataset.live));
  if (s.wipe && !still) {
    // Two passes with a rest between them, so each template can be looked at.
    const pages = all("img", s.wipe), first = clamp((p - 0.08) / 0.34), second = clamp((p - 0.56) / 0.34);
    pages[1].style.clipPath = `inset(0 ${100 - first * 100}% 0 0)`;
    pages[2].style.clipPath = `inset(0 ${100 - second * 100}% 0 0)`;
    s.wipe.lastElementChild.style.left = (p < 0.5 ? first : second) * 100 + "%";
  }
}
function draw(now) {
  // Washing line in the hero; the cards arrive once, then hang.
  const age = still ? 9 : (now - born) / 1000;
  if (!still) ropes.forEach((r) => { r.style.strokeDasharray = "1 1"; r.style.strokeDashoffset = 1 - ease(clamp(age / 0.9)); });
  [...cards, spare].forEach((el, i) => {
    const drop = ease(clamp((age - 0.35 - (i % perRow) * 0.14) / 0.6)), { x, row } = spots[i];
    hang(el, x, top1 + row * rowHeight, sag1, (1 - drop) * -vh * 0.7);
  });
  // A plain project's picture slides in along its own line.
  for (const { el, rope: own, shot } of plain) {
    const top = el.getBoundingClientRect().top, seen = still ? 1 : ease(clamp((1 - top / vh) / 0.9)), rest = w <= 820 ? 0.5 : 0.71;
    own.setAttribute("d", line(top2, sag2));
    hang(shot, w * (rest + (1 - seen) * 0.6), top2, sag2);
  }
  // The tree grows from the line above it.
  const grown = still ? 1 : clamp(progress(kin) * 1.12 + clamp(1 - kin.getBoundingClientRect().top / vh) * 0.12 - 0.12);
  for (const s of steps) {
    step(s, grown);
  }
  for (const s of drawn) scene(s);
  $("[data-under]").style.transform = still ? "" : `scaleY(${clamp((grown - 0.95) / 0.05)})`;
  // The second washing line is pulled along by the scroll.
  const size = photos[0].offsetWidth, space = size * 1.16, run = space * (photos.length - 1);
  const p = still ? 0 : progress(shop), start = still ? size * 0.7 : w * 0.62, end = w - size * 0.8 - run;
  photos.forEach((el, i) => hang(el, start + (end - start) * p + i * space, top2, sag2));
}
function frame(now) {
  const dt = Math.min(0.032, (now - last) / 1000); last = now;
  const moved = scrollY - lastY; lastY = scrollY;
  wind += (clamp(moved, -60, 60) - wind) * 0.2;
  let energy = Math.abs(wind) + Math.abs(moved);
  for (const s of swing.values()) {
    s.v += (-s.k * s.a - 2.6 * s.v - wind * 9) * dt; s.a = clamp(s.a + s.v * dt, -16, 16);
    energy += Math.abs(s.a) + Math.abs(s.v) * 0.2;
  }
  draw(now);
  // Nothing runs once everything hangs still.
  if (energy > 0.12 || now - born < 2000) requestAnimationFrame(frame);
  else awake = false;
}
function wake() { if (!awake && !still) { awake = true; last = performance.now(); requestAnimationFrame(frame); } }

for (const [el, s] of swing) {
  let px = null;
  el.addEventListener("pointermove", (e) => { if (e.pointerType !== "mouse") return; if (px !== null) s.v -= clamp(e.clientX - px, -14, 14) * 2.4; px = e.clientX; wake(); });
  el.addEventListener("pointerleave", () => (px = null));
}
addEventListener("scroll", wake, { passive: true });
addEventListener("resize", measure);
new ResizeObserver(measure).observe(document.body);
document.fonts?.ready.then(measure);
measure();
if (!still) { cards.forEach((el, i) => (swing.get(el).v = i ? -70 : 70)); wake(); }

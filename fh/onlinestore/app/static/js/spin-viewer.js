/**
 * Turntable driven by a measuring tape. Shows the photo first, then a live 3D garment or a
 * sequence of photo frames, whichever the product has. Loads those only when they are needed.
 */
const START = -24; // the angle the front photo was taken at
const PX_PER_DEGREE = 2;
const LAP = 360 * PX_PER_DEGREE;
const calm = matchMedia("(prefers-reduced-motion: reduce)");

export function startViewer(root, color, onView) {
  const frame = root.querySelector("[data-frame]");
  const img = frame.querySelector("img");
  const canvas = frame.querySelector("canvas");
  const tape = root.querySelector("[data-tape]");
  const strip = tape?.querySelector(".tape-strip");
  const backdrop = root.querySelector(".backdrop rect");
  let engine = null, loading = null;
  let view = tape ? "turn" : 0;
  let angle = START, speed = 0, raf = 0, drag = null, touched = false;

  function draw() {
    if (strip) {
      const x = angle * PX_PER_DEGREE;
      strip.style.transform = `translateX(${Math.round(x / LAP) * LAP - x}px)`; // always within half a lap
    }
    const shown = Math.round(((angle % 360) + 360) % 360) % 360;
    tape?.setAttribute("aria-valuenow", shown);
    tape?.setAttribute("aria-valuetext", `${shown}°`);
    if (view === "turn") engine?.draw(angle);
  }

  function glide() {
    cancelAnimationFrame(raf);
    let last = performance.now();
    const step = (t) => {
      const dt = Math.min(50, t - last);
      last = t;
      angle += speed * dt;
      speed *= Math.exp(-dt / 260);
      draw();
      if (Math.abs(speed) > 0.004) raf = requestAnimationFrame(step);
    };
    if (!calm.matches) raf = requestAnimationFrame(step);
  }

  function turnBy(degrees, ms) {
    cancelAnimationFrame(raf);
    if (calm.matches || !ms) {
      angle += degrees;
      return draw();
    }
    const from = angle, t0 = performance.now();
    const step = (t) => {
      const k = Math.min(1, Math.max(0, (t - t0) / ms));
      angle = from + degrees * (k < 0.5 ? 2 * k * k : 1 - (2 - 2 * k) ** 2 / 2);
      draw();
      if (k < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
  }

  async function modelEngine(model) {
    const { createViewer } = await import("./viewer3d.js");
    canvas.hidden = false;
    canvas.style.visibility = "hidden";
    const v = await createViewer(canvas, model.src, model.look);
    new ResizeObserver(() => { v.resize(); v.render(); }).observe(canvas);
    return {
      src: model.src,
      draw(a) { v.angle = a; v.render(); },
      show(on) { canvas.hidden = !on; canvas.style.visibility = ""; img.style.visibility = on ? "hidden" : ""; if (on) v.resize(); },
      recolor(c) { v.setLook(c.model.look); },
    };
  }

  async function frameEngine(urls) {
    const load = (list) => Promise.all(list.map((u) => { const i = new Image(); i.src = u; return i.decode().then(() => i); }));
    let frames = await load(urls);
    return {
      draw(a) { img.srcset = ""; img.src = frames[Math.round((((a - START) % 360) + 360) / 360 * frames.length) % frames.length].src; },
      show() {},
      async recolor(c) { frames = await load(c.frames); },
    };
  }

  function load() {
    if (!tape) return Promise.resolve();
    loading ??= (color.model ? modelEngine(color.model) : frameEngine(color.frames)).then((e) => {
      engine = e;
      root.classList.add("can-turn");
      engine.recolor(color);
      if (view === "turn") { engine.draw(angle); engine.show(true); } else engine.show(false);
      if (!touched && view === "turn") turnBy(30, 900);
    }).catch(() => {
      // No WebGL or a dropped connection: the photo stays and the next touch tries again.
      canvas.hidden = true;
      loading = null;
    });
    return loading;
  }

  function showPhoto(i) {
    view = i;
    const p = color.photos[i];
    engine?.show(false);
    img.style.visibility = "";
    [img.srcset, img.src, img.alt] = [p.srcset, p.src, p.alt];
    onView?.(i);
  }

  function showTurn() {
    view = "turn";
    touched = true;
    onView?.("turn");
    if (engine) { engine.draw(angle); engine.show(true); } else {
      const p = color.photos[0];
      [img.srcset, img.src, img.alt] = [p.srcset, p.src, p.alt];
      load();
    }
  }

  function down(e) {
    if (!tape || e.button > 0) return;
    touched = true;
    if (view !== "turn") showTurn();
    load();
    cancelAnimationFrame(raf);
    // The cloth follows the finger, the tape slides one to one under it.
    drag = { x: e.clientX, t: e.timeStamp, sign: e.currentTarget === tape ? -1 : 1 };
    speed = 0;
    e.currentTarget.setPointerCapture(e.pointerId);
    root.classList.add("turning");
  }

  function move(e) {
    if (!drag) return;
    const d = ((e.clientX - drag.x) * drag.sign) / PX_PER_DEGREE;
    const dt = Math.max(1, e.timeStamp - drag.t);
    angle += d;
    speed = 0.7 * (d / dt) + 0.3 * speed;
    drag.x = e.clientX;
    drag.t = e.timeStamp;
    draw();
  }

  function up(e) {
    if (!drag) return;
    if (e.timeStamp - drag.t > 80) speed = 0;
    drag = null;
    root.classList.remove("turning");
    glide();
  }

  if (tape) {
    for (const el of [frame, tape]) {
      el.addEventListener("pointerdown", down);
      el.addEventListener("pointermove", move);
      el.addEventListener("pointerup", up);
      el.addEventListener("pointercancel", up);
    }
    img.addEventListener("dragstart", (e) => e.preventDefault());
    tape.addEventListener("focus", load);
    tape.addEventListener("keydown", (e) => {
      const steps = { ArrowRight: 10, ArrowUp: 10, ArrowLeft: -10, ArrowDown: -10, PageUp: 90, PageDown: -90 };
      if (!(e.key in steps) && e.key !== "Home") return;
      e.preventDefault();
      touched = true;
      if (view !== "turn") showTurn();
      turnBy(e.key === "Home" ? -(((angle % 360) + 540) % 360 - 180) : steps[e.key], 160);
    });
    draw();
    // Wait for a quiet moment, and never spend data on it when the visitor asked to save data.
    const idle = window.requestIdleCallback ?? ((f) => setTimeout(f, 600));
    const slow = navigator.connection?.saveData || /2g/.test(navigator.connection?.effectiveType ?? "");
    if (!slow) {
      const ready = () => idle(() => load(), { timeout: 3000 });
      if (document.readyState === "complete") ready();
      else addEventListener("load", ready, { once: true });
    }
  }

  return {
    showPhoto,
    showTurn,
    async setColor(next) {
      color = next;
      backdrop.setAttribute("fill", next.backdrop);
      const p = next.photos[view === "turn" ? 0 : view] ?? next.photos[0];
      if (p) [img.srcset, img.src, img.alt] = [p.srcset, p.src, p.alt];
      if (!engine) return;
      await engine.recolor(next);
      if (view === "turn") engine.draw(angle);
    },
  };
}

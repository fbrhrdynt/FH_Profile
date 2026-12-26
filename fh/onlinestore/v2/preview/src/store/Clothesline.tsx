// The home page washing line. Each garment swings from its pegs: in the breeze, when the
// page scrolls, and when a shopper brushes or pulls it. Tapping one opens the product.

import { useEffect, useRef } from "react";
import { CROPS, Peg, ProductArt } from "../art";
import { priceOf } from "../data";
import { unitPrice } from "../domain";
import { tapColor, useMotion } from "../motion";
import { useStore } from "../store";
import { useI18n } from "../ui";

// What hangs on the line, left to right. Phones show the first three.
const LINE = [
  { slug: "gaun-lilit-rayon", color: "rust" },
  { slug: "kemeja-linen-tarum", color: "natural" },
  { slug: "kaus-garis-longgar", color: "stripe" },
  { slug: "rok-midi-rayon", color: "soga" },
  { slug: "topi-bucket", color: "khaki" },
];

interface Garment {
  el: HTMLElement;
  angle: number;
  speed: number;
  held: boolean;
}

/** Each garment is a damped pendulum. Only transforms change, and only while the line is on screen. */
function useSwing(root: { current: HTMLElement | null }, on: boolean, count: number): void {
  useEffect(() => {
    const node = root.current;
    if (!node) return;
    // On a narrow line the garments hang close together, so they swing less.
    const calm = Math.max(0.45, Math.min(1, node.clientWidth / 760));
    const garments: Garment[] = Array.from(node.querySelectorAll<HTMLElement>(".swing"))
      .map((el, i) => ({ el, angle: on ? (i % 2 ? -0.34 : 0.3) * calm : 0, speed: 0, held: false }));
    const paint = (g: Garment) => { g.el.style.transform = `rotate(${g.angle.toFixed(4)}rad)`; };
    if (!on) { garments.forEach(paint); return; }

    let frame = 0;
    let last = 0;
    let visible = true;
    const step = (now: number) => {
      const dt = last ? Math.min((now - last) / 1000, 1 / 30) : 1 / 60;
      last = now;
      const t = now / 1000;
      garments.forEach((g, i) => {
        if (!g.held) {
          // A steady breeze, and a gust that travels along the line now and then.
          const breeze = 0.6 * Math.sin(t * 1.2 + i * 2.1) + 0.4 * Math.sin(t * 2.9 + i * 3.7);
          const gust = 3.2 * Math.max(0, Math.sin(t * 0.7 - i * 0.35)) ** 14;
          g.speed += (-21 * Math.sin(g.angle) - 1.35 * g.speed + (breeze + gust) * calm) * dt;
          g.angle += g.speed * dt;
        }
        paint(g);
      });
      frame = visible ? requestAnimationFrame(step) : 0;
    };
    const run = () => { if (!frame && visible) { last = 0; frame = requestAnimationFrame(step); } };
    const seen = new IntersectionObserver(([entry]) => { visible = entry!.isIntersecting; run(); });
    seen.observe(node);

    let scrolled = window.scrollY;
    const onScroll = () => {
      const by = Math.max(-40, Math.min(40, window.scrollY - scrolled));
      scrolled = window.scrollY;
      garments.forEach((g, i) => { g.speed += by * 0.006 * calm * (i % 2 ? -0.7 : 1); });
    };

    const find = (target: EventTarget | null) => garments.find((g) => g.el.contains(target as Node));
    let pull: { g: Garment; id: number; x: number; y: number; from: number; start: number; at: number; moved: boolean } | null = null;
    let swallow = false;
    let brushX: number | null = null;
    const bearing = (g: Garment, x: number, y: number) => {
      const pivot = g.el.parentElement!.getBoundingClientRect();
      return Math.atan2(x - (pivot.left + pivot.width / 2), Math.max(70, y - pivot.top));
    };
    const down = (e: PointerEvent) => {
      const g = find(e.target);
      swallow = false;
      if (!g || e.button !== 0) return;
      pull = { g, id: e.pointerId, x: e.clientX, y: e.clientY, from: bearing(g, e.clientX, e.clientY), start: g.angle, at: e.timeStamp, moved: false };
    };
    const move = (e: PointerEvent) => {
      if (pull && e.pointerId === pull.id) {
        if (!pull.moved && Math.hypot(e.clientX - pull.x, e.clientY - pull.y) < 8) return;
        if (!pull.moved) { pull.moved = true; pull.g.held = true; node.setPointerCapture(e.pointerId); }
        // Turning clockwise moves a hanging thing to the left, so the pull is subtracted.
        const angle = Math.max(-1, Math.min(1, pull.start - (bearing(pull.g, e.clientX, e.clientY) - pull.from)));
        pull.g.speed = Math.max(-6, Math.min(6, (angle - pull.g.angle) / Math.max(0.012, (e.timeStamp - pull.at) / 1000)));
        pull.g.angle = angle;
        pull.at = e.timeStamp;
        return;
      }
      const g = find(e.target);
      if (g && brushX !== null) g.speed -= Math.max(-30, Math.min(30, e.clientX - brushX)) * 0.02;
      brushX = e.clientX;
    };
    const up = (e: PointerEvent) => {
      if (!pull || e.pointerId !== pull.id) return;
      swallow = pull.moved;
      pull.g.held = false;
      pull = null;
    };
    const click = (e: Event) => {
      if (!swallow) return;
      swallow = false;
      e.preventDefault();
      e.stopPropagation();
    };

    window.addEventListener("scroll", onScroll, { passive: true });
    node.addEventListener("pointerdown", down);
    node.addEventListener("pointermove", move);
    node.addEventListener("pointerup", up);
    node.addEventListener("pointercancel", up);
    node.addEventListener("click", click, true);
    run();
    return () => {
      cancelAnimationFrame(frame);
      seen.disconnect();
      window.removeEventListener("scroll", onScroll);
      node.removeEventListener("pointerdown", down);
      node.removeEventListener("pointermove", move);
      node.removeEventListener("pointerup", up);
      node.removeEventListener("pointercancel", up);
      node.removeEventListener("click", click, true);
    };
  }, [on, count]);
}

export function Clothesline() {
  const { products } = useStore();
  const { t, money, pick } = useI18n();
  const motion = useMotion();
  const line = useRef<HTMLDivElement | null>(null);
  const hung = LINE.flatMap((h) => {
    const product = products.find((p) => p.slug === h.slug && p.status === "published");
    return product ? [{ ...h, product }] : [];
  });
  useSwing(line, motion.on, hung.length);

  return (
    <div className="line" ref={line}>
      <svg className="rope" viewBox="0 0 100 40" preserveAspectRatio="none" aria-hidden="true">
        <path d="M0 0 Q50 80 100 0" vectorEffect="non-scaling-stroke" />
      </svg>
      <ul aria-label={t("Dari jemuran kami", "Off our line")}>
        {hung.map(({ product, color }) => {
          const { box, pegs } = CROPS[product.art];
          const price = money(unitPrice(priceOf(product), Date.now()).price);
          const style = { "--wide": box[2] / 308, "--grip": (pegs[0]![1] - box[1]) / 308 };
          return (
            <li key={product.slug} style={style}>
              <a className="hung" href={`#p-${product.slug}`} draggable={false} onClick={() => tapColor(product.slug, color)} aria-label={`${pick(product.name)}, ${price}`}>
                <span className="swing">
                  <span className="hung-art" style={{ aspectRatio: `${box[2]} / ${box[3]}` }}>
                    <ProductArt art={product.art} color={color} seed={product.id} label="" cut />
                    {pegs.map(([x, y]) => (
                      <span key={x} className="peg" style={{ left: `${((x - box[0]) / box[2]) * 100}%`, top: `${((y - box[1]) / box[3]) * 100}%` }}><Peg /></span>
                    ))}
                  </span>
                  <span className="price-tag"><span>{pick(product.name)}</span><strong>{price}</strong></span>
                </span>
              </a>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

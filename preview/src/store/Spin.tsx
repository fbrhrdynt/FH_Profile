// The turnable view of a garment, loaded only when a shopper asks for it.

import { useEffect, useRef, useState } from "react";
import { ProductArt } from "../art";
import { COLORS, type ArtKind } from "../data";
import { useMotion } from "../motion";
import { startSpin, type SpinHandle } from "../spin";
import { Icon, useI18n } from "../ui";

export function Spin({ art, color, name }: { art: ArtKind; color: string; name: string }) {
  const { t } = useI18n();
  const motion = useMotion();
  const canvas = useRef<HTMLCanvasElement | null>(null);
  const drawings = useRef<HTMLDivElement | null>(null);
  const handle = useRef<SpinHandle | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let wanted = true;
    const [front, back] = Array.from(drawings.current!.querySelectorAll("svg"));
    startSpin(canvas.current!, front as SVGSVGElement, back as SVGSVGElement, COLORS[color]?.hex ?? "#999999", motion.on).then(
      (spin) => {
        if (!wanted) { spin?.stop(); return; }
        handle.current = spin;
        if (!spin) setFailed(true);
      },
      () => { if (wanted) setFailed(true); },
    );
    return () => { wanted = false; handle.current?.stop(); };
  }, []);

  const turn = (by: number) => handle.current?.turn(by);

  return (
    <div className="spin">
      <div ref={drawings} className="visually-hidden" aria-hidden="true">
        <ProductArt art={art} color={color} seed={0} label="" cut />
        <ProductArt art={art} color={color} seed={0} label="" view="back" cut />
      </div>
      <canvas
        ref={canvas} tabIndex={0} role="img"
        aria-label={t(`Tampilan putar ${name}. Geser atau pakai tombol panah.`, `Turnable view of ${name}. Drag or use the arrow keys.`)}
        onKeyDown={(e) => {
          if (e.key === "ArrowLeft") { e.preventDefault(); turn(-0.4); }
          if (e.key === "ArrowRight") { e.preventDefault(); turn(0.4); }
        }}
      />
      {failed ? (
        <p className="spin-note" role="alert">{t("Perangkat ini tidak bisa menampilkan 3D. Gambar biasa tetap tersedia.", "This device can't show the 3D view. The pictures still work.")}</p>
      ) : (
        <div className="spin-bar">
          <button type="button" className="icon-button" onClick={() => turn(-0.7)} aria-label={t("Putar ke kiri", "Turn left")}><Icon name="left" /></button>
          <p>{t("Geser untuk memutar. Dibuat dari ilustrasi, bukan model produk asli.", "Drag to turn. Made from the drawing, not a model of a real product.")}</p>
          <button type="button" className="icon-button" onClick={() => turn(0.7)} aria-label={t("Putar ke kanan", "Turn right")}><Icon name="right" /></button>
        </div>
      )}
    </div>
  );
}

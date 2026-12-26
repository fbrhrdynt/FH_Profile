// A garment that takes a new colour the way cloth takes dye: from the bottom up.

import { useEffect, useState } from "react";
import { ProductArt, type ArtView } from "../art";
import type { ArtKind } from "../data";
import { useMotion } from "../motion";

export function Dyed({ art, color, seed, view = "front", label }: {
  art: ArtKind; color: string; seed: number; view?: ArtView; label: string;
}) {
  const { on } = useMotion();
  const [worn, setWorn] = useState(color);
  const dipping = on && worn !== color;
  useEffect(() => { if (!on) setWorn(color); }, [on, color]);
  return (
    <span className="dyed">
      <ProductArt art={art} color={dipping ? worn : color} seed={seed} view={view} label={label} />
      {dipping && (
        <span className="dyed-over" key={color} aria-hidden="true" onAnimationEnd={() => setWorn(color)}>
          <ProductArt art={art} color={color} seed={seed} view={view} label="" />
        </span>
      )}
    </span>
  );
}

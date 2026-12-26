// Original flat-lay drawings used as demo product imagery. Real photography replaces
// them before launch.

import type { ArtKind, CareCode, Text } from "./data";
import { COLORS } from "./data";

function mix(hex: string, amount: number): string {
  const target = amount > 0 ? 255 : 0;
  const k = Math.abs(amount);
  const part = (i: number) => Math.round(parseInt(hex.slice(i, i + 2), 16) * (1 - k) + target * k);
  return `#${[1, 3, 5].map((i) => part(i).toString(16).padStart(2, "0")).join("")}`;
}

const isLight = (hex: string): boolean =>
  (parseInt(hex.slice(1, 3), 16) * 3 + parseInt(hex.slice(3, 5), 16) * 6 + parseInt(hex.slice(5, 7), 16)) / 10 > 150;

/** Patterns shared by every drawing. Rendered once, near the root. */
export function ArtDefs() {
  return (
    <svg id="art-defs" width="0" height="0" style={{ position: "absolute" }} aria-hidden="true" focusable="false">
      <defs>
        <pattern id="weave" width="6" height="6" patternUnits="userSpaceOnUse">
          <path d="M0 1.5H6M0 4.5H6" stroke="#fff" strokeOpacity=".13" />
          <path d="M1.5 0V6M4.5 0V6" stroke="#000" strokeOpacity=".07" />
        </pattern>
        <pattern id="twill" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(40)">
          <path d="M1 0V5" stroke="#000" strokeOpacity=".09" strokeWidth="2" />
        </pattern>
        <pattern id="rib" width="7" height="8" patternUnits="userSpaceOnUse">
          <path d="M2 0V8" stroke="#000" strokeOpacity=".1" strokeWidth="2.4" />
          <path d="M5 0V8" stroke="#fff" strokeOpacity=".12" />
        </pattern>
        <pattern id="stripes" width="10" height="22" patternUnits="userSpaceOnUse">
          <rect y="6" width="10" height="8" fill="#2B3A74" />
        </pattern>
      </defs>
    </svg>
  );
}

interface Parts {
  outline: string[];
  texture: "weave" | "twill" | "rib";
  behind?: (ink: Ink) => JSX.Element;
  front: (ink: Ink) => JSX.Element;
  back: (ink: Ink) => JSX.Element;
  detail: string; // viewBox for the close-up
}

interface Ink {
  fill: string;
  dark: string;
  deep: string;
  stitch: string;
}

const seam = (ink: Ink, d: string, width = 1.6) => <path d={d} fill="none" stroke={ink.stitch} strokeWidth={width} strokeLinecap="round" />;
const buttons = (ink: Ink, x: number, ys: number[]) => ys.map((y) => <circle key={y} cx={x} cy={y} r="3.6" fill={ink.deep} />);
const neckLabel = (x: number, y: number) => (
  <g>
    <rect x={x - 13} y={y} width="26" height="15" fill="#F6F4EE" />
    <path d={`M${x - 8} ${y + 5}h16M${x - 5} ${y + 10}h10`} stroke="#2B3A74" strokeWidth="1.4" />
  </g>
);

const SHIRT = "M152 96 L122 106 C98 114 84 138 76 170 L50 318 L92 328 L113 226 L116 432 C160 442 240 442 284 432 L287 226 L308 328 L350 318 L324 170 C316 138 302 114 278 106 L248 96 C236 114 220 122 200 122 C180 122 164 114 152 96 Z";
const SHIRT_SHORT = "M152 96 L120 107 C104 112 92 124 84 140 L52 208 L100 232 L114 204 L112 428 C158 438 242 438 288 428 L286 204 L300 232 L348 208 L316 140 C308 124 296 112 280 107 L248 96 C236 114 220 122 200 122 C180 122 164 114 152 96 Z";
const TEE = "M146 98 C160 128 240 128 254 98 L296 112 L356 168 L322 214 L290 190 L292 430 C250 438 150 438 108 430 L110 190 L78 214 L44 168 L104 112 Z";
const TROUSERS = "M132 72 L268 72 L280 150 L296 448 L232 452 L204 196 L196 196 L168 452 L104 448 L120 150 Z";
const SHORTS = "M128 132 L272 132 L298 332 L219 346 L201 238 L199 238 L181 346 L102 332 Z";
const SKIRT = "M146 110 L254 110 C270 200 292 330 320 424 C262 452 138 452 80 424 C108 330 130 200 146 110 Z";
const DRESS = "M158 74 L178 74 C186 108 193 128 200 142 C207 128 214 108 222 74 L242 74 L268 112 C262 150 256 180 250 204 C272 300 298 390 326 446 C262 468 138 468 74 446 C102 390 128 300 150 204 C144 180 138 150 132 112 Z";
const SLEEVE_L = "M158 74 C136 82 120 96 110 118 L94 160 L130 174 L146 130 Z";
const SLEEVE_R = "M242 74 C264 82 280 96 290 118 L306 160 L270 174 L254 130 Z";
const JACKET = "M150 92 L112 104 C90 112 76 134 70 166 L42 338 L90 348 L112 232 L114 416 L286 416 L288 232 L310 348 L358 338 L330 166 C324 134 310 112 288 104 L250 92 C236 106 220 114 200 114 C180 114 164 106 150 92 Z";
const CARDIGAN = "M148 92 L116 102 C96 110 82 132 76 162 L52 362 L92 368 L112 236 L112 438 L288 438 L288 236 L308 368 L348 362 L324 162 C318 132 304 110 284 102 L252 92 C236 84 164 84 148 92 Z";
const TOTE = "M96 190 L304 190 L322 432 C250 442 150 442 78 432 Z";
const CROWN = "M128 220 C136 150 264 150 272 220 L286 290 C240 302 160 302 114 290 Z";
const BRIM = "M114 290 C90 308 62 332 66 348 C140 382 260 382 334 348 C338 332 310 308 286 290 C240 302 160 302 114 290 Z";

const PARTS: Record<ArtKind, Parts> = {
  shirt: {
    outline: [SHIRT], texture: "weave", detail: "128 82 150 188",
    front: (ink) => (
      <g>
        <path d="M162 99 C180 92 220 92 238 99 L200 122 Z" fill={ink.deep} />
        {neckLabel(200, 101)}
        {seam(ink, "M113 226 C110 180 116 140 134 112 M287 226 C290 180 284 140 266 112")}
        {seam(ink, "M194 126 V437 M206 126 V437 M55 296 L96 306 M345 296 L304 306")}
        <path d="M222 188 h46 v46 l-23 10 -23 -10 z" fill="none" stroke={ink.stitch} strokeWidth="1.6" />
        <path d="M152 96 L200 124 L184 153 L144 112 Z M248 96 L200 124 L216 153 L256 112 Z" fill={ink.fill} stroke={ink.stitch} strokeWidth="1.6" />
        {buttons(ink, 200, [168, 218, 268, 318, 368, 414])}
      </g>
    ),
    back: (ink) => (
      <g>
        {seam(ink, "M134 112 C170 146 230 146 266 112 M200 137 V166 M55 296 L96 306 M345 296 L304 306")}
        <path d="M152 96 C170 116 230 116 248 96 L250 108 C230 128 170 128 150 108 Z" fill={ink.dark} />
      </g>
    ),
  },
  "shirt-short": {
    outline: [SHIRT_SHORT], texture: "weave", detail: "126 82 150 188",
    front: (ink) => (
      <g>
        <path d="M160 97 C180 91 220 91 240 97 L200 150 Z" fill={ink.deep} />
        {neckLabel(200, 101)}
        {seam(ink, "M114 204 C112 170 118 135 134 112 M286 204 C288 170 282 135 266 112 M57 199 L104 222 M343 199 L296 222 M194 152 V433 M206 152 V433")}
        <path d="M152 96 L198 150 L170 162 L136 118 Z M248 96 L202 150 L230 162 L264 118 Z" fill={ink.fill} stroke={ink.stitch} strokeWidth="1.6" />
        <path d="M222 196 h42 v44 h-42 z" fill="none" stroke={ink.stitch} strokeWidth="1.6" />
        {buttons(ink, 200, [176, 232, 288, 344, 400])}
      </g>
    ),
    back: (ink) => (
      <g>
        {seam(ink, "M134 112 C170 146 230 146 266 112 M57 199 L104 222 M343 199 L296 222")}
        <path d="M152 96 C170 116 230 116 248 96 L250 108 C230 128 170 128 150 108 Z" fill={ink.dark} />
      </g>
    ),
  },
  tee: {
    outline: [TEE], texture: "weave", detail: "130 80 140 175",
    front: (ink) => (
      <g>
        <path d="M150 99 C170 89 230 89 250 99 C236 124 164 124 150 99 Z" fill={ink.deep} />
        {neckLabel(200, 96)}
        <path d="M146 98 C160 132 240 132 254 98" fill="none" stroke={ink.dark} strokeWidth="10" />
        {seam(ink, "M52 161 L86 207 M348 161 L314 207 M110 418 C150 427 250 427 290 418 M110 190 C114 160 110 135 104 112 M290 190 C286 160 290 135 296 112")}
      </g>
    ),
    back: (ink) => (
      <g>
        <path d="M146 98 C165 113 235 113 254 98" fill="none" stroke={ink.dark} strokeWidth="10" />
        {seam(ink, "M52 161 L86 207 M348 161 L314 207 M110 418 C150 427 250 427 290 418")}
      </g>
    ),
  },
  "tee-stripe": {
    outline: [TEE], texture: "weave", detail: "130 80 140 175",
    front: (ink) => (
      <g>
        <path d="M150 99 C170 89 230 89 250 99 C236 124 164 124 150 99 Z" fill={ink.deep} />
        {neckLabel(200, 96)}
        <path d="M146 98 C160 132 240 132 254 98" fill="none" stroke="#2B3A74" strokeWidth="10" />
      </g>
    ),
    back: () => <path d="M146 98 C165 113 235 113 254 98" fill="none" stroke="#2B3A74" strokeWidth="10" />,
  },
  trousers: {
    outline: [TROUSERS], texture: "twill", detail: "124 62 152 190",
    front: (ink) => (
      <g>
        <path d="M132 72 H268 L271 94 H129 Z" fill={ink.dark} />
        {seam(ink, "M129 94 H271 M170 94 L161 172 M230 94 L239 172 M200 94 V196 M188 96 V168 C188 180 194 186 200 188")}
        {seam(ink, "M161 172 L138 444 M239 172 L262 444", 1)}
        {seam(ink, "M133 98 C152 114 156 134 148 156 M267 98 C248 114 244 134 252 156")}
        {[150, 200, 250].map((x) => <rect key={x} x={x - 3} y="68" width="6" height="30" fill={ink.deep} opacity=".55" />)}
        <circle cx="210" cy="83" r="3.6" fill={ink.deep} />
      </g>
    ),
    back: (ink) => (
      <g>
        <path d="M132 72 H268 L271 94 H129 Z" fill={ink.dark} />
        {seam(ink, "M128 118 C160 126 240 126 272 118 M200 94 V196 M142 142 h40 v6 h-40 z M218 142 h40 v6 h-40 z")}
      </g>
    ),
  },
  shorts: {
    outline: [SHORTS], texture: "weave", detail: "128 118 144 180",
    front: (ink) => (
      <g>
        <path d="M128 132 H272 L275 158 H125 Z" fill={ink.dark} />
        {seam(ink, "M125 158 H275 M200 158 V238 M130 162 C150 182 148 204 136 220 M270 162 C250 182 252 204 264 220 M106 316 L183 330 M294 316 L217 330")}
        <path d="M193 146 C190 172 180 188 183 210 M207 146 C210 170 222 184 219 206" fill="none" stroke="#F2EFE6" strokeWidth="3" strokeLinecap="round" />
      </g>
    ),
    back: (ink) => (
      <g>
        <path d="M128 132 H272 L275 158 H125 Z" fill={ink.dark} />
        {seam(ink, "M125 158 H275 M200 158 V238 M220 180 h38 v34 l-19 8 -19 -8 z M106 316 L183 330 M294 316 L217 330")}
      </g>
    ),
  },
  skirt: {
    outline: [SKIRT], texture: "weave", detail: "128 96 144 180",
    front: (ink) => (
      <g>
        <path d="M146 110 H254 L258 134 H142 Z" fill={ink.dark} />
        <path d="M172 134 C160 250 146 340 128 436 C140 440 150 442 160 443 C170 340 178 240 186 134 Z M222 134 C232 250 240 340 248 444 C262 442 274 439 286 435 C266 340 250 240 236 134 Z" fill="#000" opacity=".12" />
        {seam(ink, "M142 134 H258 M92 414 C150 440 250 440 308 414")}
      </g>
    ),
    back: (ink) => (
      <g>
        <path d="M146 110 H254 L258 134 H142 Z" fill={ink.dark} />
        {seam(ink, "M200 134 V444 M152 116 v12 M166 116 v12 M180 116 v12 M194 116 v12 M208 116 v12 M222 116 v12 M236 116 v12 M250 116 v12 M92 414 C150 440 250 440 308 414")}
      </g>
    ),
  },
  dress: {
    outline: [SLEEVE_L, SLEEVE_R, DRESS], texture: "weave", detail: "128 62 144 180",
    front: (ink) => (
      <g>
        <path d="M178 74 C186 108 193 128 200 142 C207 128 214 108 222 74 Z" fill={ink.deep} />
        {neckLabel(200, 78)}
        <path d="M252 206 C236 300 214 384 186 460 C230 464 290 458 326 446 C298 390 272 300 252 206 Z" fill="#000" opacity=".1" />
        {seam(ink, "M178 74 C190 128 214 176 250 202 M222 74 C214 108 207 128 200 142 M250 206 C236 300 214 384 186 460 M99 147 L133 160 M301 147 L267 160")}
        <path d="M149 196 C180 208 220 208 251 196 L253 214 C220 226 180 226 147 214 Z" fill={ink.dark} />
        <path d="M232 214 L266 300 L251 306 L222 218 Z M222 218 L232 320 L217 322 L210 219 Z" fill={ink.dark} />
      </g>
    ),
    back: (ink) => (
      <g>
        {seam(ink, "M178 74 C186 90 214 90 222 74 M200 88 V462 M99 147 L133 160 M301 147 L267 160")}
        <path d="M149 196 C180 208 220 208 251 196 L253 214 C220 226 180 226 147 214 Z" fill={ink.dark} />
      </g>
    ),
  },
  jacket: {
    outline: [JACKET], texture: "twill", detail: "120 80 160 200",
    front: (ink) => (
      <g>
        <path d="M160 95 C180 89 220 89 240 95 L200 118 Z" fill={ink.deep} />
        {neckLabel(200, 97)}
        {seam(ink, "M112 232 C108 186 116 140 136 110 M288 232 C292 186 284 140 264 110 M112 140 C150 150 250 150 288 140 M200 114 V416 M114 398 H286 M46 314 L96 325 M354 314 L304 325")}
        <path d="M222 168 h50 v54 h-50 z M126 290 h58 v78 h-58 z M216 290 h58 v78 h-58 z" fill="none" stroke={ink.stitch} strokeWidth="2" />
        <path d="M222 168 h50 v14 h-50 z M126 290 h58 v14 h-58 z M216 290 h58 v14 h-58 z" fill={ink.dark} />
        <path d="M150 92 L200 116 L176 148 L132 108 Z M250 92 L200 116 L224 148 L268 108 Z" fill={ink.fill} stroke={ink.stitch} strokeWidth="2" />
        {buttons(ink, 209, [164, 222, 280, 338, 386])}
      </g>
    ),
    back: (ink) => (
      <g>
        {seam(ink, "M112 148 C150 160 250 160 288 148 M200 155 V398 M114 398 H286 M46 314 L96 325 M354 314 L304 325")}
        <path d="M150 92 C170 112 230 112 250 92 L254 106 C232 128 168 128 146 106 Z" fill={ink.dark} />
      </g>
    ),
  },
  cardigan: {
    outline: [CARDIGAN], texture: "rib", detail: "124 80 152 190",
    front: (ink) => (
      <g>
        <path d="M150 93 C172 84 228 84 250 93 L200 232 Z" fill={ink.deep} />
        {neckLabel(200, 92)}
        <path d="M148 92 L200 232 L252 92" fill="none" stroke={ink.dark} strokeWidth="14" />
        <path d="M192 228 H208 V438 H192 Z M112 414 H288 V438 H112 Z M55 340 L94 346 L92 368 L52 362 Z M345 340 L306 346 L308 368 L348 362 Z" fill={ink.dark} />
        {seam(ink, "M112 236 C108 190 118 140 136 108 M288 236 C292 190 282 140 264 108")}
        {buttons(ink, 200, [254, 298, 342, 386])}
      </g>
    ),
    back: (ink) => (
      <g>
        <path d="M150 93 C172 104 228 104 250 93" fill="none" stroke={ink.dark} strokeWidth="12" />
        <path d="M112 414 H288 V438 H112 Z M55 340 L94 346 L92 368 L52 362 Z M345 340 L306 346 L308 368 L348 362 Z" fill={ink.dark} />
      </g>
    ),
  },
  tote: {
    outline: [TOTE], texture: "twill", detail: "138 180 124 155",
    behind: (ink) => <path d="M164 196 C164 110 236 110 236 196" fill="none" stroke={ink.deep} strokeWidth="14" />,
    front: (ink) => (
      <g>
        <path d="M148 244 C148 62 252 62 252 244" fill="none" stroke={ink.dark} strokeWidth="15" />
        {seam(ink, "M98 208 H302")}
        <path d="M141 206 h15 v38 h-15 z M244 206 h15 v38 h-15 z" fill="none" stroke={ink.stitch} strokeWidth="1.6" />
        {neckLabel(200, 300)}
      </g>
    ),
    back: (ink) => (
      <g>
        <path d="M148 244 C148 62 252 62 252 244" fill="none" stroke={ink.dark} strokeWidth="15" />
        {seam(ink, "M98 208 H302 M110 208 L98 432 M290 208 L302 432")}
      </g>
    ),
  },
  hat: {
    outline: [BRIM, CROWN], texture: "twill", detail: "130 170 140 175",
    front: (ink) => (
      <g>
        <path d="M118 274 C166 288 234 288 282 274 L286 290 C240 302 160 302 114 290 Z" fill={ink.dark} />
        {seam(ink, "M200 166 V276 M88 336 C150 364 250 364 312 336 M78 346 C148 374 252 374 322 346 M100 322 C160 350 240 350 300 322")}
        <circle cx="170" cy="236" r="4" fill={ink.deep} /><circle cx="230" cy="236" r="4" fill={ink.deep} />
        {neckLabel(200, 248)}
      </g>
    ),
    back: (ink) => (
      <g>
        <path d="M118 274 C166 288 234 288 282 274 L286 290 C240 302 160 302 114 290 Z" fill={ink.dark} />
        {seam(ink, "M200 166 V276 M88 336 C150 364 250 364 312 336 M78 346 C148 374 252 374 322 346")}
      </g>
    ),
  },
};

// Dyed-paper colours behind the drawings: pale ones for dark cloth, fuller ones for pale cloth.
const BACKDROPS = ["#E9E8FB", "#FFF0C7", "#FFE1EC", "#DDF6EA"];
const DEEP_BACKDROPS = ["#C3C4F3", "#FFD873", "#FFB7CF", "#A9E7C9"];

// For a hanging garment: the drawing cut to its own edges, and where the pegs grip it.
export const CROPS: Record<ArtKind, { box: [number, number, number, number]; pegs: [number, number][] }> = {
  shirt: { box: [46, 80, 308, 368], pegs: [[136, 104], [264, 104]] },
  "shirt-short": { box: [48, 80, 304, 364], pegs: [[136, 103], [264, 103]] },
  tee: { box: [40, 82, 320, 362], pegs: [[126, 108], [274, 108]] },
  "tee-stripe": { box: [40, 82, 320, 362], pegs: [[126, 108], [274, 108]] },
  trousers: { box: [100, 56, 200, 400], pegs: [[152, 76], [248, 76]] },
  shorts: { box: [98, 116, 204, 236], pegs: [[152, 136], [248, 136]] },
  skirt: { box: [76, 94, 248, 362], pegs: [[162, 113], [238, 113]] },
  dress: { box: [72, 58, 256, 414], pegs: [[166, 80], [234, 80]] },
  jacket: { box: [36, 74, 328, 348], pegs: [[128, 101], [272, 101]] },
  cardigan: { box: [48, 72, 304, 372], pegs: [[132, 97], [268, 97]] },
  tote: { box: [74, 98, 252, 350], pegs: [[200, 117]] },
  hat: { box: [58, 158, 284, 222], pegs: [[200, 176]] },
};

export type ArtView = "front" | "back" | "detail";

export function ProductArt({ art, color, seed, view = "front", label, cut = false }: {
  art: ArtKind; color: string; seed: number; view?: ArtView; label: string;
  /** The garment alone, cropped to its edges, for hanging and for the 3D view. */
  cut?: boolean;
}) {
  const parts = PARTS[art];
  const fill = COLORS[color]?.hex ?? "#999999";
  const light = isLight(fill);
  const ink: Ink = {
    fill,
    dark: mix(fill, light ? -0.09 : -0.22),
    deep: mix(fill, light ? -0.28 : -0.45),
    stitch: light ? mix(fill, -0.26) : mix(fill, 0.26),
  };
  const backdrop = (light ? DEEP_BACKDROPS : BACKDROPS)[seed % 4]!;
  return (
    <svg
      className="art" role="img" aria-label={label}
      viewBox={cut ? CROPS[art].box.join(" ") : view === "detail" ? parts.detail : "0 0 400 500"}
      preserveAspectRatio={cut ? "xMidYMin meet" : view === "detail" ? "xMidYMid slice" : "xMidYMid meet"}
    >
      {!cut && <rect x="-200" y="-200" width="800" height="900" fill={backdrop} />}
      {!cut && <ellipse cx="204" cy={art === "hat" ? 372 : 452} rx={art === "hat" ? 140 : 130} ry="12" fill="#000" opacity=".09" />}
      <g className="garment">
        {parts.behind?.(ink)}
        {parts.outline.map((d) => (
          <g key={d}>
            <path d={d} fill={fill} />
            {art === "tee-stripe" && <path d={d} fill="url(#stripes)" />}
            <path d={d} fill={`url(#${parts.texture})`} />
            <path d={d} fill="none" stroke={ink.dark} strokeWidth="1.5" />
          </g>
        ))}
        {view === "back" ? parts.back(ink) : parts.front(ink)}
      </g>
    </svg>
  );
}

/** A wooden clothes peg, drawn from above the rope down. */
export function Peg() {
  return (
    <svg viewBox="0 0 14 34" aria-hidden="true" focusable="false">
      <rect x="1" y="0" width="5.4" height="34" rx="2.6" fill="#E2A85C" />
      <rect x="7.6" y="0" width="5.4" height="34" rx="2.6" fill="#C98B3F" />
      <rect x="0" y="12.5" width="14" height="4.6" rx="2.3" fill="#6B6F86" />
    </svg>
  );
}

export const CARE_LABELS: Record<CareCode, Text> = {
  wash30: { id: "Cuci mesin 30°C", en: "Machine wash at 30°C" },
  hand: { id: "Cuci tangan", en: "Hand wash" },
  no_bleach: { id: "Jangan diputihkan", en: "Do not bleach" },
  iron_low: { id: "Setrika suhu rendah", en: "Iron on low" },
  iron_medium: { id: "Setrika suhu sedang", en: "Iron on medium" },
  no_tumble: { id: "Jangan pakai mesin pengering", en: "Do not tumble dry" },
  shade: { id: "Jemur di tempat teduh", en: "Dry in the shade" },
};

export function CareIcon({ code }: { code: CareCode }) {
  const tub = "M3 8l2.5 11h13L21 8M3 8c1.5 1.6 3 1.6 4.5 0s3-1.6 4.5 0 3 1.6 4.5 0 3-1.6 4.5 0";
  const iron = "M3 17h18v-3c0-4-3-6-8-6H8M3 17c0-4 3-5 7-5h11";
  const shapes: Record<CareCode, JSX.Element> = {
    wash30: <><path d={tub} /><text x="12" y="17" textAnchor="middle" className="care-num">30</text></>,
    hand: <><path d={tub} /><path d="M9 12V6.5a1 1 0 012 0V11a1 1 0 012 0 1 1 0 012 0v1" /></>,
    no_bleach: <><path d="M12 4l9 16H3z" /><path d="M5 6l14 14M19 6L5 20" /></>,
    iron_low: <><path d={iron} /><circle cx="12" cy="14.6" r=".9" /></>,
    iron_medium: <><path d={iron} /><circle cx="10" cy="14.6" r=".9" /><circle cx="14" cy="14.6" r=".9" /></>,
    no_tumble: <><path d="M4 4h16v16H4z" /><circle cx="12" cy="12" r="5.5" /><path d="M4 4l16 16M20 4L4 20" /></>,
    shade: <><path d="M4 4h16v16H4z" /><path d="M4 10l6-6M4 14L14 4" /></>,
  };
  return (
    <svg viewBox="0 0 24 24" width="28" height="28" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round" strokeLinecap="round" aria-hidden="true">
      {shapes[code]}
    </svg>
  );
}

// Demo catalog, vouchers and settings. Everything here is sample data.

import type { Coupon } from "./domain";

export type Lang = "id" | "en";
export type Text = Record<Lang, string>;

export type ArtKind =
  | "shirt" | "shirt-short" | "tee" | "tee-stripe" | "trousers" | "shorts"
  | "skirt" | "dress" | "jacket" | "cardigan" | "tote" | "hat";

export interface Category {
  id: number;
  slug: string;
  name: Text;
}

export const CATEGORIES: Category[] = [
  { id: 1, slug: "atasan", name: { id: "Atasan", en: "Tops" } },
  { id: 2, slug: "bawahan", name: { id: "Bawahan", en: "Bottoms" } },
  { id: 3, slug: "gaun", name: { id: "Gaun", en: "Dresses" } },
  { id: 4, slug: "luaran", name: { id: "Luaran", en: "Outerwear" } },
  { id: 5, slug: "aksesori", name: { id: "Aksesori", en: "Accessories" } },
];

export const COLORS: Record<string, { name: Text; hex: string }> = {
  indigo: { name: { id: "Tarum", en: "Indigo" }, hex: "#2B3A74" },
  natural: { name: { id: "Natural", en: "Natural" }, hex: "#D8CDB4" },
  white: { name: { id: "Putih", en: "White" }, hex: "#F3F2EC" },
  black: { name: { id: "Hitam", en: "Black" }, hex: "#26262C" },
  sage: { name: { id: "Sage", en: "Sage" }, hex: "#8E9C86" },
  stripe: { name: { id: "Garis tarum", en: "Indigo stripe" }, hex: "#E9E8E2" },
  khaki: { name: { id: "Khaki", en: "Khaki" }, hex: "#A99670" },
  navy: { name: { id: "Dongker", en: "Navy" }, hex: "#1F2B47" },
  soga: { name: { id: "Soga", en: "Soga brown" }, hex: "#7A4A2B" },
  rust: { name: { id: "Bata", en: "Brick" }, hex: "#A24A32" },
  oat: { name: { id: "Gandum", en: "Oat" }, hex: "#CBBE9F" },
};

export type CareCode = "wash30" | "hand" | "no_bleach" | "iron_low" | "iron_medium" | "no_tumble" | "shade";

export interface Product {
  id: number;
  slug: string;
  name: Text;
  summary: Text;
  categoryId: number;
  composition: Text;
  weight: string | null;
  care: CareCode[];
  art: ArtKind;
  colors: string[];
  sizes: string[];
  price: number;
  compareAt: number | null;
  scheduled: { amount: number; startsAt: number; endsAt: number } | null;
  status: "published" | "draft";
  addedDaysAgo: number;
  sold30d: number; // demo history, plus paid orders made here
  related: number[];
}

export interface Variant {
  id: number;
  productId: number;
  color: string;
  size: string;
  sku: string;
  onHand: number;
  reserved: number;
}

export const ONE_SIZE = "OS";

const SHIRT_CARE: CareCode[] = ["wash30", "no_bleach", "iron_medium", "shade"];
const RAYON_CARE: CareCode[] = ["hand", "no_bleach", "iron_low", "no_tumble"];
const KNIT_CARE: CareCode[] = ["wash30", "no_bleach", "iron_low", "no_tumble"];
const CANVAS_CARE: CareCode[] = ["wash30", "no_bleach", "no_tumble", "shade"];

type Seed = Omit<Product, "compareAt" | "scheduled" | "status" | "weight"> & Partial<Pick<Product, "scheduled" | "weight">>;

const seeds: Seed[] = [
  {
    id: 1, slug: "kemeja-linen-tarum", categoryId: 1, art: "shirt", colors: ["indigo", "natural"],
    sizes: ["S", "M", "L", "XL"], price: 429000, addedDaysAgo: 2, sold30d: 34, related: [5, 11],
    name: { id: "Kemeja Linen Tarum", en: "Tarum Linen Shirt" },
    summary: {
      id: "Kemeja lengan panjang berpotongan lurus dari linen ringan, dengan satu saku dada dan manset berkancing.",
      en: "A straight-cut long-sleeve shirt in light linen, with one chest pocket and buttoned cuffs.",
    },
    composition: { id: "100% linen", en: "100% linen" }, weight: "150 gsm", care: SHIRT_CARE,
  },
  {
    id: 2, slug: "kemeja-linen-pendek", categoryId: 1, art: "shirt-short", colors: ["white", "sage"],
    sizes: ["S", "M", "L", "XL"], price: 359000, addedDaysAgo: 9, sold30d: 21, related: [6, 12],
    name: { id: "Kemeja Linen Lengan Pendek", en: "Short-Sleeve Linen Shirt" },
    summary: {
      id: "Kerah terbuka, potongan longgar, dan bahan yang cepat kering untuk siang yang lembap.",
      en: "Open collar, relaxed cut and a quick-drying cloth for humid afternoons.",
    },
    composition: { id: "55% linen, 45% katun", en: "55% linen, 45% cotton" }, weight: "140 gsm", care: SHIRT_CARE,
  },
  {
    id: 3, slug: "kaus-combed-24s", categoryId: 1, art: "tee", colors: ["white", "black", "indigo"],
    sizes: ["S", "M", "L", "XL"], price: 149000, addedDaysAgo: 30, sold30d: 88, related: [6, 12],
    name: { id: "Kaus Katun Combed 24s", en: "Combed 24s Cotton Tee" },
    summary: {
      id: "Kaus leher bulat dari katun combed 24s, cukup tebal untuk dipakai sendiri.",
      en: "A crew-neck tee in combed 24s cotton, weighty enough to wear on its own.",
    },
    composition: { id: "100% katun combed", en: "100% combed cotton" }, weight: "180 gsm", care: KNIT_CARE,
  },
  {
    id: 4, slug: "kaus-garis-longgar", categoryId: 1, art: "tee-stripe", colors: ["stripe"],
    sizes: ["S", "M", "L", "XL"], price: 189000, addedDaysAgo: 5, sold30d: 17, related: [5, 11],
    name: { id: "Kaus Longgar Garis", en: "Relaxed Stripe Tee" },
    summary: {
      id: "Garis tarum pada dasar putih, bahu turun, dan badan yang lapang.",
      en: "Indigo stripes on white with dropped shoulders and a roomy body.",
    },
    composition: { id: "100% katun", en: "100% cotton" }, weight: "170 gsm", care: KNIT_CARE,
  },
  {
    id: 5, slug: "celana-lipit-twill", categoryId: 2, art: "trousers", colors: ["khaki", "black"],
    sizes: ["S", "M", "L", "XL"], price: 459000, addedDaysAgo: 14, sold30d: 26, related: [1, 9],
    name: { id: "Celana Lipit Twill", en: "Pleated Twill Trousers" },
    summary: {
      id: "Celana panjang dengan dua lipit depan, pinggang sedang, dan kaki yang mengecil sedikit.",
      en: "Two front pleats, a mid rise and a leg that tapers slightly.",
    },
    composition: { id: "98% katun, 2% elastane", en: "98% cotton, 2% elastane" }, weight: "240 gsm", care: CANVAS_CARE,
  },
  {
    id: 6, slug: "celana-pendek-linen", categoryId: 2, art: "shorts", colors: ["natural", "navy"],
    sizes: ["S", "M", "L", "XL"], price: 279000, addedDaysAgo: 21, sold30d: 19, related: [2, 3],
    name: { id: "Celana Pendek Linen", en: "Linen Shorts" },
    summary: {
      id: "Pinggang bertali dan panjang di atas lutut.",
      en: "Drawstring waist, finishing above the knee.",
    },
    composition: { id: "100% linen", en: "100% linen" }, weight: "160 gsm", care: SHIRT_CARE,
  },
  {
    id: 7, slug: "rok-midi-rayon", categoryId: 2, art: "skirt", colors: ["soga", "black"],
    sizes: ["S", "M", "L"], price: 329000, addedDaysAgo: 11, sold30d: 23, related: [4, 11],
    name: { id: "Rok Midi Rayon", en: "Rayon Midi Skirt" },
    summary: {
      id: "Jatuh lembut dan sedikit mengembang, dengan pinggang karet di bagian belakang.",
      en: "A soft, slightly flared fall with elastic at the back of the waist.",
    },
    composition: { id: "100% rayon viscose", en: "100% viscose rayon" }, weight: "120 gsm", care: RAYON_CARE,
  },
  {
    id: 8, slug: "gaun-lilit-rayon", categoryId: 3, art: "dress", colors: ["indigo", "rust"],
    sizes: ["S", "M", "L"], price: 489000, addedDaysAgo: 4, sold30d: 29, related: [10, 11],
    name: { id: "Gaun Lilit Rayon", en: "Rayon Wrap Dress" },
    summary: {
      id: "Gaun lilit dengan ikat pinggang, sehingga lebar badan mudah diatur.",
      en: "A wrap dress with a tie belt, so the fit adjusts easily.",
    },
    composition: { id: "100% rayon viscose", en: "100% viscose rayon" }, weight: "130 gsm", care: RAYON_CARE,
    scheduled: { amount: 389000, startsAt: Date.parse("2026-12-01T00:00:00+07:00"), endsAt: Date.parse("2027-02-01T00:00:00+07:00") },
  },
  {
    id: 9, slug: "jaket-kerja-kanvas", categoryId: 4, art: "jacket", colors: ["khaki", "navy"],
    sizes: ["S", "M", "L", "XL"], price: 649000, addedDaysAgo: 7, sold30d: 12, related: [5, 3],
    name: { id: "Jaket Kerja Kanvas", en: "Canvas Work Jacket" },
    summary: {
      id: "Jaket kanvas dengan tiga saku tempel dan kancing depan.",
      en: "A canvas jacket with three patch pockets and a button front.",
    },
    composition: { id: "100% katun kanvas", en: "100% cotton canvas" }, weight: "330 gsm", care: CANVAS_CARE,
  },
  {
    id: 10, slug: "kardigan-rajut", categoryId: 4, art: "cardigan", colors: ["oat", "navy"],
    sizes: ["S", "M", "L"], price: 399000, addedDaysAgo: 45, sold30d: 41, related: [8, 7],
    name: { id: "Kardigan Rajut Katun", en: "Cotton Knit Cardigan" },
    summary: {
      id: "Rajutan katun dengan kerah V, untuk ruangan ber-AC.",
      en: "A V-neck cotton knit for air-conditioned rooms.",
    },
    composition: { id: "100% katun", en: "100% cotton" }, weight: null, care: ["hand", "no_bleach", "iron_low", "no_tumble"],
  },
  {
    id: 11, slug: "tote-kanvas", categoryId: 5, art: "tote", colors: ["natural", "indigo"],
    sizes: [ONE_SIZE], price: 179000, addedDaysAgo: 18, sold30d: 52, related: [1, 3],
    name: { id: "Tote Kanvas 12 oz", en: "12 oz Canvas Tote" },
    summary: {
      id: "Tas kanvas 38 × 40 cm dengan saku dalam.",
      en: "A 38 × 40 cm canvas bag with an inner pocket.",
    },
    composition: { id: "100% katun kanvas", en: "100% cotton canvas" }, weight: "400 gsm", care: CANVAS_CARE,
  },
  {
    id: 12, slug: "topi-bucket", categoryId: 5, art: "hat", colors: ["indigo", "khaki"],
    sizes: [ONE_SIZE], price: 159000, addedDaysAgo: 25, sold30d: 31, related: [3, 6],
    name: { id: "Topi Bucket Twill", en: "Twill Bucket Hat" },
    summary: {
      id: "Topi twill dengan tali pengatur di bagian dalam.",
      en: "A twill hat with an inner adjuster tape.",
    },
    composition: { id: "100% katun twill", en: "100% cotton twill" }, weight: "260 gsm", care: CANVAS_CARE,
  },
];

/** The price fields in the shape the pricing rules take. */
export const priceOf = (p: Product) => ({ base: p.price, compareAt: p.compareAt, scheduled: p.scheduled });

export const SEED_PRODUCTS: Product[] = seeds.map((s) => ({
  ...s, weight: s.weight ?? null, compareAt: null, scheduled: s.scheduled ?? null, status: "published",
}));

/** Stock per size, chosen so every state can be seen: sold out, nearly gone, plenty. */
function initialStock(productId: number, color: string, size: string): number {
  if (productId === 10) return 0; // sold out product
  if (productId === 1 && size === "XL") return 0;
  if (productId === 9) return size === "S" ? 1 : size === "M" ? 2 : 6;
  if (productId === 7 && color === "black" && size === "S") return 0;
  return 4 + ((productId * 7 + size.charCodeAt(0) + color.length) % 11);
}

export function makeVariants(product: Product, firstId: number, stock?: (size: string) => number): Variant[] {
  let id = firstId;
  return product.colors.flatMap((color) =>
    product.sizes.map((size) => ({
      id: id++,
      productId: product.id,
      color,
      size,
      sku: `L01-${String(product.id).padStart(3, "0")}-${color.slice(0, 3).toUpperCase()}-${size}`,
      onHand: stock ? stock(size) : initialStock(product.id, color, size),
      reserved: 0,
    })),
  );
}

export function seedVariants(): Variant[] {
  const all: Variant[] = [];
  for (const product of SEED_PRODUCTS) all.push(...makeVariants(product, all.length + 1));
  return all;
}

const coupon = (c: Partial<Coupon> & Pick<Coupon, "code" | "kind" | "value">): Coupon => ({
  active: true, startsAt: null, endsAt: null, minSpend: 0, maxDiscount: null, limitTotal: null,
  limitPerCustomer: null, timesUsed: 0, firstOrderOnly: false,
  include: { products: [], categories: [] }, exclude: { products: [], categories: [] }, ...c,
});

export const SEED_COUPONS: Coupon[] = [
  coupon({ code: "SELAMATDATANG", kind: "percent", value: 1000, minSpend: 300000, maxDiscount: 75000, firstOrderOnly: true }),
  coupon({ code: "ONGKIRGRATIS", kind: "free_shipping", value: 0, minSpend: 250000, maxDiscount: 25000 }),
  coupon({ code: "HEMAT50", kind: "fixed", value: 50000, minSpend: 500000, limitTotal: 100, limitPerCustomer: 1, timesUsed: 37 }),
  coupon({ code: "ATASAN15", kind: "percent", value: 1500, include: { products: [], categories: [1] }, limitPerCustomer: 3 }),
  coupon({ code: "LEBARAN26", kind: "percent", value: 2000, endsAt: Date.parse("2026-04-01T00:00:00+07:00") }),
];

export const SHIPPING_METHODS = [
  { code: "regular", price: 20000, name: { id: "Reguler", en: "Regular" }, eta: { id: "2–4 hari kerja", en: "2–4 working days" } },
  { code: "express", price: 35000, name: { id: "Kilat", en: "Express" }, eta: { id: "1–2 hari kerja", en: "1–2 working days" } },
];

export const SIZE_GUIDE: Record<"top" | "bottom", { headers: Text[]; rows: (string | number)[][] }> = {
  top: {
    headers: [
      { id: "Ukuran", en: "Size" },
      { id: "Lebar dada (cm)", en: "Chest width (cm)" },
      { id: "Panjang badan (cm)", en: "Body length (cm)" },
    ],
    rows: [["S", 50, 68], ["M", 53, 70], ["L", 56, 72], ["XL", 59, 74]],
  },
  bottom: {
    headers: [
      { id: "Ukuran", en: "Size" },
      { id: "Lingkar pinggang (cm)", en: "Waist (cm)" },
      { id: "Panjang (cm)", en: "Length (cm)" },
    ],
    rows: [["S", "68–74", 96], ["M", "74–80", 98], ["L", "80–86", 100], ["XL", "86–92", 101]],
  },
};

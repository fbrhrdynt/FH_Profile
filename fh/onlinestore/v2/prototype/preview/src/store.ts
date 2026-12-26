// Preview state and actions. It lives in this browser only. The production version
// keeps all of this in PostgreSQL behind the API; the rules here mirror those.

import { useSyncExternalStore } from "react";
import {
  can, canMove, contrastReport, DEFAULT_TOKENS, isHexColor, normalizeCode, evaluateCoupon, quote, unitPrice,
  type Coupon, type CouponReason, type CustomerContext, type OrderStatus, type Permission, type PriceLine,
  type Quote, type Role, type Tokens, type TokenName,
} from "./domain";
import {
  COLORS, makeVariants, ONE_SIZE, priceOf, SEED_COUPONS, SEED_PRODUCTS, seedVariants, SHIPPING_METHODS,
  type ArtKind, type Lang, type Product, type Text, type Variant,
} from "./data";

export interface CartItem {
  variantId: number;
  qty: number;
}

export interface OrderLine {
  variantId: number;
  productId: number;
  name: Text;
  option: string;
  unit: number;
  qty: number;
  discount: number;
  total: number;
}

export type PaymentMethod = "qris" | "bank_va";

export interface HistoryEntry {
  at: number;
  from: OrderStatus | null;
  to: OrderStatus;
  note: Text | null;
  by: string;
}

export interface Order {
  number: string;
  createdAt: number;
  mine: boolean; // placed in this browser
  idempotencyKey: string | null;
  email: string;
  name: string;
  phone: string;
  address: string;
  city: string;
  postal: string;
  shippingCode: string;
  method: PaymentMethod;
  status: OrderStatus;
  lines: OrderLine[];
  subtotal: number;
  discount: number;
  shipping: number;
  tax: number;
  total: number;
  couponCode: string | null;
  couponState: "none" | "held" | "used" | "released";
  stockState: "reserved" | "committed" | "released";
  deadline: number;
  paidAt: number | null;
  tracking: string | null;
  history: HistoryEntry[];
}

export interface AuditEntry {
  at: number;
  role: Role;
  action: string;
  target: string;
  detail: string;
}

export interface Settings {
  announcementOn: boolean;
  announcement: Text;
  freeShippingFrom: number | null;
  qrisMinutes: number;
  vaHours: number;
  taxRate: number; // basis points, prices include it
}

export interface CheckoutDraft {
  email: string;
  name: string;
  phone: string;
  address: string;
  city: string;
  postal: string;
  shippingCode: string;
  method: PaymentMethod;
}

export interface State {
  version: number;
  locale: Lang;
  cart: CartItem[];
  couponCode: string | null;
  products: Product[];
  variants: Variant[];
  coupons: Coupon[];
  orders: Order[];
  audit: AuditEntry[];
  settings: Settings;
  theme: { published: Tokens; draft: Tokens | null; history: Tokens[] };
  sim: { catalogError: boolean; slow: boolean };
  role: Role;
  adminOpen: boolean;
  draft: CheckoutDraft;
}

const VERSION = 3; // 3: more sample orders for the admin charts; older saved previews start fresh
const STORAGE_KEY = "label01-preview";
const MINUTE = 60_000;

const emptyDraft: CheckoutDraft = {
  email: "", name: "", phone: "", address: "", city: "", postal: "", shippingCode: "regular", method: "qris",
};

export const available = (v: Variant): number => Math.max(0, v.onHand - v.reserved);

export const optionLabel = (v: Pick<Variant, "color" | "size">, lang: Lang): string => {
  const color = COLORS[v.color]?.name[lang] ?? v.color;
  return v.size === ONE_SIZE ? color : `${color}, ${v.size}`;
};

/** Units sold and paid in the last 30 days. */
export function soldIn30Days(s: State, p: Product, now: number): number {
  const since = now - 30 * 86_400_000;
  return s.orders
    .filter((o) => o.paidAt !== null && o.paidAt >= since && o.status !== "cancelled" && o.status !== "refunded")
    .flatMap((o) => o.lines)
    .reduce((a, l) => (l.productId === p.id ? a + l.qty : a), p.sold30d);
}

function findProduct(s: State, id: number): Product {
  const product = s.products.find((p) => p.id === id);
  if (!product) throw new Error(`product ${id} missing`);
  return product;
}

function findVariant(s: State, id: number): Variant | undefined {
  return s.variants.find((v) => v.id === id);
}

// ---- Seed ----------------------------------------------------------------------

function seedOrder(
  s: State, now: number,
  spec: {
    number: string; agoMin: number; status: OrderStatus; items: [number, number][]; who: string;
    method: PaymentMethod; tracking?: string; note?: Text; coupon?: string;
  },
): Order {
  const lines = spec.items.map(([variantId, qty]) => {
    const v = findVariant(s, variantId)!;
    const p = findProduct(s, v.productId);
    const unit = unitPrice(priceOf(p), now).price;
    return { variantId, productId: p.id, name: p.name, option: optionLabel(v, "id"), unit, qty, discount: 0, total: unit * qty };
  });
  const subtotal = lines.reduce((a, l) => a + l.total, 0);
  const shipping = subtotal >= (s.settings.freeShippingFrom ?? Infinity) ? 0 : 20000;
  const createdAt = now - spec.agoMin * MINUTE;
  const pending = spec.status === "pending_payment";
  const paid = !pending;
  const history: HistoryEntry[] = [{ at: createdAt, from: null, to: "pending_payment", note: null, by: "checkout" }];
  if (spec.status === "needs_review") {
    history.push({ at: createdAt + 15 * MINUTE, from: "pending_payment", to: "expired", note: null, by: "system" });
    history.push({ at: createdAt + 21 * MINUTE, from: "expired", to: "needs_review", note: spec.note ?? null, by: "provider" });
  } else if (paid) {
    history.push({ at: createdAt + 4 * MINUTE, from: "pending_payment", to: "paid", note: null, by: "provider" });
    const path: OrderStatus[] = ["processing", "shipped", "delivered", "completed"];
    let previous: OrderStatus = "paid";
    for (const step of path.slice(0, path.indexOf(spec.status as OrderStatus) + 1)) {
      history.push({ at: createdAt + 60 * MINUTE, from: previous, to: step, note: null, by: "fulfillment" });
      previous = step;
    }
  }
  const person = spec.who.toLowerCase().replace(/[^a-z]+/g, ".");
  return {
    number: spec.number, createdAt, mine: false, idempotencyKey: null,
    email: `${person}@example.com`, name: spec.who, phone: "0800 0000 0000",
    address: "Jl. Contoh No. 1", city: "Kota Contoh", postal: "00000",
    shippingCode: "regular", method: spec.method, status: spec.status, lines,
    subtotal, discount: 0, shipping,
    tax: Math.round((subtotal * s.settings.taxRate) / (10000 + s.settings.taxRate)),
    total: subtotal + shipping,
    couponCode: spec.coupon ?? null, couponState: spec.coupon ? "used" : "none",
    stockState: pending ? "reserved" : spec.status === "needs_review" ? "released" : "committed",
    deadline: createdAt + 15 * MINUTE,
    paidAt: paid ? createdAt + 4 * MINUTE : null,
    tracking: spec.tracking ?? null, history,
  };
}

export function seedState(now = Date.now(), lang: Lang = "id"): State {
  const s: State = {
    version: VERSION,
    locale: lang,
    cart: [],
    couponCode: null,
    products: structuredClone(SEED_PRODUCTS),
    variants: seedVariants(),
    coupons: structuredClone(SEED_COUPONS),
    orders: [],
    audit: [],
    settings: {
      announcementOn: true,
      announcement: {
        id: "Gratis ongkir di atas Rp750.000 (contoh)",
        en: "Free shipping over Rp750,000 (sample)",
      },
      freeShippingFrom: 750000,
      qrisMinutes: 15,
      vaHours: 2,
      taxRate: 1100,
    },
    theme: { published: { ...DEFAULT_TOKENS }, draft: null, history: [] },
    sim: { catalogError: false, slow: false },
    role: "owner",
    adminOpen: false,
    draft: { ...emptyDraft },
  };
  const variantOf = (productId: number, color: string, size: string) =>
    s.variants.find((v) => v.productId === productId && v.color === color && v.size === size)!.id;
  s.orders = [
    seedOrder(s, now, { number: "L01-DEMO7K", agoMin: 6, status: "pending_payment", method: "qris", who: "Pelanggan Contoh A", items: [[variantOf(3, "black", "M"), 2]] }),
    seedOrder(s, now, { number: "L01-DEMO4R", agoMin: 130, status: "paid", method: "bank_va", who: "Pelanggan Contoh B", items: [[variantOf(1, "indigo", "M"), 1], [variantOf(11, "natural", ONE_SIZE), 1]] }),
    seedOrder(s, now, {
      number: "L01-DEMO9M", agoMin: 400, status: "needs_review", method: "bank_va", who: "Pelanggan Contoh C",
      items: [[variantOf(9, "khaki", "S"), 1]],
      note: { id: "Pembayaran masuk setelah kedaluwarsa; cek stok sebelum diproses.", en: "Payment arrived after expiry; check stock before processing." },
    }),
    seedOrder(s, now, { number: "L01-DEMO2T", agoMin: 1500, status: "processing", method: "qris", who: "Pelanggan Contoh D", items: [[variantOf(8, "rust", "S"), 1]] }),
    seedOrder(s, now, { number: "L01-DEMO5H", agoMin: 4400, status: "shipped", method: "qris", who: "Pelanggan Contoh E", items: [[variantOf(5, "khaki", "L"), 1], [variantOf(12, "indigo", ONE_SIZE), 1]], tracking: "RESI-CONTOH-0001" }),
    seedOrder(s, now, { number: "L01-DEMO8W", agoMin: 12000, status: "completed", method: "bank_va", who: "Pelanggan Contoh F", items: [[variantOf(2, "white", "L"), 1]] }),
  ];
  // Two weeks of finished sample orders, so lists and the sales chart have something to show.
  // Each row: days ago, hour offset, product ids.
  const past: [number, number, number[]][] = [
    [0, 1, [3]], [1, 3, [2, 11]], [1, 7, [10]], [2, 2, [1]], [3, 6, [7, 4]], [4, 1, [9]], [4, 5, [3, 3]], [5, 4, [12]],
    [6, 2, [8, 3]], [7, 3, [5]], [7, 8, [11]], [8, 5, [1, 12]], [9, 2, [2]], [10, 6, [4, 6]], [11, 3, [9, 3]], [12, 4, [7]], [13, 2, [3, 11]],
  ];
  past.forEach(([days, hours, ids], i) => {
    const items = ids.map((id, k): [number, number] => {
      const own = s.variants.filter((v) => v.productId === id);
      return [own[(i * 3 + k * 5) % own.length]!.id, 1 + ((i + k) % 5 === 0 ? 1 : 0)];
    });
    s.orders.push(seedOrder(s, now, {
      number: `L01-LAMA${String(i + 1).padStart(2, "0")}`, agoMin: days * 1440 + hours * 60, items,
      status: days < 1 ? "paid" : days < 3 ? "shipped" : days < 6 ? "delivered" : "completed", method: i % 3 ? "qris" : "bank_va",
      who: `Pelanggan Contoh ${String.fromCharCode(71 + i)}`, tracking: days < 1 ? undefined : `RESI-CONTOH-${String(i + 2).padStart(4, "0")}`,
    }));
  });
  findVariant(s, variantOf(3, "black", "M"))!.reserved = 2;
  return s;
}

// ---- Persistence and subscription ------------------------------------------------

let state: State;
const listeners = new Set<() => void>();

function looksValid(value: unknown): value is State {
  const s = value as State | null;
  return !!s && s.version === VERSION && Array.isArray(s.products) && Array.isArray(s.variants) &&
    Array.isArray(s.orders) && !!s.theme && !!s.settings && !!s.draft;
}

function load(): State | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : null;
    return looksValid(parsed) ? parsed : null;
  } catch {
    return null;
  }
}

function persist(): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch {
    // Private windows and blocked storage: the preview still works, it just forgets.
  }
}

export function initStore(restored?: unknown): void {
  state = looksValid(restored) ? restored : load() ?? seedState();
  persist();
}

export const getState = (): State => state;

function set(mutate: (draft: State) => void): void {
  const next = structuredClone(state);
  mutate(next);
  state = next;
  persist();
  listeners.forEach((l) => l());
}

export function useStore(): State {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    getState,
  );
}

// ---- Pricing from state ----------------------------------------------------------

export function priceLines(s: State, items: CartItem[]): PriceLine[] {
  return items.flatMap(({ variantId, qty }) => {
    const v = findVariant(s, variantId);
    const p = v && s.products.find((x) => x.id === v.productId);
    if (!v || !p) return [];
    return [{
      variantId, productId: p.id, quantity: qty, base: p.price, compareAt: p.compareAt,
      scheduled: p.scheduled, categoryIds: [p.categoryId],
    }];
  });
}

export function customerContext(s: State, code: string, email: string): CustomerContext {
  const mail = email.trim().toLowerCase();
  if (!mail) return { usesOfCoupon: 0, priorPaidOrders: 0 };
  const theirs = s.orders.filter((o) => o.email.toLowerCase() === mail);
  return {
    usesOfCoupon: theirs.filter((o) => o.couponCode === code && o.couponState !== "released").length,
    priorPaidOrders: theirs.filter((o) => o.paidAt !== null).length,
  };
}

/** The one place totals are computed, for cart, checkout and order creation. */
export function cartQuote(s: State, shippingCode: string | null, now = Date.now()): Quote | null {
  const lines = priceLines(s, s.cart);
  if (!lines.length) return null;
  const coupon = s.coupons.find((c) => c.code === s.couponCode) ?? null;
  const method = SHIPPING_METHODS.find((m) => m.code === shippingCode);
  return quote(lines, {
    now,
    tax: { rate: s.settings.taxRate, inclusive: true },
    shipping: method ? { price: method.price, freeFrom: s.settings.freeShippingFrom } : null,
    coupon,
    customer: coupon ? customerContext(s, coupon.code, s.draft.email) : undefined,
  });
}

/** Cart lines that can no longer be bought as they are. */
export function cartProblems(s: State): Map<number, "gone" | "short"> {
  const problems = new Map<number, "gone" | "short">();
  for (const item of s.cart) {
    const v = findVariant(s, item.variantId);
    const p = v && s.products.find((x) => x.id === v.productId);
    if (!v || !p || p.status !== "published" || available(v) === 0) problems.set(item.variantId, "gone");
    else if (available(v) < item.qty) problems.set(item.variantId, "short");
  }
  return problems;
}

// ---- Shopper actions --------------------------------------------------------------

export function addToCart(variantId: number, qty: number): "ok" | "insufficient" {
  const v = findVariant(state, variantId);
  const inCart = state.cart.find((i) => i.variantId === variantId)?.qty ?? 0;
  if (!v || inCart + qty > Math.min(99, available(v))) return "insufficient";
  set((d) => {
    const item = d.cart.find((i) => i.variantId === variantId);
    if (item) item.qty += qty;
    else d.cart.push({ variantId, qty });
  });
  return "ok";
}

export function setQty(variantId: number, qty: number): void {
  const v = findVariant(state, variantId);
  if (!v) return;
  const limit = Math.max(1, Math.min(99, available(v)));
  set((d) => {
    const item = d.cart.find((i) => i.variantId === variantId);
    if (item) item.qty = Math.max(1, Math.min(limit, qty));
  });
}

export function removeItem(variantId: number): void {
  set((d) => {
    d.cart = d.cart.filter((i) => i.variantId !== variantId);
    if (!d.cart.length) d.couponCode = null;
  });
}

export type CouponError = CouponReason | "not_found" | "bad_format";

export function applyCoupon(raw: string): { ok: true } | { ok: false; reason: CouponError; shortfall: number } {
  const code = normalizeCode(raw);
  if (!code) return { ok: false, reason: "bad_format", shortfall: 0 };
  const coupon = state.coupons.find((c) => c.code === code);
  if (!coupon) return { ok: false, reason: "not_found", shortfall: 0 };
  const now = Date.now();
  const lines = priceLines(state, state.cart);
  const items = lines.map((l) => ({
    productId: l.productId, categoryIds: l.categoryIds, subtotal: unitPrice(l, now).price * l.quantity,
  }));
  const result = evaluateCoupon(coupon, items, customerContext(state, code, state.draft.email), now);
  if (result.reason) return { ok: false, reason: result.reason, shortfall: result.shortfall };
  set((d) => { d.couponCode = code; });
  return { ok: true };
}

export function removeCoupon(): void {
  set((d) => { d.couponCode = null; });
}

export function updateDraft(patch: Partial<CheckoutDraft>): void {
  set((d) => { Object.assign(d.draft, patch); });
}

function orderNumber(): string {
  const alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  const bytes = crypto.getRandomValues(new Uint8Array(6));
  return `L01-${Array.from(bytes, (b) => alphabet[b % alphabet.length]).join("")}`;
}

export type PlaceResult =
  | { ok: true; number: string }
  | { ok: false; error: "empty" | "stock" }
  | { ok: false; error: "coupon"; reason: CouponReason };

export function placeOrder(): PlaceResult {
  const s = state;
  const now = Date.now();
  // A double click, or a second submit of the same cart, returns the first order.
  const key = JSON.stringify([s.cart, s.couponCode, s.draft.email.toLowerCase(), s.draft.method, s.draft.shippingCode]);
  const same = s.orders.find((o) => o.idempotencyKey === key && o.status === "pending_payment");
  if (same) return { ok: true, number: same.number };
  if (!s.cart.length) return { ok: false, error: "empty" };
  if (cartProblems(s).size) return { ok: false, error: "stock" };
  const q = cartQuote(s, s.draft.shippingCode, now)!;
  if (s.couponCode && q.couponRejection) return { ok: false, error: "coupon", reason: q.couponRejection };

  const number = orderNumber();
  set((d) => {
    const lines: OrderLine[] = q.lines.map((line) => {
      const v = findVariant(d, line.variantId)!;
      v.reserved += line.quantity;
      const p = findProduct(d, v.productId);
      return {
        variantId: v.id, productId: p.id, name: p.name, option: optionLabel(v, d.locale),
        unit: line.unit, qty: line.quantity, discount: line.discount, total: line.total,
      };
    });
    const coupon = d.coupons.find((c) => c.code === q.couponCode);
    if (coupon) coupon.timesUsed += 1;
    const minutes = d.draft.method === "qris" ? d.settings.qrisMinutes : d.settings.vaHours * 60;
    d.orders.unshift({
      number, createdAt: now, mine: true, idempotencyKey: key,
      email: d.draft.email.trim(), name: d.draft.name.trim(), phone: d.draft.phone.trim(),
      address: d.draft.address.trim(), city: d.draft.city.trim(), postal: d.draft.postal.trim(),
      shippingCode: d.draft.shippingCode, method: d.draft.method, status: "pending_payment", lines,
      subtotal: q.subtotal, discount: q.discount, shipping: q.shipping, tax: q.tax, total: q.total,
      couponCode: q.couponCode, couponState: coupon ? "held" : "none", stockState: "reserved",
      deadline: now + minutes * MINUTE, paidAt: null, tracking: null,
      history: [{ at: now, from: null, to: "pending_payment", note: null, by: "checkout" }],
    });
    d.cart = [];
    d.couponCode = null;
  });
  return { ok: true, number };
}

function move(order: Order, to: OrderStatus, by: string, note: Text | null = null): void {
  order.history.push({ at: Date.now(), from: order.status, to, note, by });
  order.status = to;
}

function release(d: State, order: Order): void {
  if (order.stockState === "reserved") {
    for (const line of order.lines) {
      const v = findVariant(d, line.variantId);
      if (v) v.reserved = Math.max(0, v.reserved - line.qty);
    }
    order.stockState = "released";
  }
  if (order.couponState === "held") {
    const coupon = d.coupons.find((c) => c.code === order.couponCode);
    if (coupon) coupon.timesUsed = Math.max(0, coupon.timesUsed - 1);
    order.couponState = "released";
  }
}

function commit(d: State, order: Order): void {
  for (const line of order.lines) {
    const v = findVariant(d, line.variantId);
    if (!v) continue;
    v.onHand -= line.qty;
    if (order.stockState === "reserved") v.reserved = Math.max(0, v.reserved - line.qty);
  }
  order.stockState = "committed";
  if (order.couponState === "released") {
    const coupon = d.coupons.find((c) => c.code === order.couponCode);
    if (coupon) coupon.timesUsed += 1;
  }
  if (order.couponCode) order.couponState = "used";
}

/** Stands in for a payment notification that the server has verified with the provider. */
export function confirmPayment(number: string): void {
  set((d) => {
    const order = d.orders.find((o) => o.number === number);
    if (!order) return;
    if (order.status === "pending_payment") {
      commit(d, order);
      order.paidAt = Date.now();
      move(order, "paid", "provider");
    } else if (order.status === "expired") {
      const stillThere = order.lines.every((l) => {
        const v = findVariant(d, l.variantId);
        return v && available(v) >= l.qty;
      });
      order.paidAt = Date.now();
      if (stillThere) {
        commit(d, order);
        move(order, "paid", "provider", { id: "Dibayar setelah kedaluwarsa; stok masih ada.", en: "Paid after expiry; stock was still there." });
      } else {
        move(order, "needs_review", "provider", { id: "Dibayar setelah kedaluwarsa; stok sudah habis.", en: "Paid after expiry; stock had sold out." });
      }
    }
    // Any other status: a repeated notification, which changes nothing.
  });
}

export function expireOrder(number: string): void {
  set((d) => {
    const order = d.orders.find((o) => o.number === number);
    if (!order || order.status !== "pending_payment") return;
    release(d, order);
    move(order, "expired", "system");
  });
}

export function expireDue(now = Date.now()): void {
  for (const order of state.orders)
    if (order.status === "pending_payment" && order.deadline <= now) expireOrder(order.number);
}

export function reorder(number: string): number {
  const order = state.orders.find((o) => o.number === number);
  if (!order) return 0;
  return order.lines.filter((l) => addToCart(l.variantId, l.qty) === "ok").length;
}

export const setLocale = (locale: Lang): void => set((d) => { d.locale = locale; });
export const setSim = (patch: Partial<State["sim"]>): void => set((d) => { Object.assign(d.sim, patch); });

export function resetDemo(): void {
  const lang = state.locale;
  state = seedState(Date.now(), lang);
  persist();
  listeners.forEach((l) => l());
}

// ---- Admin actions. Each checks the role, as the API must. ---------------------

export type AdminResult = "ok" | "denied" | "invalid" | "illegal" | "below_reserved" | "duplicate" | "tracking";

function log(d: State, action: string, target: string, detail: string): void {
  d.audit.unshift({ at: Date.now(), role: d.role, action, target, detail });
  d.audit.length = Math.min(d.audit.length, 200);
}

const allowed = (permission: Permission): boolean => can(state.role, permission);

export const openAdmin = (open: boolean): void => set((d) => { d.adminOpen = open; });
export const setRole = (role: Role): void => set((d) => { d.role = role; });

export function adjustStock(variantId: number, onHand: number, reason: string): AdminResult {
  if (!allowed("inventory:adjust")) return "denied";
  const v = findVariant(state, variantId);
  if (!v || !Number.isInteger(onHand) || onHand < 0 || onHand > 100000 || reason.trim().length < 3) return "invalid";
  if (onHand < v.reserved) return "below_reserved";
  set((d) => {
    const row = findVariant(d, variantId)!;
    log(d, "inventory.adjust", row.sku, `${row.onHand} → ${onHand}: ${reason.trim()}`);
    row.onHand = onHand;
  });
  return "ok";
}

export function changeOrder(number: string, to: OrderStatus, tracking = ""): AdminResult {
  const permission: Permission = to === "refunded" ? "orders:refund" : to === "cancelled" ? "orders:cancel" : "orders:fulfil";
  if (!allowed(permission)) return "denied";
  const current = state.orders.find((o) => o.number === number);
  // Money states only move through verified payments, never by hand.
  if (!current || to === "paid" || to === "expired" || !canMove(current.status, to)) return "illegal";
  if (to === "processing" && current.status === "needs_review" && current.stockState !== "committed") {
    const short = current.lines.some((l) => {
      const v = findVariant(state, l.variantId);
      return !v || available(v) < l.qty;
    });
    if (short) return "below_reserved";
  }
  if (to === "shipped" && tracking.trim().length < 4) return "tracking";
  set((d) => {
    const order = d.orders.find((o) => o.number === number)!;
    if (to === "processing" && order.status === "needs_review" && order.stockState !== "committed") commit(d, order);
    if (to === "cancelled") {
      if (order.stockState === "committed") {
        for (const line of order.lines) {
          const v = findVariant(d, line.variantId);
          if (v) v.onHand += line.qty;
        }
        order.stockState = "released";
      } else release(d, order);
    }
    if (to === "shipped") order.tracking = tracking.trim().slice(0, 60);
    log(d, `order.${to}`, order.number, to === "shipped" ? order.tracking! : `${order.status} → ${to}`);
    move(order, to, d.role);
  });
  return "ok";
}

export interface NewProduct {
  nameId: string;
  nameEn: string;
  categoryId: number;
  price: number;
  composition: string;
  art: ArtKind;
  color: string;
  sizes: string[];
  stock: number;
  publish: boolean;
}

export function createProduct(input: NewProduct): AdminResult {
  if (!allowed("catalog:write")) return "denied";
  const nameId = input.nameId.trim();
  const nameEn = input.nameEn.trim() || nameId;
  const slug = nameId.toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 60);
  if (nameId.length < 3 || !slug || !Number.isInteger(input.price) || input.price < 1000 || input.price > 100_000_000 ||
      !input.sizes.length || !COLORS[input.color] || !Number.isInteger(input.stock) || input.stock < 0 || input.stock > 100000 ||
      !input.composition.trim()) return "invalid";
  if (state.products.some((p) => p.slug === slug)) return "duplicate";
  set((d) => {
    const id = Math.max(...d.products.map((p) => p.id)) + 1;
    const composition = input.composition.trim().slice(0, 80);
    const product: Product = {
      id, slug, name: { id: nameId.slice(0, 80), en: nameEn.slice(0, 80) },
      summary: { id: "Deskripsi belum diisi.", en: "No description yet." },
      categoryId: input.categoryId, composition: { id: composition, en: composition }, weight: null,
      care: ["wash30", "no_bleach", "iron_low"], art: input.art, colors: [input.color], sizes: input.sizes,
      price: input.price, compareAt: null, scheduled: null, status: input.publish ? "published" : "draft",
      addedDaysAgo: 0, sold30d: 0, related: [],
    };
    d.products.push(product);
    d.variants.push(...makeVariants(product, Math.max(...d.variants.map((v) => v.id)) + 1, () => input.stock));
    log(d, "product.create", slug, `${input.price} IDR, ${product.status}`);
  });
  return "ok";
}

export function updateProduct(id: number, patch: { price?: number; status?: Product["status"] }): AdminResult {
  if (!allowed("catalog:write")) return "denied";
  const { price, status } = patch;
  if (price !== undefined && (!Number.isInteger(price) || price < 1000 || price > 100_000_000)) return "invalid";
  set((d) => {
    const p = findProduct(d, id);
    if (price !== undefined && price !== p.price) {
      log(d, "product.price", p.slug, `${p.price} → ${price}`);
      p.price = price;
    }
    if (status && status !== p.status) {
      log(d, "product.status", p.slug, `${p.status} → ${status}`);
      p.status = status;
    }
  });
  return "ok";
}

export function createCoupon(input: {
  code: string; kind: Coupon["kind"]; value: number; minSpend: number; maxDiscount: number | null;
  limitTotal: number | null; limitPerCustomer: number | null;
}): AdminResult {
  if (!allowed("promotions:write")) return "denied";
  const code = normalizeCode(input.code);
  const positive = (n: number | null) => n === null || (Number.isInteger(n) && n > 0);
  const value = input.kind === "percent" ? input.value * 100 : input.kind === "free_shipping" ? 0 : input.value;
  if (!code || !Number.isInteger(value) || !Number.isInteger(input.minSpend) || input.minSpend < 0 ||
      (input.kind === "percent" && (value < 100 || value > 10000)) || (input.kind === "fixed" && value <= 0) ||
      !positive(input.maxDiscount) || !positive(input.limitTotal) || !positive(input.limitPerCustomer)) return "invalid";
  if (state.coupons.some((c) => c.code === code)) return "duplicate";
  set((d) => {
    d.coupons.push({
      code, kind: input.kind, value, active: true, startsAt: null, endsAt: null, minSpend: input.minSpend,
      maxDiscount: input.maxDiscount, limitTotal: input.limitTotal, limitPerCustomer: input.limitPerCustomer,
      timesUsed: 0, firstOrderOnly: false, include: { products: [], categories: [] }, exclude: { products: [], categories: [] },
    });
    log(d, "coupon.create", code, input.kind);
  });
  return "ok";
}

export function setCouponActive(code: string, active: boolean): AdminResult {
  if (!allowed("promotions:write")) return "denied";
  set((d) => {
    const c = d.coupons.find((x) => x.code === code);
    if (!c) return;
    c.active = active;
    log(d, active ? "coupon.enable" : "coupon.disable", code, "");
  });
  return "ok";
}

export function saveThemeDraft(tokens: Tokens): AdminResult {
  if (!allowed("theme:publish")) return "denied";
  if (!(Object.keys(DEFAULT_TOKENS) as TokenName[]).every((k) => isHexColor(tokens[k] ?? ""))) return "invalid";
  set((d) => { d.theme.draft = { ...tokens }; log(d, "theme.draft", "storefront", ""); });
  return "ok";
}

export function publishTheme(): AdminResult {
  if (!allowed("theme:publish")) return "denied";
  if (!state.theme.draft) return "invalid";
  set((d) => {
    const failing = contrastReport(d.theme.draft!).filter((r) => !r.passes).length;
    d.theme.history.unshift(d.theme.published);
    d.theme.history.length = Math.min(d.theme.history.length, 5);
    d.theme.published = d.theme.draft!;
    d.theme.draft = null;
    log(d, "theme.publish", "storefront", failing ? `${failing} contrast warning(s) accepted` : "contrast ok");
  });
  return "ok";
}

export function discardThemeDraft(): void {
  set((d) => { d.theme.draft = null; });
}

export function rollbackTheme(): AdminResult {
  if (!allowed("theme:publish")) return "denied";
  if (!state.theme.history.length) return "invalid";
  set((d) => {
    d.theme.published = d.theme.history.shift()!;
    log(d, "theme.rollback", "storefront", "");
  });
  return "ok";
}

export function saveSettings(patch: Partial<Settings>): AdminResult {
  if (!allowed("settings:write")) return "denied";
  const next = { ...state.settings, ...patch };
  const between = (n: number, lo: number, hi: number) => Number.isInteger(n) && n >= lo && n <= hi;
  if (!between(next.qrisMinutes, 5, 60) || !between(next.vaHours, 1, 48) || !between(next.taxRate, 0, 2500) ||
      (next.freeShippingFrom !== null && !between(next.freeShippingFrom, 0, 100_000_000))) return "invalid";
  set((d) => {
    d.settings = { ...next, announcement: { id: next.announcement.id.slice(0, 120), en: next.announcement.en.slice(0, 120) } };
    log(d, "settings.update", "store", Object.keys(patch).join(", "));
  });
  return "ok";
}

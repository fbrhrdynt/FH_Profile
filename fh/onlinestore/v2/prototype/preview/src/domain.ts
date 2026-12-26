// Store rules mirrored from backend/app/modules. In production the server is the only
// authority; tests/parity.mjs checks these functions against the Python ones.

export function percentFloor(amount: number, basisPoints: number): number {
  return Number((BigInt(amount) * BigInt(basisPoints)) / 10000n);
}

export function divideHalfUp(numerator: number, denominator: number): number {
  return Number((BigInt(numerator) * 2n + BigInt(denominator)) / (BigInt(denominator) * 2n));
}

/** Largest-remainder split. Parts always sum to total; ties go to the earlier line. */
export function allocate(total: number, weights: number[]): number[] {
  const sum = weights.reduce((acc, w) => acc + BigInt(w), 0n);
  if (sum === 0n) {
    if (total) throw new Error("cannot allocate over zero weights");
    return weights.map(() => 0);
  }
  const t = BigInt(total);
  const parts = weights.map((w) => (t * BigInt(w)) / sum);
  const order = weights
    .map((w, index) => ({ remainder: (t * BigInt(w)) % sum, index }))
    .sort((a, b) => (a.remainder > b.remainder ? -1 : a.remainder < b.remainder ? 1 : a.index - b.index));
  let left = t - parts.reduce((acc, p) => acc + p, 0n);
  for (const { index } of order) {
    if (left <= 0n) break;
    parts[index] = (parts[index] ?? 0n) + 1n;
    left -= 1n;
  }
  return parts.map(Number);
}

// ---- Coupons ------------------------------------------------------------------

export type CouponKind = "percent" | "fixed" | "free_shipping";

export interface Scope {
  products: number[];
  categories: number[];
}

export interface Coupon {
  code: string;
  kind: CouponKind;
  value: number; // basis points for percent, rupiah for fixed
  active: boolean;
  startsAt: number | null;
  endsAt: number | null;
  minSpend: number;
  maxDiscount: number | null;
  limitTotal: number | null;
  limitPerCustomer: number | null;
  timesUsed: number; // consumed plus held
  firstOrderOnly: boolean;
  include: Scope;
  exclude: Scope;
}

export interface ItemRef {
  productId: number;
  subtotal: number;
  categoryIds: number[];
}

export interface CustomerContext {
  usesOfCoupon: number;
  priorPaidOrders: number;
}

export type CouponReason =
  | "inactive"
  | "not_started"
  | "expired"
  | "usage_limit_reached"
  | "customer_limit_reached"
  | "first_order_only"
  | "no_eligible_items"
  | "min_spend_not_met";

export interface CouponResult {
  reason: CouponReason | null;
  discount: number;
  eligible: boolean[];
  freeShipping: boolean;
  shippingCap: number | null;
  shortfall: number;
}

export function normalizeCode(raw: string): string | null {
  const code = raw.normalize("NFKC").replace(/\s+/g, "").toUpperCase();
  return /^[A-Z0-9_-]{3,32}$/.test(code) ? code : null;
}

function covers(scope: Scope, item: ItemRef): boolean {
  return scope.products.includes(item.productId) || item.categoryIds.some((c) => scope.categories.includes(c));
}

export function evaluateCoupon(coupon: Coupon, items: ItemRef[], customer: CustomerContext, now: number): CouponResult {
  const reject = (reason: CouponReason, shortfall = 0): CouponResult => ({
    reason, discount: 0, eligible: [], freeShipping: false, shippingCap: null, shortfall,
  });
  if (!coupon.active) return reject("inactive");
  if (coupon.startsAt !== null && now < coupon.startsAt) return reject("not_started");
  if (coupon.endsAt !== null && now >= coupon.endsAt) return reject("expired");
  if (coupon.limitTotal !== null && coupon.timesUsed >= coupon.limitTotal) return reject("usage_limit_reached");
  if (coupon.limitPerCustomer !== null && customer.usesOfCoupon >= coupon.limitPerCustomer)
    return reject("customer_limit_reached");
  if (coupon.firstOrderOnly && customer.priorPaidOrders > 0) return reject("first_order_only");

  const noInclude = coupon.include.products.length === 0 && coupon.include.categories.length === 0;
  const eligible = items.map((item) => (noInclude || covers(coupon.include, item)) && !covers(coupon.exclude, item));
  const base = items.reduce((acc, item, i) => (eligible[i] ? acc + item.subtotal : acc), 0);
  if (base === 0) return reject("no_eligible_items");
  if (base < coupon.minSpend) return reject("min_spend_not_met", coupon.minSpend - base);

  if (coupon.kind === "free_shipping")
    return { reason: null, discount: 0, eligible, freeShipping: true, shippingCap: coupon.maxDiscount, shortfall: 0 };
  let discount = coupon.kind === "percent" ? percentFloor(base, coupon.value) : coupon.value;
  if (coupon.maxDiscount !== null) discount = Math.min(discount, coupon.maxDiscount);
  return { reason: null, discount: Math.min(discount, base), eligible, freeShipping: false, shippingCap: null, shortfall: 0 };
}

// ---- Pricing ------------------------------------------------------------------

export interface PriceLine {
  variantId: number;
  productId: number;
  quantity: number;
  base: number;
  compareAt: number | null;
  scheduled: { amount: number; startsAt: number; endsAt: number } | null;
  categoryIds: number[];
}

export interface PricedLine {
  variantId: number;
  quantity: number;
  unit: number;
  compareAt: number | null;
  subtotal: number;
  discount: number;
  total: number;
}

export interface Quote {
  lines: PricedLine[];
  subtotal: number;
  discount: number;
  shipping: number; // after any free shipping
  shippingDiscount: number;
  tax: number;
  taxInclusive: boolean;
  total: number;
  couponCode: string | null;
  couponRejection: CouponReason | null;
  couponShortfall: number;
}

export function unitPrice(
  line: Pick<PriceLine, "base" | "compareAt" | "scheduled">,
  now: number,
): { price: number; compareAt: number | null } {
  let price = line.base;
  let compareAt = line.compareAt;
  const s = line.scheduled;
  if (s && s.startsAt <= now && now < s.endsAt) {
    price = s.amount;
    compareAt = Math.max(compareAt ?? 0, line.base);
  }
  if (compareAt !== null && compareAt <= price) compareAt = null;
  return { price, compareAt };
}

export interface QuoteOptions {
  now: number;
  tax: { rate: number; inclusive: boolean };
  shipping: { price: number; freeFrom: number | null } | null;
  coupon: Coupon | null;
  customer?: CustomerContext;
}

export function quote(lines: PriceLine[], options: QuoteOptions): Quote {
  const { now, tax, shipping, coupon, customer = { usesOfCoupon: 0, priorPaidOrders: 0 } } = options;
  const prices = lines.map((line) => unitPrice(line, now));
  const subtotals = lines.map((line, i) => prices[i]!.price * line.quantity);
  const subtotal = subtotals.reduce((a, b) => a + b, 0);

  let discounts = lines.map(() => 0);
  let couponCode: string | null = null;
  let couponRejection: CouponReason | null = null;
  let couponShortfall = 0;
  let couponFreeShipping = false;
  let shippingCap: number | null = null;
  if (coupon) {
    const refs = lines.map((line, i) => ({
      productId: line.productId, subtotal: subtotals[i]!, categoryIds: line.categoryIds,
    }));
    const result = evaluateCoupon(coupon, refs, customer, now);
    if (result.reason === null) {
      couponCode = coupon.code;
      couponFreeShipping = result.freeShipping;
      shippingCap = result.shippingCap;
      discounts = allocate(result.discount, subtotals.map((s, i) => (result.eligible[i] ? s : 0)));
    } else {
      couponRejection = result.reason;
      couponShortfall = result.shortfall;
    }
  }
  const discount = discounts.reduce((a, b) => a + b, 0);
  const merchandise = subtotal - discount;

  const shippingPrice = shipping?.price ?? 0;
  let shippingDiscount = 0;
  if (shipping) {
    if (shipping.freeFrom !== null && merchandise >= shipping.freeFrom) shippingDiscount = shippingPrice;
    else if (couponFreeShipping) shippingDiscount = Math.min(shippingPrice, shippingCap ?? shippingPrice);
  }
  const shippingDue = shippingPrice - shippingDiscount;

  const taxAmount = tax.inclusive
    ? divideHalfUp(merchandise * tax.rate, 10000 + tax.rate)
    : divideHalfUp(merchandise * tax.rate, 10000);
  const total = merchandise + shippingDue + (tax.inclusive ? 0 : taxAmount);

  return {
    lines: lines.map((line, i) => ({
      variantId: line.variantId,
      quantity: line.quantity,
      unit: prices[i]!.price,
      compareAt: prices[i]!.compareAt,
      subtotal: subtotals[i]!,
      discount: discounts[i]!,
      total: subtotals[i]! - discounts[i]!,
    })),
    subtotal, discount, shipping: shippingDue, shippingDiscount,
    tax: taxAmount, taxInclusive: tax.inclusive, total,
    couponCode, couponRejection, couponShortfall,
  };
}

// ---- Orders -------------------------------------------------------------------

export type OrderStatus =
  | "pending_payment" | "paid" | "needs_review" | "processing" | "shipped"
  | "delivered" | "completed" | "cancelled" | "expired" | "refunded";

export const TRANSITIONS: Record<OrderStatus, OrderStatus[]> = {
  pending_payment: ["paid", "expired", "cancelled", "needs_review"],
  paid: ["processing", "cancelled", "needs_review", "refunded"],
  needs_review: ["processing", "cancelled", "refunded"],
  processing: ["shipped", "cancelled", "refunded"],
  shipped: ["delivered", "refunded"],
  delivered: ["completed", "refunded"],
  completed: ["refunded"],
  expired: ["paid", "needs_review"],
  cancelled: ["needs_review"],
  refunded: [],
};

export const canMove = (from: OrderStatus, to: OrderStatus): boolean => TRANSITIONS[from].includes(to);

// ---- Roles (mirrors app/modules/identity/permissions.py) ------------------------

export const ALL_PERMISSIONS = [
  "catalog:read", "catalog:write", "inventory:read", "inventory:adjust", "orders:read", "orders:note",
  "orders:fulfil", "orders:cancel", "orders:refund", "returns:review", "customers:read",
  "customers:read_pii", "promotions:write", "content:write", "theme:publish", "marketing:configure",
  "shipping:write", "settings:write", "payments:configure", "store:maintenance", "users:manage",
  "roles:manage", "audit:read", "reports:read", "exports:run",
] as const;

export type Permission = (typeof ALL_PERMISSIONS)[number];

const OWNER_ONLY: Permission[] = ["payments:configure", "store:maintenance", "users:manage", "roles:manage"];

export const ROLE_PERMISSIONS = {
  owner: [...ALL_PERMISSIONS],
  store_admin: ALL_PERMISSIONS.filter((p) => !OWNER_ONLY.includes(p)),
  catalog_manager: ["catalog:read", "catalog:write", "inventory:read", "inventory:adjust"],
  marketing_manager: ["catalog:read", "content:write", "promotions:write", "marketing:configure", "reports:read"],
  fulfillment: ["orders:read", "orders:fulfil", "orders:note", "inventory:read"],
  support: ["orders:read", "orders:note", "customers:read", "returns:review"],
  analyst: ["reports:read"],
} satisfies Record<string, Permission[]>;

export type Role = keyof typeof ROLE_PERMISSIONS;

export const can = (role: Role, permission: Permission): boolean =>
  (ROLE_PERMISSIONS[role] as Permission[]).includes(permission);

// ---- Theme tokens (mirrors app/modules/settings/theme.py) -----------------------

export const DEFAULT_TOKENS = {
  background: "#F6F5FE",
  surface: "#FFFFFF",
  foreground: "#17153B",
  muted: "#56547C",
  primary: "#2F2DAA",
  "primary-foreground": "#FFFFFF",
  border: "#E1DFF3",
  input: "#77759E",
  focus: "#C2255C",
  success: "#1B6B45",
  warning: "#7A5200",
  danger: "#B3261E",
  info: "#1F5A87",
  "accent-1": "#FFC93C",
  "accent-2": "#FF9DBD",
  "accent-3": "#8EE0B4",
};

export type TokenName = keyof typeof DEFAULT_TOKENS;
export type Tokens = Record<TokenName, string>;

export const CONTRAST_PAIRS: [TokenName, TokenName, number][] = [
  ["foreground", "background", 4.5], ["foreground", "surface", 4.5], ["muted", "background", 4.5],
  ["muted", "surface", 4.5], ["primary-foreground", "primary", 4.5], ["success", "background", 4.5],
  ["warning", "background", 4.5], ["danger", "background", 4.5], ["info", "background", 4.5],
  ["input", "background", 3], ["focus", "background", 3], ["primary", "background", 4.5],
  ["foreground", "accent-1", 4.5], ["foreground", "accent-2", 4.5], ["foreground", "accent-3", 4.5],
  ["accent-1", "primary", 3],
];

export const isHexColor = (value: string): boolean => /^#[0-9A-Fa-f]{6}$/.test(value);

function luminance(color: string): number {
  const channel = (value: number) => {
    const c = value / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  };
  const [r, g, b] = [1, 3, 5].map((i) => channel(parseInt(color.slice(i, i + 2), 16)));
  return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!;
}

export function contrastRatio(first: string, second: string): number {
  const [high, low] = [luminance(first), luminance(second)].sort((a, b) => b - a);
  return (high! + 0.05) / (low! + 0.05);
}

export function contrastReport(tokens: Tokens) {
  return CONTRAST_PAIRS.map(([fg, bg, required]) => {
    const ratio = contrastRatio(tokens[fg], tokens[bg]);
    return { fg, bg, required, ratio: Math.round(ratio * 100) / 100, passes: ratio >= required };
  });
}

// Shared pieces: language helpers, icons, dialogs, fields and toasts.

import { useEffect, useId, useLayoutEffect, useRef, useState, useSyncExternalStore } from "react";
import { flushSync } from "react-dom";
import { motionOn } from "./motion";
import type { CouponError } from "./store";
import { useStore } from "./store";
import type { OrderStatus } from "./domain";
import type { Text } from "./data";

export function useI18n() {
  const { locale } = useStore();
  const tag = locale === "id" ? "id-ID" : "en-GB";
  const t = (id: string, en: string): string => (locale === "id" ? id : en);
  const money = (amount: number): string =>
    new Intl.NumberFormat(locale === "id" ? "id-ID" : "en-ID", {
      style: "currency", currency: "IDR", minimumFractionDigits: 0, maximumFractionDigits: 0,
    }).format(amount);
  const when = (ms: number): string =>
    `${new Intl.DateTimeFormat(tag, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Jakarta" }).format(ms)} WIB`;
  const clock = (ms: number): string =>
    `${new Intl.DateTimeFormat(tag, { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Jakarta" }).format(ms)} WIB`;
  const day = (ms: number): string =>
    new Intl.DateTimeFormat(tag, { day: "numeric", month: "long", year: "numeric", timeZone: "Asia/Jakarta" }).format(ms);
  const pick = (text: Text): string => text[locale];
  return { locale, t, money, when, clock, day, pick };
}

export const STATUS_LABEL: Record<OrderStatus, Text> = {
  pending_payment: { id: "Menunggu pembayaran", en: "Awaiting payment" },
  paid: { id: "Dibayar", en: "Paid" },
  needs_review: { id: "Perlu ditinjau", en: "Needs review" },
  processing: { id: "Dikemas", en: "Packing" },
  shipped: { id: "Dikirim", en: "Shipped" },
  delivered: { id: "Diterima", en: "Delivered" },
  completed: { id: "Selesai", en: "Completed" },
  cancelled: { id: "Dibatalkan", en: "Cancelled" },
  expired: { id: "Kedaluwarsa", en: "Expired" },
  refunded: { id: "Dana dikembalikan", en: "Refunded" },
};

const STATUS_TONE: Record<OrderStatus, "info" | "success" | "warning" | "danger" | "plain"> = {
  pending_payment: "warning", paid: "info", needs_review: "danger", processing: "info", shipped: "info",
  delivered: "success", completed: "success", cancelled: "plain", expired: "plain", refunded: "plain",
};

export function StatusBadge({ status }: { status: OrderStatus }) {
  const { pick } = useI18n();
  return <span className={`badge badge-${STATUS_TONE[status]}`}>{pick(STATUS_LABEL[status])}</span>;
}

export function useCouponMessage() {
  const { t, money } = useI18n();
  return (reason: CouponError, shortfall: number): string => {
    switch (reason) {
      case "bad_format": return t("Kode berisi 3–32 huruf atau angka.", "A code is 3–32 letters or numbers.");
      case "not_found": return t("Kode ini tidak kami kenal. Periksa ejaannya.", "We don't recognise this code. Check the spelling.");
      case "inactive": return t("Voucher ini sedang tidak aktif.", "This voucher is switched off.");
      case "not_started": return t("Voucher ini belum berlaku.", "This voucher isn't valid yet.");
      case "expired": return t("Voucher ini sudah berakhir.", "This voucher has ended.");
      case "usage_limit_reached": return t("Kuota voucher ini sudah habis.", "This voucher has been fully used.");
      case "customer_limit_reached": return t("Anda sudah memakai voucher ini sebanyak yang diizinkan.", "You've used this voucher as often as allowed.");
      case "first_order_only": return t("Voucher ini hanya untuk pesanan pertama.", "This voucher is for first orders only.");
      case "no_eligible_items": return t("Tidak ada barang di keranjang yang bisa memakai voucher ini.", "Nothing in your cart qualifies for this voucher.");
      case "min_spend_not_met":
        return t(`Tambah belanja ${money(shortfall)} lagi untuk memakai voucher ini.`, `Add ${money(shortfall)} more to use this voucher.`);
    }
  };
}

const ICONS: Record<string, string> = {
  menu: "M3 6h18M3 12h18M3 18h18",
  search: "M11 4a7 7 0 100 14 7 7 0 000-14zM20 20l-4-4",
  bag: "M5 8h14l-1 12H6zM9 8V6a3 3 0 016 0v2",
  user: "M12 4a4 4 0 100 8 4 4 0 000-8zM4 20c1.500-4 4.500-6 8-6s6.500 2 8 6",
  close: "M6 6l12 12M18 6L6 18",
  plus: "M12 5v14M5 12h14",
  minus: "M5 12h14",
  left: "M15 5l-7 7 7 7",
  right: "M9 5l7 7-7 7",
  check: "M5 12.500l4.500 4.500L19 7",
  pause: "M9 6v12M15 6v12",
  play: "M8 5.500l10 6.500-10 6.500z",
  filter: "M4 7h16M7 12h10M10 17h4",
  home: "M4 11l8-7 8 7M6 9.500V20h12V9.500M10 20v-6h4v6",
  receipt: "M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6",
  shirt: "M8 4L3 8l2.500 4L7 11v9h10v-9l1.500 1L21 8l-5-4c-1 2-7 2-8 0z",
  box: "M4 8l8-4 8 4v8l-8 4-8-4zM4 8l8 4 8-4M12 12v8",
  ticket: "M3 7h18v3.500a1.500 1.500 0 000 3V17H3v-3.500a1.500 1.500 0 000-3zM14 7v2M14 11v2M14 15v2",
  drop: "M12 3c4 5 6 8 6 11a6 6 0 01-12 0c0-3 2-6 6-11z",
  store: "M4 9l1.500-5h13L20 9M4 9a2.700 2.700 0 005.300 0 2.700 2.700 0 005.400 0A2.700 2.700 0 0020 9M5.500 12v8h13v-8M10 20v-5h4v5",
  clock: "M12 4a8 8 0 100 16 8 8 0 000-16zM12 8v4l3 2",
  external: "M14 4h6v6M20 4l-9 9M18 14v6H4V6h6",
  alert: "M12 4l9 16H3zM12 10v4M12 17v.200",
  truck: "M3 6h11v10H3zM14 10h4l3 3v3h-7zM7 16a2 2 0 100 4 2 2 0 000-4zM17 16a2 2 0 100 4 2 2 0 000-4z",
  pencil: "M4 20l1-4L16 5l3 3L8 19z",
};

export function Icon({ name }: { name: keyof typeof ICONS }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.600" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={ICONS[name]} />
    </svg>
  );
}

/** Native modal dialog: focus stays inside, Escape closes, focus returns to the opener. */
export function Dialog({ title, onClose, children, footer, side }: {
  title: string; onClose: () => void; children: any; footer?: any; side?: "right" | "left";
}) {
  const ref = useRef<HTMLDialogElement | null>(null);
  const titleId = useId();
  const { t } = useI18n();
  useLayoutEffect(() => {
    const node = ref.current!;
    const opener = document.activeElement as HTMLElement | null;
    if (!node.open) node.showModal();
    return () => {
      const held = node.contains(document.activeElement);
      node.close();
      if (held && opener?.isConnected) opener.focus();
    };
  }, []);
  return (
    <dialog
      ref={ref} className={side ? `drawer drawer-${side}` : "modal"} aria-labelledby={titleId}
      onCancel={(e) => { e.preventDefault(); onClose(); }}
      onClick={(e) => { if (e.target === ref.current) onClose(); }}
    >
      <div className="dialog-frame">
        <header className="dialog-head">
          <h2 id={titleId}>{title}</h2>
          <button type="button" className="icon-button" onClick={onClose} aria-label={t("Tutup", "Close")}>
            <Icon name="close" />
          </button>
        </header>
        <div className="dialog-body">{children}</div>
        {footer && <footer className="dialog-foot">{footer}</footer>}
      </div>
    </dialog>
  );
}

export function Field({ id, label, error, hint, ...input }: {
  id: string; label: string; error?: string; hint?: string; [key: string]: any;
}) {
  const describedBy = error ? `${id}-error` : hint ? `${id}-hint` : undefined;
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input id={id} name={id} aria-invalid={error ? true : undefined} aria-describedby={describedBy} {...input} />
      {hint && !error && <p className="hint" id={`${id}-hint`}>{hint}</p>}
      {error && <p className="error" id={`${id}-error`}>{error}</p>}
    </div>
  );
}

export function Stepper({ value, max, onChange, label }: { value: number; max: number; onChange: (n: number) => void; label: string }) {
  const { t } = useI18n();
  return (
    <div className="stepper" role="group" aria-label={label}>
      <button type="button" onClick={() => onChange(value - 1)} disabled={value <= 1} aria-label={t("Kurangi jumlah", "Decrease quantity")}><Icon name="minus" /></button>
      <output aria-live="polite">{value}</output>
      <button type="button" onClick={() => onChange(value + 1)} disabled={value >= max} aria-label={t("Tambah jumlah", "Increase quantity")}><Icon name="plus" /></button>
    </div>
  );
}

// ---- Toasts -----------------------------------------------------------------------

let message = "";
let timer: ReturnType<typeof setTimeout> | undefined;
const watchers = new Set<() => void>();

export function toast(text: string): void {
  message = text;
  clearTimeout(timer);
  timer = setTimeout(() => { message = ""; watchers.forEach((w) => w()); }, 3500);
  watchers.forEach((w) => w());
}

export function Toaster() {
  const text = useSyncExternalStore(
    (w) => { watchers.add(w); return () => watchers.delete(w); },
    () => message,
  );
  const region = useRef<HTMLDivElement | null>(null);
  // As a popover the message sits above an open dialog instead of behind it.
  useEffect(() => {
    const node = region.current as any;
    if (!node?.showPopover) return;
    if (node.matches(":popover-open")) node.hidePopover();
    if (text) node.showPopover();
  }, [text]);
  return <div className="toast-region" ref={region} popover="manual" role="status" aria-live="polite">{text && <p className="toast">{text}</p>}</div>;
}

// ---- Routing: plain "#name" addresses only -----------------------------------------

export const go = (route: string): void => {
  if (location.hash === `#${route}`) window.scrollTo(0, 0);
  else location.hash = route;
};

export function useRoute(): string {
  const [route, setRoute] = useState(() => location.hash.slice(1));
  useEffect(() => {
    const onChange = () => {
      const show = () => { setRoute(location.hash.slice(1)); window.scrollTo(0, 0); };
      const doc = document as any;
      // Where the browser can, the old page fades into the new one and a tapped garment travels with it.
      if (!doc.startViewTransition || !motionOn() || document.querySelector("dialog[open]")) { show(); return; }
      const change = doc.startViewTransition(() => flushSync(show));
      // A second tap cancels the first transition; that is not an error.
      for (const step of [change.ready, change.finished, change.updateCallbackDone]) step.catch(() => {});
    };
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}

/** Re-render on an interval, for countdowns. */
export function useNow(every = 1000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), every);
    return () => clearInterval(id);
  }, [every]);
  return now;
}

// Pieces the admin screens share.

import type { Role } from "../domain";
import type { AdminResult } from "../store";
import { Icon, toast, useI18n } from "../ui";

export const ROLE_NAMES: Record<Role, [string, string]> = {
  owner: ["Pemilik", "Owner"],
  store_admin: ["Admin toko", "Store admin"],
  catalog_manager: ["Pengelola katalog", "Catalog manager"],
  marketing_manager: ["Pemasaran", "Marketing"],
  fulfillment: ["Pengiriman", "Fulfilment"],
  support: ["Layanan pelanggan", "Support"],
  analyst: ["Analis", "Analyst"],
};

export function useAdminMessage() {
  const { t } = useI18n();
  return (result: AdminResult, done: string): boolean => {
    const errors: Record<Exclude<AdminResult, "ok">, string> = {
      denied: t("Peran ini tidak boleh melakukan itu.", "This role isn't allowed to do that."),
      invalid: t("Periksa isian: ada nilai yang tidak bisa diterima.", "Check the form: a value can't be accepted."),
      illegal: t("Status pesanan tidak bisa diubah seperti itu.", "The order can't move to that status."),
      below_reserved: t("Stok tidak cukup: sebagian sedang dipesan atau sudah habis.", "Not enough stock: some is reserved or sold out."),
      duplicate: t("Sudah ada dengan nama atau kode itu.", "That name or code already exists."),
      tracking: t("Isi nomor resi sebelum menandai dikirim.", "Enter a tracking number before marking it shipped."),
    };
    toast(result === "ok" ? done : errors[result]);
    return result === "ok";
  };
}

export const mask = (text: string): string => text.split(" ").map((w) => (w ? `${w[0]}${"•".repeat(Math.min(4, w.length - 1))}` : w)).join(" ");

export function PageHead({ title, note, children }: { title: string; note?: string; children?: any }) {
  return (
    <header className="page-head">
      <div><h1>{title}</h1>{note && <p>{note}</p>}</div>
      {children && <div className="page-actions">{children}</div>}
    </header>
  );
}

/** Views of one list. Each has its own address, so Back works and Overview can link to it. */
export function Tabs({ base, current, label, items }: {
  base: string; current: string; label: string; items: { id: string; name: string; count: number }[];
}) {
  return (
    <nav className="tabs" aria-label={label}>
      {items.map((i) => (
        <a key={i.id} href={`#${base}${i.id && `-${i.id}`}`} aria-current={i.id === current ? "true" : undefined}>{i.name} <span>{i.count}</span></a>
      ))}
    </nav>
  );
}

export function Search({ id, value, onChange, label, placeholder }: {
  id: string; value: string; onChange: (value: string) => void; label: string; placeholder: string;
}) {
  return (
    <label className="search-box" htmlFor={id}>
      <span className="visually-hidden">{label}</span>
      <Icon name="search" />
      <input id={id} type="search" value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} />
    </label>
  );
}

export function Switch({ id, checked, onChange, label, showLabel, disabled }: {
  id: string; checked: boolean; onChange: (on: boolean) => void; label: string; showLabel?: string; disabled?: boolean;
}) {
  return (
    <label className="switch" htmlFor={id}>
      <input id={id} type="checkbox" role="switch" aria-label={label} checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
      {showLabel && <span aria-hidden="true">{showLabel}</span>}
    </label>
  );
}

export function Nothing({ children }: { children: any }) {
  return <p className="nothing">{children}</p>;
}

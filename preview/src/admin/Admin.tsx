// Admin area of the preview. Buttons are hidden by role for clarity; the real
// permission check belongs to the API (app/modules/identity/permissions.py).

import { useState } from "react";
import { can, type Permission, type Role } from "../domain";
import { openAdmin, setRole, useStore } from "../store";
import { LanguageSwitch } from "../store/Shell";
import { Dialog, Icon, useI18n } from "../ui";
import { InventoryAdmin, ProductsAdmin } from "./Catalog";
import { OrdersAdmin } from "./Orders";
import { Overview } from "./Overview";
import { AuditLog, StoreSettings, ThemeEditor, Vouchers } from "./Settings";
import { ROLE_NAMES } from "./shared";

const SECTIONS: { route: string; id: string; en: string; icon: string; needs: Permission | null }[] = [
  { route: "admin", id: "Ringkasan", en: "Overview", icon: "home", needs: null },
  { route: "admin-orders", id: "Pesanan", en: "Orders", icon: "receipt", needs: "orders:read" },
  { route: "admin-products", id: "Produk", en: "Products", icon: "shirt", needs: "catalog:read" },
  { route: "admin-inventory", id: "Stok", en: "Inventory", icon: "box", needs: "inventory:read" },
  { route: "admin-vouchers", id: "Voucher", en: "Vouchers", icon: "ticket", needs: "promotions:write" },
  { route: "admin-theme", id: "Tema", en: "Theme", icon: "drop", needs: "theme:publish" },
  { route: "admin-store", id: "Toko", en: "Store", icon: "store", needs: "settings:write" },
  { route: "admin-audit", id: "Log audit", en: "Audit log", icon: "clock", needs: "audit:read" },
];

export function Admin({ route }: { route: string }) {
  const state = useStore();
  const { t, locale } = useI18n();
  const [more, setMore] = useState(false);

  if (!state.adminOpen) {
    return (
      <div className="admin-gate">
        <div className="gate-card">
          <p className="wordmark">LABEL 01</p>
          <h1>{t("Area admin", "Admin area")}</h1>
          <p>{t("Pratinjau ini membukanya tanpa login. Di versi produksi setiap staf wajib masuk dengan kata sandi dan kode dari aplikasi autentikator (MFA), dengan izin sesuai perannya.", "The preview opens it without signing in. In production every staff member signs in with a password and an authenticator code (MFA), limited to their role.")}</p>
          <button type="button" className="button primary wide" onClick={() => openAdmin(true)}>{t("Buka pratinjau admin", "Open the admin preview")}</button>
          <a className="button secondary wide" href="#home">{t("Kembali ke toko", "Back to the store")}</a>
        </div>
      </div>
    );
  }

  const role = state.role;
  const permitted = SECTIONS.filter((s) => s.needs === null || can(role, s.needs));
  const wanted = SECTIONS.slice(1).find((s) => route === s.route || route.startsWith(`${s.route}-`)) ?? SECTIONS[0]!;
  const view = route.slice(wanted.route.length + 1);
  const allowed = permitted.includes(wanted);
  const waiting = state.orders.filter((o) => ["needs_review", "paid", "processing"].includes(o.status)).length;
  const current = (s: { route: string }) => (wanted.route === s.route ? "page" : undefined);
  // Phones have room for four sections; the rest open from "More".
  const first = permitted.slice(0, 4);

  return (
    <div className="admin">
      <div className="admin-side">
        <p className="admin-brand">LABEL 01</p>
        <nav className="admin-nav" aria-label={t("Admin", "Admin")}>
          {permitted.map((s) => (
            <a key={s.route} href={`#${s.route}`} aria-current={current(s)} className={first.includes(s) ? undefined : "extra"}>
              <Icon name={s.icon} />
              <span>{s[locale]}</span>
              {s.route === "admin-orders" && waiting > 0 && <b aria-label={t(`${waiting} perlu dikerjakan`, `${waiting} waiting`)}>{waiting}</b>}
            </a>
          ))}
          <button type="button" className={first.includes(wanted) ? undefined : "on"} aria-haspopup="dialog" onClick={() => setMore(true)}><Icon name="menu" /><span>{t("Lainnya", "More")}</span></button>
        </nav>
        <a className="side-link" href="#home"><Icon name="external" /><span>{t("Lihat toko", "View store")}</span></a>
      </div>
      <div className="admin-main">
        <header className="admin-top">
          <p className="admin-brand">LABEL 01</p>
          <p className="sample">{t("Data contoh", "Sample data")}</p>
          <label htmlFor="role">
            <span>{t("Lihat sebagai", "View as")}</span>
            <select id="role" value={role} onChange={(e) => setRole(e.target.value as Role)}>
              {(Object.keys(ROLE_NAMES) as Role[]).map((r) => <option key={r} value={r}>{ROLE_NAMES[r][locale === "id" ? 0 : 1]}</option>)}
            </select>
          </label>
          <LanguageSwitch />
        </header>
        <div className="admin-body">
          {!allowed ? (
            <div className="panel">
              <h1>{wanted[locale]}</h1>
              <p>{t("Peran ini tidak punya akses ke halaman ini.", "This role has no access to this page.")}</p>
            </div>
          ) : wanted.route === "admin-orders" ? <OrdersAdmin view={view} />
            : wanted.route === "admin-products" ? <ProductsAdmin />
            : wanted.route === "admin-inventory" ? <InventoryAdmin view={view} />
            : wanted.route === "admin-vouchers" ? <Vouchers />
            : wanted.route === "admin-theme" ? <ThemeEditor />
            : wanted.route === "admin-store" ? <StoreSettings />
            : wanted.route === "admin-audit" ? <AuditLog />
            : <Overview />}
        </div>
      </div>
      {more && (
        <Dialog title={t("Menu admin", "Admin menu")} side="left" onClose={() => setMore(false)}>
          <nav className="more-list" aria-label={t("Semua bagian", "All sections")}>
            {permitted.map((s) => <a key={s.route} href={`#${s.route}`} aria-current={current(s)} onClick={() => setMore(false)}><Icon name={s.icon} />{s[locale]}</a>)}
            <a href="#home"><Icon name="external" />{t("Lihat toko", "View store")}</a>
          </nav>
          <LanguageSwitch />
        </Dialog>
      )}
    </div>
  );
}

import { useState } from "react";
import { ProductArt } from "../art";
import { can, contrastReport, DEFAULT_TOKENS, isHexColor, type Coupon, type TokenName, type Tokens } from "../domain";
import {
  createCoupon, discardThemeDraft, publishTheme, rollbackTheme, saveSettings, saveThemeDraft, setCouponActive, useStore,
} from "../store";
import { CATEGORIES } from "../data";
import { Dialog, Field, Icon, useI18n } from "../ui";
import { Nothing, PageHead, ROLE_NAMES, Switch, useAdminMessage } from "./shared";

export function Vouchers() {
  const { coupons } = useStore();
  const { t, money, day } = useI18n();
  const report = useAdminMessage();
  const [adding, setAdding] = useState(false);
  const worth = (c: Coupon) =>
    c.kind === "percent" ? [`${c.value / 100}%`, c.maxDiscount ? t(`maks ${money(c.maxDiscount)}`, `max ${money(c.maxDiscount)}`) : t("potongan", "off")]
      : c.kind === "fixed" ? [money(c.value), t("potongan", "off")]
      : [t("Ongkir", "Delivery"), c.maxDiscount ? t(`gratis s.d. ${money(c.maxDiscount)}`, `free up to ${money(c.maxDiscount)}`) : t("gratis", "free")];
  return (
    <>
      <PageHead title={t("Voucher", "Vouchers")} note={t("Satu voucher per pesanan. Kuota ditahan saat checkout dan kembali kalau pesanan kedaluwarsa.", "One voucher per order. A use is held at checkout and given back if the order expires.")}>
        <button type="button" className="button primary" onClick={() => setAdding(true)}><Icon name="plus" />{t("Buat voucher", "New voucher")}</button>
      </PageHead>
      <ul className="tickets">
        {coupons.map((c) => {
          const ended = c.endsAt !== null && c.endsAt < Date.now();
          const [big, small] = worth(c);
          const rules = [
            c.minSpend ? t(`Belanja minimal ${money(c.minSpend)}`, `Minimum spend ${money(c.minSpend)}`) : t("Tanpa minimal belanja", "No minimum spend"),
            c.firstOrderOnly && t("Khusus pesanan pertama", "First order only"),
            c.include.categories.length > 0 && t(`Hanya ${c.include.categories.map((id) => CATEGORIES.find((x) => x.id === id)?.name.id).join(", ")}`, `Only ${c.include.categories.map((id) => CATEGORIES.find((x) => x.id === id)?.name.en).join(", ")}`),
            c.limitPerCustomer && t(`${c.limitPerCustomer}× per pelanggan`, `${c.limitPerCustomer}× per customer`),
            c.endsAt && `${ended ? t("Berakhir", "Ended") : t("Sampai", "Until")} ${day(c.endsAt - 1)}`,
          ].filter(Boolean) as string[];
          return (
            <li key={c.code} className={`ticket ${c.kind}${c.active && !ended ? "" : " off"}`}>
              <p className="ticket-worth"><strong>{big}</strong><span>{small}</span></p>
              <div className="ticket-body">
                <div className="ticket-head">
                  <h2>{c.code}</h2>
                  {ended ? <span className="badge badge-plain">{t("Berakhir", "Ended")}</span>
                    : <Switch id={`active-${c.code}`} checked={c.active} label={t(`Voucher ${c.code} aktif`, `Voucher ${c.code} active`)} onChange={(on) => report(setCouponActive(c.code, on), t("Voucher diperbarui.", "Voucher updated."))} />}
                </div>
                <p>{rules.join(". ")}.</p>
                <p className="ticket-use">
                  {c.limitTotal ? t(`${c.timesUsed} dari ${c.limitTotal} terpakai`, `${c.timesUsed} of ${c.limitTotal} used`) : t(`${c.timesUsed} kali dipakai, tanpa batas kuota`, `Used ${c.timesUsed} times, no total limit`)}
                  {c.limitTotal && <span className="meter" aria-hidden="true"><i style={{ width: `${Math.min(100, (c.timesUsed / c.limitTotal) * 100)}%` }} /></span>}
                </p>
              </div>
            </li>
          );
        })}
      </ul>
      {adding && <NewVoucher onClose={() => setAdding(false)} />}
    </>
  );
}

function NewVoucher({ onClose }: { onClose: () => void }) {
  const { t } = useI18n();
  const report = useAdminMessage();
  const [form, setForm] = useState({ code: "", kind: "percent" as Coupon["kind"], value: "10", minSpend: "0", maxDiscount: "", limitTotal: "", limitPerCustomer: "1" });
  const field = (key: keyof typeof form) => ({ value: form[key], onChange: (e: any) => setForm((f) => ({ ...f, [key]: e.target.value })) });
  const optional = (v: string) => (v.trim() === "" ? null : Number(v));
  const save = (e: any) => {
    e.preventDefault();
    const result = createCoupon({
      code: form.code, kind: form.kind, value: Number(form.value), minSpend: Number(form.minSpend || 0),
      maxDiscount: optional(form.maxDiscount), limitTotal: optional(form.limitTotal), limitPerCustomer: optional(form.limitPerCustomer),
    });
    if (report(result, t("Voucher dibuat.", "Voucher created."))) onClose();
  };
  return (
    <Dialog title={t("Buat voucher", "New voucher")} side="right" onClose={onClose}>
      <form onSubmit={save} noValidate>
        <Field id="v-code" label={t("Kode", "Code")} autoCapitalize="characters" hint={t("3–32 huruf, angka, - atau _.", "3–32 letters, digits, - or _.")} {...field("code")} />
        <label className="field" htmlFor="v-kind"><span>{t("Jenis", "Type")}</span>
          <select id="v-kind" {...field("kind")}>
            <option value="percent">{t("Persen", "Percentage")}</option>
            <option value="fixed">{t("Potongan tetap", "Fixed amount")}</option>
            <option value="free_shipping">{t("Gratis ongkir", "Free delivery")}</option>
          </select>
        </label>
        {form.kind !== "free_shipping" && <Field id="v-value" type="number" inputMode="numeric" label={form.kind === "percent" ? t("Persen (1–100)", "Percent (1–100)") : t("Potongan (Rupiah)", "Amount (rupiah)")} {...field("value")} />}
        <Field id="v-min" type="number" inputMode="numeric" label={t("Minimal belanja", "Minimum spend")} {...field("minSpend")} />
        <div className="two">
          <Field id="v-max" type="number" inputMode="numeric" label={t("Maks. potongan", "Max discount")} {...field("maxDiscount")} />
          <Field id="v-total" type="number" inputMode="numeric" label={t("Kuota total", "Total uses")} {...field("limitTotal")} />
          <Field id="v-each" type="number" inputMode="numeric" label={t("Per pelanggan", "Per customer")} {...field("limitPerCustomer")} />
        </div>
        <p className="hint">{t("Kosongkan untuk tanpa batas.", "Leave empty for no limit.")}</p>
        <button type="submit" className="button primary wide">{t("Buat voucher", "Create voucher")}</button>
      </form>
    </Dialog>
  );
}

const TOKEN_NAMES: Record<TokenName, [string, string]> = {
  background: ["Latar", "Background"], surface: ["Permukaan", "Surface"], foreground: ["Teks", "Text"], muted: ["Teks redup", "Muted text"],
  primary: ["Warna utama", "Primary"], "primary-foreground": ["Teks di warna utama", "Text on primary"], border: ["Garis", "Border"],
  input: ["Garis isian", "Field border"], focus: ["Fokus keyboard", "Keyboard focus"], success: ["Berhasil", "Success"],
  warning: ["Peringatan", "Warning"], danger: ["Bahaya", "Danger"], info: ["Info", "Info"],
  "accent-1": ["Aksen 1 (tombol sorot)", "Accent 1 (highlight)"], "accent-2": ["Aksen 2", "Accent 2"], "accent-3": ["Aksen 3", "Accent 3"],
};

const TOKEN_GROUPS: [[string, string], TokenName[]][] = [
  [["Warna merek", "Brand colours"], ["primary", "primary-foreground", "accent-1", "accent-2", "accent-3"]],
  [["Halaman dan teks", "Page and text"], ["background", "surface", "foreground", "muted", "border", "input"]],
  [["Pesan dan fokus", "Messages and focus"], ["focus", "success", "warning", "danger", "info"]],
];

export const tokenStyle = (tokens: Tokens): Record<string, string> =>
  Object.fromEntries(Object.entries(tokens).map(([k, v]) => [`--${k}`, v]));

export function ThemeEditor() {
  const { theme } = useStore();
  const { t, locale, money } = useI18n();
  const report = useAdminMessage();
  const saved = theme.draft ?? theme.published;
  const [work, setWork] = useState<Record<TokenName, string>>(() => ({ ...saved }));
  const [confirm, setConfirm] = useState(false);
  const names = Object.keys(DEFAULT_TOKENS) as TokenName[];
  const invalid = names.filter((n) => !isHexColor(work[n]));
  const usable = Object.fromEntries(names.map((n) => [n, isHexColor(work[n]) ? work[n] : saved[n]])) as Tokens;
  const checks = contrastReport(usable);
  const failing = checks.filter((c) => !c.passes);
  const unsaved = names.some((n) => work[n].toUpperCase() !== saved[n].toUpperCase());
  const lang = locale === "id" ? 0 : 1;

  const publish = () => {
    if (!report(saveThemeDraft(usable), "")) return;
    report(publishTheme(), t("Tema diterbitkan di toko.", "Theme published to the store."));
    setConfirm(false);
  };

  return (
    <>
      <PageHead title={t("Tema toko", "Store theme")} note={t("Ganti warna, lihat hasilnya, lalu terbitkan. Admin tidak ikut berubah.", "Change colours, see the result, then publish. The admin area keeps its own colours.")} />
      <div className="theme-layout">
        <div className="panel">
          {TOKEN_GROUPS.map(([title, group]) => (
            <fieldset key={title[1]} className="token-group">
            <legend>{title[lang]}</legend>
            {group.map((n) => (
            <div className="token" key={n}>
              <input type="color" aria-label={`${TOKEN_NAMES[n][lang]}, ${t("pemilih warna", "picker")}`} id={`pick-${n}`} value={usable[n].toLowerCase()} onChange={(e) => setWork((w) => ({ ...w, [n]: e.target.value.toUpperCase() }))} />
              <label htmlFor={`hex-${n}`}>{TOKEN_NAMES[n][lang]}</label>
              <input id={`hex-${n}`} className="tabular" value={work[n]} maxLength={7} aria-invalid={isHexColor(work[n]) ? undefined : true} onChange={(e) => setWork((w) => ({ ...w, [n]: e.target.value.trim() }))} />
            </div>
            ))}
            </fieldset>
          ))}
          {invalid.length > 0 && <p className="error" role="alert">{t("Tulis warna sebagai #RRGGBB.", "Write colours as #RRGGBB.")}</p>}
        </div>

        <div className="theme-side">
          <h2>{t("Pratinjau draf", "Draft preview")}</h2>
          <div className="theme-preview storefront" style={tokenStyle(usable)}>
            <p className="wordmark">LABEL 01</p>
            <div className="preview-card">
              <span className="card-art"><ProductArt art="shirt" color="natural" seed={1} label="" /></span>
              <p className="card-name">{t("Kemeja Linen", "Linen Shirt")}</p>
              <p className="card-price">{money(429000)}</p>
              <p className="hint">{t("Teks redup untuk keterangan.", "Muted text for notes.")}</p>
              <span className="button primary">{t("Tambah ke keranjang", "Add to cart")}</span>
              <span className="accents" aria-hidden="true"><i /><i /><i /></span>
              <p className="error">{t("Contoh pesan kesalahan.", "Sample error message.")}</p>
            </div>
          </div>
          {/* A new key opens the list by itself as soon as something fails. */}
          <details className="panel contrast-box" key={failing.length ? "fail" : "ok"} open={failing.length > 0}>
          <summary>
            <span className={failing.length ? "badge badge-danger" : "badge badge-success"}>{failing.length ? t("Sulit dibaca", "Hard to read") : t("Mudah dibaca", "Readable")}</span>
            {t(`${checks.length - failing.length} dari ${checks.length} pasangan warna lolos kontras WCAG AA`, `${checks.length - failing.length} of ${checks.length} colour pairs pass WCAG AA contrast`)}
          </summary>
          <ul className="contrast">
            {checks.map((c) => (
              <li key={`${c.fg}-${c.bg}`} className={c.passes ? "" : "fail"}>
                <span>{TOKEN_NAMES[c.fg][lang]} / {TOKEN_NAMES[c.bg][lang]}</span>
                <span className="tabular">{c.ratio.toFixed(2)} : 1</span>
                <span>{c.passes ? t("Lolos", "Pass") : t(`Kurang (min ${c.required})`, `Too low (min ${c.required})`)}</span>
              </li>
            ))}
          </ul>
          </details>
        </div>
      </div>

      <div className="save-bar">
      <p role="status">
        {unsaved ? t("Ada perubahan yang belum disimpan.", "You have unsaved changes.") : theme.draft ? t("Draf tersimpan, belum diterbitkan.", "Draft saved, not yet published.") : t("Sama dengan yang tayang.", "Same as what's live.")}
      </p>
      {confirm ? (
        <div className="confirm" role="alertdialog" aria-label={t("Konfirmasi terbit", "Confirm publishing")}>
          <p>{t(`${failing.length} pasangan warna sulit dibaca. Tetap terbitkan?`, `${failing.length} colour pair(s) are hard to read. Publish anyway?`)}</p>
          <div className="row">
            <button type="button" className="button danger" onClick={publish}>{t("Tetap terbitkan", "Publish anyway")}</button>
            <button type="button" className="button secondary" onClick={() => setConfirm(false)}>{t("Perbaiki dulu", "Fix first")}</button>
          </div>
        </div>
      ) : (
        <div className="row wrap">
          <button type="button" className="button secondary" disabled={invalid.length > 0 || !unsaved} onClick={() => report(saveThemeDraft(usable), t("Draf disimpan.", "Draft saved."))}>{t("Simpan draf", "Save draft")}</button>
          <button type="button" className="button primary" disabled={invalid.length > 0 || (!unsaved && !theme.draft)} onClick={() => (failing.length ? setConfirm(true) : publish())}>{t("Terbitkan", "Publish")}</button>
          <button type="button" className="button secondary" disabled={!unsaved && !theme.draft} onClick={() => { discardThemeDraft(); setWork({ ...theme.published }); }}>{t("Buang draf", "Discard draft")}</button>
          <button type="button" className="button secondary" onClick={() => setWork({ ...DEFAULT_TOKENS })}>{t("Isi warna bawaan", "Use default colours")}</button>
          <button type="button" className="button secondary" disabled={!theme.history.length} onClick={() => { const previous = theme.history[0]!; if (report(rollbackTheme(), t("Tema sebelumnya dipulihkan.", "Previous theme restored."))) setWork({ ...(theme.draft ?? previous) }); }}>{t("Pulihkan versi sebelumnya", "Restore previous version")}</button>
        </div>
      )}
      </div>
    </>
  );
}

export function StoreSettings() {
  const { settings, role } = useStore();
  const { t, locale } = useI18n();
  const report = useAdminMessage();
  const [form, setForm] = useState({
    announcementOn: settings.announcementOn, id: settings.announcement.id, en: settings.announcement.en,
    freeFrom: settings.freeShippingFrom === null ? "" : String(settings.freeShippingFrom),
    qris: String(settings.qrisMinutes), va: String(settings.vaHours), tax: String(settings.taxRate / 100),
  });
  const field = (key: keyof typeof form) => ({ value: form[key], onChange: (e: any) => setForm((f) => ({ ...f, [key]: e.target.value })) });
  const save = (e: any) => {
    e.preventDefault();
    report(saveSettings({
      announcementOn: form.announcementOn, announcement: { id: form.id, en: form.en },
      freeShippingFrom: form.freeFrom.trim() === "" ? null : Number(form.freeFrom),
      qrisMinutes: Number(form.qris), vaHours: Number(form.va), taxRate: Math.round(Number(form.tax) * 100),
    }), t("Pengaturan disimpan.", "Settings saved."));
  };
  return (
    <>
      <PageHead title={t("Pengaturan toko", "Store settings")} />
      <div className="settings-layout">
      <form className="settings-form" onSubmit={save} noValidate>
        <div className="panel">
        <h2>{t("Pengumuman", "Announcement")}</h2>
        <p><Switch id="s-on" checked={form.announcementOn} onChange={(announcementOn) => setForm((f) => ({ ...f, announcementOn }))} label={t("Tampilkan di atas toko", "Show at the top of the store")} showLabel={t("Tampilkan di atas toko", "Show at the top of the store")} /></p>
        <Field id="s-id" label={t("Teks Indonesia", "Indonesian text")} maxLength={120} {...field("id")} />
        <Field id="s-en" label={t("Teks Inggris", "English text")} maxLength={120} {...field("en")} />
        </div>
        <div className="panel">
        <h2>{t("Pengiriman dan pajak", "Delivery and tax")}</h2>
        <Field id="s-free" type="number" inputMode="numeric" label={t("Gratis ongkir mulai (Rupiah)", "Free delivery from (rupiah)")} hint={t("Kosongkan untuk mematikan.", "Leave empty to switch off.")} {...field("freeFrom")} />
        <Field id="s-tax" type="number" inputMode="decimal" label={t("Pajak sudah termasuk harga (%)", "Tax included in prices (%)")} hint={t("Angka contoh. Tentukan bersama konsultan pajak.", "A sample figure. Confirm it with a tax adviser.")} {...field("tax")} />
        </div>
        <div className="panel">
        <h2>{t("Batas waktu bayar", "Payment windows")}</h2>
        <div className="two">
          <Field id="s-qris" type="number" inputMode="numeric" label={t("QRIS (menit, 5–60)", "QRIS (minutes, 5–60)")} {...field("qris")} />
          <Field id="s-va" type="number" inputMode="numeric" label={t("Virtual account (jam, 1–48)", "Virtual account (hours, 1–48)")} {...field("va")} />
        </div>
        </div>
        <button type="submit" className="button primary">{t("Simpan pengaturan", "Save settings")}</button>
      </form>
      <div className="panel">
        <h2>{t("Penyedia pembayaran", "Payment provider")}</h2>
        <p><span className="badge badge-warning">{t("Belum dikonfigurasi", "Not configured")}</span></p>
        <p>{t("Kunci API diisi di server lewat environment atau secret manager, tidak pernah di browser. Mode live baru bisa diaktifkan setelah akun merchant disetujui.", "API keys are set on the server through environment variables or a secret manager, never in the browser. Live mode stays off until the merchant account is approved.")}</p>
        {!can(role, "payments:configure") && <p className="hint">{t(`Peran ${ROLE_NAMES[role][locale === "id" ? 0 : 1]} tidak boleh mengubah pembayaran; hanya Pemilik.`, `The ${ROLE_NAMES[role][1]} role can't change payments; only the Owner can.`)}</p>}
      </div>
      </div>
    </>
  );
}

const ACTION_NAMES: Record<string, [string, string]> = {
  "inventory.adjust": ["Stok diubah", "Stock changed"], "product.create": ["Produk ditambah", "Product added"],
  "product.price": ["Harga diubah", "Price changed"], "product.status": ["Tampilan produk diubah", "Product visibility changed"],
  "coupon.create": ["Voucher dibuat", "Voucher created"], "coupon.enable": ["Voucher diaktifkan", "Voucher switched on"],
  "coupon.disable": ["Voucher dimatikan", "Voucher switched off"], "theme.draft": ["Draf tema disimpan", "Theme draft saved"],
  "theme.publish": ["Tema diterbitkan", "Theme published"], "theme.rollback": ["Tema dipulihkan", "Theme restored"],
  "settings.update": ["Pengaturan diubah", "Settings changed"], "order.processing": ["Pesanan mulai dikemas", "Order moved to packing"],
  "order.shipped": ["Pesanan dikirim", "Order shipped"], "order.delivered": ["Pesanan diterima", "Order delivered"],
  "order.completed": ["Pesanan selesai", "Order completed"], "order.cancelled": ["Pesanan dibatalkan", "Order cancelled"],
  "order.refunded": ["Dana dikembalikan", "Order refunded"], "order.paid": ["Pesanan disetujui", "Order approved"],
};

export function AuditLog() {
  const { audit } = useStore();
  const { t, when, locale } = useI18n();
  return (
    <>
      <PageHead title={t("Log audit", "Audit log")} note={t("Di database, log ini hanya bisa ditambah, tidak bisa diubah atau dihapus.", "In the database this log can be added to, never edited or deleted.")} />
      {audit.length ? (
        <div className="table-scroll">
          <table className="audit-table">
            <thead><tr><th>{t("Tindakan", "Action")}</th><th>{t("Objek dan rincian", "Target and detail")}</th><th>{t("Oleh", "By")}</th><th>{t("Waktu", "When")}</th></tr></thead>
            <tbody>
              {audit.map((a, i) => (
                <tr key={`${a.at}-${i}`}><td><strong>{ACTION_NAMES[a.action]?.[locale === "id" ? 0 : 1] ?? a.action}</strong><small>{a.action}</small></td><td className="wrap">{a.target}<small>{a.detail}</small></td><td>{ROLE_NAMES[a.role][locale === "id" ? 0 : 1]}</td><td>{when(a.at)}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <Nothing>{t("Belum ada perubahan. Ubah stok, pesanan, atau tema untuk melihat catatannya.", "No changes yet. Adjust stock, an order or the theme to see entries.")}</Nothing>}
    </>
  );
}

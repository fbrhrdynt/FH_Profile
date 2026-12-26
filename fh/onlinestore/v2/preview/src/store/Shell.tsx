import { useState } from "react";
import { ProductArt } from "../art";
import { CATEGORIES, COLORS, type Lang } from "../data";
import { available, cartProblems, cartQuote, removeItem, resetDemo, setLocale, setQty, setSim, useStore } from "../store";
import { Dialog, go, Icon, Stepper, toast, useI18n } from "../ui";

export function LanguageSwitch() {
  const { locale, t } = useI18n();
  const option = (code: Lang, label: string) => (
    <button type="button" lang={code} aria-pressed={locale === code} onClick={() => setLocale(code)}>{label}</button>
  );
  return (
    <div className="lang" role="group" aria-label={t("Bahasa", "Language")}>
      {option("id", "ID")}
      {option("en", "EN")}
    </div>
  );
}

export function DemoBar() {
  const { t } = useI18n();
  const { sim } = useStore();
  const [open, setOpen] = useState(false);
  return (
    <div className="demo-bar">
      <p>
        <span className="only-wide">{t("Pratinjau: data contoh, tidak ada pembayaran sungguhan.", "Preview: sample data, no real payments.")}</span>
        <span className="only-narrow">{t("Pratinjau, tanpa pembayaran asli.", "Preview, no real payments.")}</span>
      </p>
      <button type="button" onClick={() => setOpen(true)} aria-label={t("Kontrol pratinjau", "Preview controls")}>
        <span className="only-wide">{t("Kontrol pratinjau", "Preview controls")}</span>
        <span className="only-narrow">{t("Kontrol", "Controls")}</span>
      </button>
      {open && (
        <Dialog title={t("Kontrol pratinjau", "Preview controls")} onClose={() => setOpen(false)}>
          <p>{t("Untuk mencoba keadaan yang jarang terjadi. Toko sungguhan tidak memiliki panel ini.", "For trying states that are rare in normal use. A live store has no such panel.")}</p>
          <label className="check">
            <input id="sim-slow" type="checkbox" checked={sim.slow} onChange={(e) => setSim({ slow: e.target.checked })} />
            {t("Jaringan lambat di halaman produk", "Slow network on the catalog page")}
          </label>
          <label className="check">
            <input id="sim-error" type="checkbox" checked={sim.catalogError} onChange={(e) => setSim({ catalogError: e.target.checked })} />
            {t("Katalog gagal dimuat", "Catalog fails to load")}
          </label>
          <button type="button" className="button secondary" onClick={() => { resetDemo(); setOpen(false); go("home"); toast(t("Data contoh dikembalikan.", "Sample data restored.")); }}>
            {t("Kembalikan data contoh", "Restore sample data")}
          </button>
        </Dialog>
      )}
    </div>
  );
}

const NAV = [
  { route: "shop-baru", id: "Baru", en: "New" },
  { route: "shop", id: "Semua", en: "Shop all" },
  { route: "shop-aksesori", id: "Aksesori", en: "Accessories" },
];

export function Header({ route, onCart, onSearch }: { route: string; onCart: () => void; onSearch: () => void }) {
  const { t, locale, pick } = useI18n();
  const { cart, settings } = useStore();
  const [menu, setMenu] = useState(false);
  const count = cart.reduce((a, i) => a + i.qty, 0);
  const open = (target: string) => { setMenu(false); go(target); };
  return (
    <>
      {settings.announcementOn && <p className="announcement">{pick(settings.announcement)}</p>}
      <header className="site-header">
        <button type="button" className="icon-button only-narrow" onClick={() => setMenu(true)} aria-label={t("Buka menu", "Open menu")}><Icon name="menu" /></button>
        <a className="wordmark" href="#home">LABEL 01</a>
        <nav className="main-nav" aria-label={t("Utama", "Main")}>
          {NAV.map((n) => <a key={n.route} href={`#${n.route}`} aria-current={route === n.route ? "page" : undefined}>{n[locale]}</a>)}
        </nav>
        <div className="header-actions">
          <span className="only-wide"><LanguageSwitch /></span>
          <button type="button" className="icon-button" onClick={onSearch} aria-label={t("Cari produk", "Search products")}><Icon name="search" /></button>
          <a className="icon-button" href="#orders" aria-label={t("Pesanan saya", "My orders")}><Icon name="user" /></a>
          <button type="button" className="icon-button cart-button" onClick={onCart} aria-label={t(`Keranjang, ${count} barang`, `Cart, ${count} items`)}>
            {/* A new key replays the bounce each time the bag changes. */}
            <span className={count > 0 ? "bag full" : "bag"} key={count}><Icon name="bag" /></span>
            {count > 0 && <span className="count" key={`n${count}`} aria-hidden="true">{count}</span>}
          </button>
        </div>
      </header>
      {menu && (
        <Dialog title="LABEL 01" side="left" onClose={() => setMenu(false)}>
          <nav className="menu-list" aria-label={t("Menu", "Menu")}>
            {NAV.map((n) => <button type="button" key={n.route} onClick={() => open(n.route)}>{n[locale]}</button>)}
            {CATEGORIES.slice(0, 4).map((c) => <button type="button" key={c.id} className="sub" onClick={() => open(`shop-${c.slug}`)}>{pick(c.name)}</button>)}
            <button type="button" onClick={() => open("orders")}>{t("Pesanan saya", "My orders")}</button>
          </nav>
          <LanguageSwitch />
        </Dialog>
      )}
    </>
  );
}

export function Footer() {
  const { t, pick } = useI18n();
  return (
    <footer className="site-footer">
      <div>
        <p className="wordmark">LABEL 01</p>
        <p>{t("Nama sementara. Identitas merek, kontak, dan media sosial diisi oleh pemilik toko.", "A placeholder name. The owner supplies the brand, contacts and social accounts.")}</p>
        <LanguageSwitch />
      </div>
      <nav aria-label={t("Kategori", "Categories")}>
        <h2>{t("Belanja", "Shop")}</h2>
        {CATEGORIES.map((c) => <a key={c.id} href={`#shop-${c.slug}`}>{pick(c.name)}</a>)}
      </nav>
      <nav aria-label={t("Bantuan", "Help")}>
        <h2>{t("Bantuan", "Help")}</h2>
        <a href="#info-pengiriman">{t("Pengiriman", "Delivery")}</a>
        <a href="#info-retur">{t("Retur", "Returns")}</a>
        <a href="#info-privasi">{t("Privasi", "Privacy")}</a>
        <a href="#info-syarat">{t("Syarat", "Terms")}</a>
      </nav>
      <nav aria-label={t("Pengelola toko", "Store staff")}>
        <h2>{t("Pengelola", "Staff")}</h2>
        <a href="#admin">{t("Lihat area admin", "See the admin area")}</a>
      </nav>
    </footer>
  );
}

export function CartDrawer({ onClose }: { onClose: () => void }) {
  const state = useStore();
  const { t, money, pick, locale } = useI18n();
  const q = cartQuote(state, null);
  const problems = cartProblems(state);
  const checkout = () => { onClose(); go("checkout"); };
  const freeFrom = state.settings.freeShippingFrom;
  const spent = q ? q.subtotal - q.discount : 0;
  return (
    <Dialog
      title={t("Keranjang", "Your cart")} side="right" onClose={onClose}
      footer={q && (
        <>
          <dl className="totals">
            <div><dt>{t("Subtotal", "Subtotal")}</dt><dd>{money(q.subtotal)}</dd></div>
          </dl>
          <p className="hint">{t("Ongkir dan voucher dihitung saat checkout.", "Delivery and vouchers are worked out at checkout.")}</p>
          <button type="button" className="button primary wide" disabled={problems.size > 0} onClick={checkout}>{t("Lanjut ke checkout", "Go to checkout")}</button>
        </>
      )}
    >
      {q && freeFrom !== null && freeFrom > 0 && (
        <div className={spent >= freeFrom ? "ship-meter done" : "ship-meter"}>
          <p>{spent >= freeFrom
            ? t("Gratis ongkir untuk pesanan ini.", "Delivery is free on this order.")
            : t(`Tambah ${money(freeFrom - spent)} lagi untuk gratis ongkir.`, `Add ${money(freeFrom - spent)} more for free delivery.`)}</p>
          <span aria-hidden="true"><i style={{ width: `${Math.min(100, (spent / freeFrom) * 100)}%` }} /></span>
        </div>
      )}
      {!q && (
        <div className="empty">
          <p>{t("Keranjang masih kosong.", "Your cart is empty.")}</p>
          <button type="button" className="button secondary" onClick={() => { onClose(); go("shop"); }}>{t("Lihat produk", "Browse products")}</button>
        </div>
      )}
      <ul className="cart-lines">
        {q?.lines.map((line) => {
          const v = state.variants.find((x) => x.id === line.variantId)!;
          const p = state.products.find((x) => x.id === v.productId)!;
          const problem = problems.get(v.id);
          return (
            <li key={v.id}>
              <a className="thumb" href={`#p-${p.slug}`} onClick={onClose} tabIndex={-1} aria-hidden="true">
                <ProductArt art={p.art} color={v.color} seed={p.id} label="" />
              </a>
              <div>
                <a className="line-name" href={`#p-${p.slug}`} onClick={onClose}>{pick(p.name)}</a>
                <p className="hint">{COLORS[v.color]?.name[locale]}{v.size !== "OS" && `, ${t("ukuran", "size")} ${v.size}`}</p>
                <p className="line-price">{money(line.subtotal)} {line.compareAt !== null && <s>{money(line.compareAt * line.quantity)}</s>}</p>
                {problem && (
                  <p className="error">
                    {problem === "gone" ? t("Sudah habis. Hapus untuk melanjutkan.", "Sold out. Remove it to continue.") : t(`Hanya ${available(v)} yang tersisa. Kurangi jumlahnya.`, `Only ${available(v)} left. Lower the quantity.`)}
                  </p>
                )}
                <div className="line-actions">
                  <Stepper value={line.quantity} max={Math.min(99, available(v))} onChange={(n) => setQty(v.id, n)} label={t(`Jumlah ${pick(p.name)}`, `Quantity of ${pick(p.name)}`)} />
                  <button type="button" className="link" onClick={() => removeItem(v.id)}>{t("Hapus", "Remove")}</button>
                </div>
              </div>
            </li>
          );
        })}
      </ul>
    </Dialog>
  );
}

export function SearchDialog({ onClose, onSearch }: { onClose: () => void; onSearch: (query: string) => void }) {
  const { products } = useStore();
  const { t, pick } = useI18n();
  const [query, setQuery] = useState("");
  const needle = query.trim().toLowerCase();
  const matches = needle.length < 2 ? [] : products.filter((p) => p.status === "published" && `${p.name.id} ${p.name.en} ${p.composition.id} ${p.composition.en}`.toLowerCase().includes(needle)).slice(0, 6);
  const submit = (e: any) => { e.preventDefault(); onSearch(query.trim()); onClose(); };
  return (
    <Dialog title={t("Cari produk", "Search products")} onClose={onClose}>
      <form role="search" className="search-form" onSubmit={submit}>
        <label className="visually-hidden" htmlFor="search-input">{t("Kata kunci", "Search words")}</label>
        <input id="search-input" type="search" autoFocus autoComplete="off" value={query} placeholder={t("Mis. linen, kaus, tote", "e.g. linen, tee, tote")} onChange={(e) => setQuery(e.target.value)} />
        <button type="submit" className="button primary">{t("Cari", "Search")}</button>
      </form>
      <ul className="suggestions" aria-label={t("Saran", "Suggestions")}>
        {matches.map((p) => (
          <li key={p.id}><a href={`#p-${p.slug}`} onClick={onClose}>{pick(p.name)}</a></li>
        ))}
      </ul>
      {needle.length >= 2 && !matches.length && <p className="hint">{t("Belum ada nama yang cocok. Tekan Cari untuk melihat semua hasil.", "No name matches yet. Press Search to see all results.")}</p>}
    </Dialog>
  );
}

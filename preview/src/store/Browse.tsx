import { useEffect, useRef, useState } from "react";
import { Peg, ProductArt } from "../art";
import { CATEGORIES, COLORS, priceOf, SHIPPING_METHODS, type ArtKind, type Product } from "../data";
import { unitPrice } from "../domain";
import { available, setSim, soldIn30Days, useStore, type State } from "../store";
import { Dialog, Icon, useI18n } from "../ui";
import { carry, setPaused, tapColor, useMotion } from "../motion";
import { Clothesline } from "./Clothesline";
import { Dyed } from "./Dyed";

export interface Filters {
  query: string;
  categories: number[];
  sizes: string[];
  colors: string[];
  price: "" | "low" | "mid" | "high";
  inStock: boolean;
  sort: "relevance" | "newest" | "price_asc" | "price_desc" | "popular";
}

export const NO_FILTERS: Filters = { query: "", categories: [], sizes: [], colors: [], price: "", inStock: false, sort: "newest" };

export function filtersForRoute(route: string): Filters {
  const slug = route.replace(/^shop-?/, "");
  const category = CATEGORIES.find((c) => c.slug === slug);
  return { ...NO_FILTERS, categories: category ? [category.id] : [], sort: "newest" };
}

const stockOf = (s: State, productId: number): number =>
  s.variants.filter((v) => v.productId === productId).reduce((a, v) => a + available(v), 0);

/** Popularity is units in paid orders over 30 days (plus the demo history). */
export function ProductCard({ product, rank, pegged }: { product: Product; rank?: number; pegged?: boolean }) {
  const state = useStore();
  const { t, money, pick, locale } = useI18n();
  const { price, compareAt } = unitPrice(priceOf(product), Date.now());
  const soldOut = stockOf(state, product.id) === 0;
  const open = (e: any) => {
    tapColor(product.slug, product.colors[0]!);
    carry(e.currentTarget.querySelector(".card-art"));
  };
  return (
    <a className="card" href={`#p-${product.slug}`} onClick={open}>
      <span className="card-art">
        <ProductArt art={product.art} color={product.colors[0]!} seed={product.id} label={pick(product.name)} />
        {pegged && <span className="peg" aria-hidden="true"><Peg /></span>}
        {rank !== undefined && <span className="rank" aria-label={t(`Peringkat ${rank}`, `Number ${rank}`)}>{rank}</span>}
        {soldOut ? <span className="flag">{t("Habis", "Sold out")}</span> : compareAt !== null && <span className="flag sale">{t("Harga promo", "On offer")}</span>}
      </span>
      <span className="card-name">{pick(product.name)}</span>
      <span className="card-price">
        {money(price)} {compareAt !== null && <s>{money(compareAt)}</s>}
      </span>
      <span className="swatches" aria-label={t("Warna", "Colours") + ": " + product.colors.map((c) => COLORS[c]?.name[locale]).join(", ")}>
        {product.colors.map((c) => <span key={c} className={c === "stripe" ? "dot striped" : "dot"} style={{ background: c === "stripe" ? undefined : COLORS[c]?.hex }} />)}
      </span>
    </a>
  );
}

const TILES: { slug: string; art: ArtKind; color: string; tint: string }[] = [
  { slug: "atasan", art: "shirt", color: "indigo", tint: "sun" },
  { slug: "bawahan", art: "trousers", color: "khaki", tint: "leaf" },
  { slug: "gaun", art: "dress", color: "rust", tint: "blossom" },
  { slug: "luaran", art: "jacket", color: "navy", tint: "sky" },
  { slug: "aksesori", art: "tote", color: "natural", tint: "deep" },
];

/** Cards on the rail tip like hangers when the rail or the page is scrolled, then settle. */
function useTilt(root: { current: HTMLElement | null }, on: boolean): void {
  useEffect(() => {
    const node = root.current;
    if (!node || !on) return;
    let tilt = 0;
    let speed = 0;
    let frame = 0;
    let across = node.scrollLeft;
    let down = window.scrollY;
    const step = () => {
      speed = (speed - tilt * 0.09) * 0.9;
      tilt += speed;
      const settled = Math.abs(tilt) < 0.04 && Math.abs(speed) < 0.04;
      node.style.setProperty("--tilt", settled ? "0deg" : `${Math.max(-7, Math.min(7, tilt)).toFixed(2)}deg`);
      frame = settled ? 0 : requestAnimationFrame(step);
    };
    const push = (by: number) => {
      speed += Math.max(-30, Math.min(30, by)) * 0.03;
      if (!frame) frame = requestAnimationFrame(step);
    };
    const onRail = () => { push(node.scrollLeft - across); across = node.scrollLeft; };
    const onPage = () => { push((window.scrollY - down) * 0.3); down = window.scrollY; };
    node.addEventListener("scroll", onRail, { passive: true });
    window.addEventListener("scroll", onPage, { passive: true });
    return () => {
      cancelAnimationFrame(frame);
      node.removeEventListener("scroll", onRail);
      window.removeEventListener("scroll", onPage);
      node.style.removeProperty("--tilt");
    };
  }, [on]);
}

/** A ribbon of the cloths in the shop. Decoration only, so it is hidden from screen readers. */
function Ribbon() {
  const { t } = useI18n();
  const cloths = [
    t("Linen 100%", "100% linen"), t("Katun combed 24s", "Combed 24s cotton"), t("Rayon viscose", "Viscose rayon"),
    t("Katun kanvas", "Cotton canvas"), t("Twill katun", "Cotton twill"),
  ];
  const run = (half: string) => (
    <span className="ribbon-run" key={half}>
      {[...cloths, ...cloths].map((word, i) => <span key={i}>{word}<i /></span>)}
    </span>
  );
  return <div className="ribbon" aria-hidden="true"><div className="ribbon-strip"><div className="ribbon-track">{run("a")}{run("b")}</div></div></div>;
}

/** Try the colours of one best seller, each one dyed over the last. */
function DyeLab() {
  const state = useStore();
  const { t, money, pick, locale } = useI18n();
  const tee = state.products.find((p) => p.slug === "kaus-combed-24s" && p.status === "published");
  const [color, setColor] = useState("white");
  if (!tee) return null;
  const shown = tee.colors.includes(color) ? color : tee.colors[0]!;
  return (
    <section className="lab" aria-labelledby="lab-heading">
      <div className="lab-stage">
        <Dyed art={tee.art} color={shown} seed={tee.id} label={`${pick(tee.name)}, ${COLORS[shown]?.name[locale]}`} />
      </div>
      <div className="lab-copy">
        <h2 id="lab-heading">{t("Celup warnanya", "Dip it in a colour")}</h2>
        <p>{pick(tee.summary)}</p>
        <div className="pots" role="group" aria-label={t("Warna", "Colour")}>
          {tee.colors.map((c) => (
            <button type="button" key={c} aria-pressed={c === shown} onClick={() => setColor(c)}>
              <span style={{ background: COLORS[c]?.hex }} />
              {COLORS[c]?.name[locale]}
            </button>
          ))}
        </div>
        <a className="button primary" href={`#p-${tee.slug}`} onClick={() => tapColor(tee.slug, shown)}>
          {t("Lihat kausnya", "See the tee")}, {money(unitPrice(priceOf(tee), Date.now()).price)}
        </a>
      </div>
    </section>
  );
}

export function Home() {
  const state = useStore();
  const { t, money, pick, locale } = useI18n();
  const motion = useMotion();
  const rail = useRef<HTMLDivElement | null>(null);
  useTilt(rail, motion.on);
  const published = state.products.filter((p) => p.status === "published");
  const newest = [...published].sort((a, b) => a.addedDaysAgo - b.addedDaysAgo).slice(0, 4);
  const now = Date.now();
  const popular = [...published].sort((a, b) => soldIn30Days(state, b, now) - soldIn30Days(state, a, now)).slice(0, 4);
  return (
    <>
      <section className="hero">
        <div className="hero-copy">
          <h1>{t("Adem seharian.", "Cool all day.")}</h1>
          <p>{t("Linen, katun, dan rayon untuk hari yang panas. Bahan, berat kain, dan cara merawatnya tertulis di setiap produk.", "Linen, cotton and rayon for hot days. Every piece lists its fibre, fabric weight and care.")}</p>
          <p className="hero-actions">
            <a className="button sun" href="#shop-baru">{t("Lihat koleksi baru", "See what's new")}</a>
            <a className="button plain" href="#shop">{t("Semua produk", "All products")}</a>
          </p>
        </div>
        <Clothesline />
        {!motion.reduced && (
          <button type="button" className="motion-toggle" onClick={() => setPaused(motion.on)}>
            <Icon name={motion.on ? "pause" : "play"} />
            {motion.on ? t("Hentikan gerakan", "Stop motion") : t("Jalankan gerakan", "Start motion")}
          </button>
        )}
      </section>

      <nav className="tiles" aria-label={t("Belanja menurut kategori", "Shop by category")}>
        {TILES.map((tile) => (
          <a key={tile.slug} className={`tile tint-${tile.tint}`} href={`#shop-${tile.slug}`}>
            <span className="tile-art"><ProductArt art={tile.art} color={tile.color} seed={1} label="" cut /></span>
            <span className="tile-name">{pick(CATEGORIES.find((c) => c.slug === tile.slug)!.name)}</span>
          </a>
        ))}
      </nav>

      <section className="section" aria-labelledby="new-heading">
        <div className="section-head">
          <h2 id="new-heading">{t("Baru masuk", "Just in")}</h2>
          <a className="link" href="#shop-baru">{t("Lihat semua", "View all")}</a>
        </div>
        <div className="rail" ref={rail}>{newest.map((p) => <ProductCard key={p.id} product={p} pegged />)}</div>
      </section>

      <Ribbon />

      <DyeLab />

      <section className="section" aria-labelledby="popular-heading">
        <div className="section-head">
          <h2 id="popular-heading">{t("Paling banyak dibeli", "Most bought")}</h2>
          <p className="hint">{t("Jumlah terjual dan dibayar, 30 hari terakhir (data contoh)", "Units sold and paid for, last 30 days (sample data)")}</p>
        </div>
        <div className="grid home-grid">{popular.map((p, i) => <ProductCard key={p.id} product={p} rank={i + 1} />)}</div>
      </section>

      <section className="services" aria-label={t("Layanan", "Services")}>
        <div className="tint-sun">
          <h2>{t("Pengiriman", "Delivery")}</h2>
          <p>{SHIPPING_METHODS.map((m) => `${m.name[locale]} ${money(m.price)}`).join(", ")}. {t("Tarif contoh sampai penyedia kurir tersambung.", "Sample rates until a courier provider is connected.")}</p>
        </div>
        <div className="tint-blossom">
          <h2>{t("Retur", "Returns")}</h2>
          <p>{t("Kebijakan belum ditetapkan. Pemilik toko menentukan jangka waktu dan syaratnya.", "No policy yet. The owner decides the time limit and conditions.")}</p>
        </div>
        <div className="tint-leaf">
          <h2>{t("Pembayaran", "Payment")}</h2>
          <p>{t("QRIS dan virtual account, disimulasikan di pratinjau ini. Toko tidak menyimpan data kartu.", "QRIS and virtual account, simulated in this preview. The store holds no card data.")}</p>
        </div>
      </section>
    </>
  );
}

const PRICE_BANDS = {
  low: { test: (n: number) => n < 200000, id: "Di bawah Rp200 rb", en: "Under Rp200k" },
  mid: { test: (n: number) => n >= 200000 && n <= 400000, id: "Rp200–400 rb", en: "Rp200–400k" },
  high: { test: (n: number) => n > 400000, id: "Di atas Rp400 rb", en: "Over Rp400k" },
};

function FilterControls({ filters, set, idPrefix }: { filters: Filters; set: (f: Filters) => void; idPrefix: string }) {
  const { t, pick, locale } = useI18n();
  const toggle = <T,>(list: T[], value: T): T[] => (list.includes(value) ? list.filter((x) => x !== value) : [...list, value]);
  return (
    <div className="filters">
      <fieldset>
        <legend>{t("Kategori", "Category")}</legend>
        {CATEGORIES.map((c) => (
          <label key={c.id} className="check">
            <input id={`${idPrefix}-cat-${c.id}`} type="checkbox" checked={filters.categories.includes(c.id)} onChange={() => set({ ...filters, categories: toggle(filters.categories, c.id) })} />
            {pick(c.name)}
          </label>
        ))}
      </fieldset>
      <fieldset>
        <legend>{t("Ukuran", "Size")}</legend>
        <div className="size-options">
          {["S", "M", "L", "XL", "OS"].map((size) => (
            <button type="button" key={size} aria-pressed={filters.sizes.includes(size)} onClick={() => set({ ...filters, sizes: toggle(filters.sizes, size) })}>
              {size === "OS" ? t("Satu ukuran", "One size") : size}
            </button>
          ))}
        </div>
        <p className="hint">{t("Hanya ukuran yang masih ada.", "Only sizes still in stock.")}</p>
      </fieldset>
      <fieldset>
        <legend>{t("Warna", "Colour")}</legend>
        <div className="color-options">
          {Object.entries(COLORS).map(([key, c]) => (
            <button type="button" key={key} aria-pressed={filters.colors.includes(key)} onClick={() => set({ ...filters, colors: toggle(filters.colors, key) })}>
              <span className={key === "stripe" ? "dot striped" : "dot"} style={{ background: key === "stripe" ? undefined : c.hex }} />
              {c.name[locale]}
            </button>
          ))}
        </div>
      </fieldset>
      <fieldset>
        <legend>{t("Harga", "Price")}</legend>
        {(["", "low", "mid", "high"] as const).map((band) => (
          <label key={band || "any"} className="check">
            <input id={`${idPrefix}-price-${band || "any"}`} type="radio" name={`${idPrefix}-price`} checked={filters.price === band} onChange={() => set({ ...filters, price: band })} />
            {band ? PRICE_BANDS[band][locale] : t("Semua harga", "Any price")}
          </label>
        ))}
      </fieldset>
      <label className="check">
        <input id={`${idPrefix}-stock`} type="checkbox" checked={filters.inStock} onChange={() => set({ ...filters, inStock: !filters.inStock })} />
        {t("Hanya yang tersedia", "In stock only")}
      </label>
    </div>
  );
}

export function Shop({ filters, setFilters }: { filters: Filters; setFilters: (f: Filters) => void }) {
  const state = useStore();
  const { t, pick, locale } = useI18n();
  const [drawer, setDrawer] = useState(false);
  const [loading, setLoading] = useState(state.sim.slow);
  const failed = state.sim.catalogError;

  useEffect(() => {
    if (!loading) return;
    const id = setTimeout(() => setLoading(false), 1600);
    return () => clearTimeout(id);
  }, [loading]);

  const now = Date.now();
  const needle = filters.query.toLowerCase();
  const score = (p: Product): number => {
    if (!needle) return 0;
    const category = CATEGORIES.find((c) => c.id === p.categoryId)!;
    return (`${p.name.id} ${p.name.en}`.toLowerCase().includes(needle) ? 3 : 0) +
      (`${p.composition.id} ${p.composition.en}`.toLowerCase().includes(needle) ? 2 : 0) +
      (`${category.name.id} ${category.name.en} ${p.summary.id} ${p.summary.en}`.toLowerCase().includes(needle) ? 1 : 0);
  };
  const results = state.products.filter((p) => {
    if (p.status !== "published") return false;
    if (needle && score(p) === 0) return false;
    if (filters.categories.length && !filters.categories.includes(p.categoryId)) return false;
    const mustHaveStock = filters.inStock || filters.sizes.length > 0;
    const variants = state.variants.filter((v) => v.productId === p.id && (!mustHaveStock || available(v) > 0));
    if (!variants.some((v) => (!filters.sizes.length || filters.sizes.includes(v.size)) && (!filters.colors.length || filters.colors.includes(v.color)))) return false;
    if (filters.price && !PRICE_BANDS[filters.price].test(unitPrice(priceOf(p), now).price)) return false;
    return true;
  });
  const orders: Record<Filters["sort"], (a: Product, b: Product) => number> = {
    relevance: (a, b) => score(b) - score(a),
    newest: (a, b) => a.addedDaysAgo - b.addedDaysAgo,
    price_asc: (a, b) => unitPrice(priceOf(a), now).price - unitPrice(priceOf(b), now).price,
    price_desc: (a, b) => unitPrice(priceOf(b), now).price - unitPrice(priceOf(a), now).price,
    popular: (a, b) => soldIn30Days(state, b, now) - soldIn30Days(state, a, now),
  };
  results.sort(orders[filters.sort]);

  const chips: { label: string; remove: Partial<Filters> }[] = [
    ...(filters.query ? [{ label: `“${filters.query}”`, remove: { query: "", sort: "newest" as const } }] : []),
    ...filters.categories.map((id) => ({ label: pick(CATEGORIES.find((c) => c.id === id)!.name), remove: { categories: filters.categories.filter((x) => x !== id) } })),
    ...filters.sizes.map((s) => ({ label: s === "OS" ? t("Satu ukuran", "One size") : `${t("Ukuran", "Size")} ${s}`, remove: { sizes: filters.sizes.filter((x) => x !== s) } })),
    ...filters.colors.map((c) => ({ label: COLORS[c]!.name[locale], remove: { colors: filters.colors.filter((x) => x !== c) } })),
    ...(filters.price ? [{ label: PRICE_BANDS[filters.price][locale], remove: { price: "" as const } }] : []),
    ...(filters.inStock ? [{ label: t("Tersedia", "In stock"), remove: { inStock: false } }] : []),
  ];
  const clear = () => setFilters(NO_FILTERS);
  const only = filters.categories.length === 1 ? CATEGORIES.find((c) => c.id === filters.categories[0]) : undefined;
  const title = filters.query ? t(`Hasil untuk “${filters.query}”`, `Results for “${filters.query}”`) : only ? pick(only.name) : t("Semua produk", "All products");

  return (
    <div className="shop">
      <nav className="crumbs" aria-label={t("Jejak halaman", "Breadcrumb")}>
        <a href="#home">{t("Beranda", "Home")}</a>
        <span aria-current="page">{only ? pick(only.name) : t("Belanja", "Shop")}</span>
      </nav>
      <h1>{title}</h1>
      <p className="intro">{t("Semua gambar adalah ilustrasi contoh sampai foto produk asli tersedia.", "Pictures are sample drawings until real product photos are ready.")}</p>
      <div className="shop-layout">
        <aside className="only-wide" aria-label={t("Filter", "Filters")}>
          <FilterControls filters={filters} set={setFilters} idPrefix="side" />
        </aside>
        <div>
          <div className="toolbar">
            <button type="button" className="button secondary only-narrow" onClick={() => setDrawer(true)}>
              <Icon name="filter" /> {t("Filter", "Filter")}{chips.length > 0 && ` (${chips.length})`}
            </button>
            <p className="result-count" role="status">{loading || failed ? "" : t(`${results.length} produk`, `${results.length} products`)}</p>
            <label className="sort" htmlFor="sort">
              <span>{t("Urutkan", "Sort by")}</span>
              <select id="sort" value={filters.sort} onChange={(e) => setFilters({ ...filters, sort: e.target.value as Filters["sort"] })}>
                {filters.query && <option value="relevance">{t("Paling relevan", "Most relevant")}</option>}
                <option value="newest">{t("Terbaru", "Newest")}</option>
                <option value="price_asc">{t("Harga terendah", "Price: low to high")}</option>
                <option value="price_desc">{t("Harga tertinggi", "Price: high to low")}</option>
                <option value="popular">{t("Terlaris 30 hari", "Best sellers, 30 days")}</option>
              </select>
            </label>
          </div>
          {chips.length > 0 && (
            <ul className="chips" aria-label={t("Filter aktif", "Active filters")}>
              {chips.map((c) => (
                <li key={c.label}>
                  <button type="button" onClick={() => setFilters({ ...filters, ...c.remove })} aria-label={t(`Hapus filter ${c.label}`, `Remove filter ${c.label}`)}>
                    {c.label} <Icon name="close" />
                  </button>
                </li>
              ))}
              <li><button type="button" className="link" onClick={clear}>{t("Hapus semua", "Clear all")}</button></li>
            </ul>
          )}
          {failed ? (
            <div className="empty" role="alert">
              <h2>{t("Katalog gagal dimuat", "The catalog didn't load")}</h2>
              <p>{t("Periksa koneksi Anda, lalu coba lagi.", "Check your connection, then try again.")}</p>
              <button type="button" className="button primary" onClick={() => { setSim({ catalogError: false }); setLoading(true); }}>{t("Coba lagi", "Try again")}</button>
            </div>
          ) : loading ? (
            <div className="grid" aria-busy="true" aria-label={t("Memuat produk", "Loading products")}>
              {Array.from({ length: 6 }, (_, i) => <div key={i} className="card skeleton"><span className="card-art" /><span className="bar" /><span className="bar short" /></div>)}
            </div>
          ) : results.length ? (
            <div className="grid">{results.map((p) => <ProductCard key={p.id} product={p} />)}</div>
          ) : (
            <div className="empty">
              <h2>{t("Tidak ada produk yang cocok", "No products match")}</h2>
              <p>{t("Kurangi filter atau coba kata lain.", "Remove a filter or try another word.")}</p>
              <button type="button" className="button secondary" onClick={clear}>{t("Hapus semua filter", "Clear all filters")}</button>
            </div>
          )}
        </div>
      </div>
      {drawer && (
        <Dialog
          title={t("Filter", "Filter")} side="left" onClose={() => setDrawer(false)}
          footer={
            <div className="row">
              <button type="button" className="button secondary" onClick={clear}>{t("Hapus semua", "Clear all")}</button>
              <button type="button" className="button primary" onClick={() => setDrawer(false)}>{t(`Tampilkan ${results.length}`, `Show ${results.length}`)}</button>
            </div>
          }
        >
          <FilterControls filters={filters} set={setFilters} idPrefix="drawer" />
        </Dialog>
      )}
    </div>
  );
}

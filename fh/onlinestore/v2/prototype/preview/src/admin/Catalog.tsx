import { useState } from "react";
import { ProductArt } from "../art";
import { CATEGORIES, COLORS, ONE_SIZE, type ArtKind, type Product, type Variant } from "../data";
import { can } from "../domain";
import { adjustStock, available, createProduct, optionLabel, soldIn30Days, updateProduct, useStore, type NewProduct } from "../store";
import { Dialog, Field, Icon, useI18n } from "../ui";
import { Nothing, PageHead, Search, Switch, Tabs, useAdminMessage } from "./shared";

export function ProductsAdmin() {
  const state = useStore();
  const { t, money, pick } = useI18n();
  const report = useAdminMessage();
  const [query, setQuery] = useState("");
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<Product | null>(null);
  const [price, setPrice] = useState("");
  const writable = can(state.role, "catalog:write");
  const needle = query.trim().toLowerCase();
  const now = Date.now();
  const rows = state.products.filter((p) => !needle || `${p.name.id} ${p.name.en}`.toLowerCase().includes(needle));
  return (
    <>
      <PageHead title={t("Produk", "Products")} note={t(`${state.products.filter((p) => p.status === "published").length} dari ${state.products.length} tampil di toko`, `${state.products.filter((p) => p.status === "published").length} of ${state.products.length} shown in the store`)}>
        <Search id="product-search" value={query} onChange={setQuery} label={t("Cari produk", "Find a product")} placeholder={t("Nama produk", "Product name")} />
        {writable && <button type="button" className="button primary" onClick={() => setAdding(true)}><Icon name="plus" />{t("Tambah produk", "Add product")}</button>}
      </PageHead>
      {rows.length ? (
        <div className="table-scroll">
          <table className="product-table">
            <thead><tr><th>{t("Produk", "Product")}</th><th className="num">{t("Harga", "Price")}</th><th className="num">{t("Bisa dijual", "Available")}</th><th className="num">{t("Terjual 30 hari", "Sold, 30 days")}</th><th>{t("Tampil di toko", "In the store")}</th></tr></thead>
            <tbody>
              {rows.map((p) => {
                const own = state.variants.filter((v) => v.productId === p.id);
                const out = own.filter((v) => available(v) === 0).length;
                const live = p.status === "published";
                return (
                  <tr key={p.id} className={live ? undefined : "is-draft"}>
                    <td className="p-name">
                      <span className="cell-product">
                        <span className="thumb"><ProductArt art={p.art} color={p.colors[0]!} seed={p.id} label="" /></span>
                        <span><strong>{pick(p.name)}</strong><small>{pick(CATEGORIES.find((c) => c.id === p.categoryId)!.name)}</small></span>
                      </span>
                    </td>
                    <td className="p-price num">
                      {writable ? <button type="button" className="price-edit" aria-label={t(`Ubah harga ${pick(p.name)}, ${money(p.price)}`, `Edit price of ${pick(p.name)}, ${money(p.price)}`)} onClick={() => { setEditing(p); setPrice(String(p.price)); }}>{money(p.price)}<Icon name="pencil" /></button> : money(p.price)}
                    </td>
                    <td className="p-stock num" data-label={t("Stok", "Stock")}>{own.reduce((a, v) => a + available(v), 0)}{out > 0 && <small>{t(`${out} varian habis`, `${out} sold out`)}</small>}</td>
                    <td className="p-sold num" data-label={t("Terjual", "Sold")}>{soldIn30Days(state, p, now)}</td>
                    <td className="p-live">
                      <Switch
                        id={`live-${p.id}`} checked={live} disabled={!writable} showLabel={live ? t("Tampil", "Shown") : t("Draf", "Draft")}
                        label={t(`Tampilkan ${pick(p.name)} di toko`, `Show ${pick(p.name)} in the store`)}
                        onChange={(on) => report(updateProduct(p.id, { status: on ? "published" : "draft" }), on ? t("Diterbitkan.", "Published.") : t("Disembunyikan dari toko.", "Hidden from the store."))}
                      />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : <Nothing>{t("Tidak ada produk dengan nama itu.", "No product with that name.")}</Nothing>}
      {editing && (
        <Dialog title={pick(editing.name)} onClose={() => setEditing(null)}>
          <form onSubmit={(e) => { e.preventDefault(); if (report(updateProduct(editing.id, { price: Number(price) }), t("Harga disimpan.", "Price saved."))) setEditing(null); }}>
            <Field id="price-edit" type="number" inputMode="numeric" min={1000} step={1000} label={t("Harga dasar (Rupiah)", "Base price (rupiah)")} value={price} onChange={(e: any) => setPrice(e.target.value)} />
            <p className="hint">{t("Pesanan yang sudah ada tetap memakai harga lama.", "Existing orders keep the old price.")}</p>
            <button type="submit" className="button primary">{t("Simpan harga", "Save price")}</button>
          </form>
        </Dialog>
      )}
      {adding && <NewProductDialog onClose={() => setAdding(false)} />}
    </>
  );
}

const ART_NAMES: Record<ArtKind, string> = {
  shirt: "Kemeja / Shirt", "shirt-short": "Kemeja pendek / Short shirt", tee: "Kaus / Tee", "tee-stripe": "Kaus garis / Stripe tee",
  trousers: "Celana panjang / Trousers", shorts: "Celana pendek / Shorts", skirt: "Rok / Skirt", dress: "Gaun / Dress",
  jacket: "Jaket / Jacket", cardigan: "Kardigan / Cardigan", tote: "Tote", hat: "Topi / Hat",
};

function NewProductDialog({ onClose }: { onClose: () => void }) {
  const { t, pick } = useI18n();
  const report = useAdminMessage();
  const [form, setForm] = useState<NewProduct>({
    nameId: "", nameEn: "", categoryId: 1, price: 199000, composition: "100% katun", art: "tee", color: "natural",
    sizes: ["S", "M", "L", "XL"], stock: 10, publish: true,
  });
  const set = (patch: Partial<NewProduct>) => setForm((f) => ({ ...f, ...patch }));
  const oneSize = form.sizes[0] === ONE_SIZE;
  const save = (e: any) => {
    e.preventDefault();
    if (report(createProduct(form), form.publish ? t("Produk diterbitkan di toko.", "Product published to the store.") : t("Produk disimpan sebagai draf.", "Product saved as a draft."))) onClose();
  };
  return (
    <Dialog title={t("Tambah produk", "Add product")} side="right" onClose={onClose}>
      <form onSubmit={save} noValidate className="product-form">
        <Field id="np-name-id" label={t("Nama (Indonesia)", "Name (Indonesian)")} value={form.nameId} onChange={(e: any) => set({ nameId: e.target.value })} hint={t("Minimal 3 huruf.", "At least 3 letters.")} />
        <Field id="np-name-en" label={t("Nama (Inggris)", "Name (English)")} value={form.nameEn} onChange={(e: any) => set({ nameEn: e.target.value })} />
        <Field id="np-price" type="number" inputMode="numeric" min={1000} step={1000} label={t("Harga (Rupiah)", "Price (rupiah)")} value={form.price} onChange={(e: any) => set({ price: Number(e.target.value) })} />
        <Field id="np-composition" label={t("Komposisi bahan", "Fibre content")} value={form.composition} onChange={(e: any) => set({ composition: e.target.value })} />
        <div className="two">
          <label className="field" htmlFor="np-category"><span>{t("Kategori", "Category")}</span>
            <select id="np-category" value={form.categoryId} onChange={(e) => set({ categoryId: Number(e.target.value) })}>
              {CATEGORIES.map((c) => <option key={c.id} value={c.id}>{pick(c.name)}</option>)}
            </select>
          </label>
          <label className="field" htmlFor="np-art"><span>{t("Gambar contoh", "Sample drawing")}</span>
            <select id="np-art" value={form.art} onChange={(e) => {
              const art = e.target.value as ArtKind;
              set({ art, sizes: art === "tote" || art === "hat" ? [ONE_SIZE] : oneSize ? ["S", "M", "L", "XL"] : form.sizes });
            }}>
              {Object.entries(ART_NAMES).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
            </select>
          </label>
          <label className="field" htmlFor="np-color"><span>{t("Warna", "Colour")}</span>
            <select id="np-color" value={form.color} onChange={(e) => set({ color: e.target.value })}>
              {Object.entries(COLORS).filter(([k]) => k !== "stripe").map(([key, c]) => <option key={key} value={key}>{pick(c.name)}</option>)}
            </select>
          </label>
          <span className="art-preview"><ProductArt art={form.art} color={form.color} seed={1} label={t("Pratinjau gambar", "Drawing preview")} /></span>
        </div>
        {!oneSize && (
          <fieldset>
            <legend>{t("Ukuran", "Sizes")}</legend>
            <div className="row wrap">
              {["S", "M", "L", "XL"].map((s) => (
                <label key={s} className="check">
                  <input id={`np-size-${s}`} type="checkbox" checked={form.sizes.includes(s)} onChange={() => set({ sizes: ["S", "M", "L", "XL"].filter((x) => (x === s ? !form.sizes.includes(x) : form.sizes.includes(x))) })} />
                  {s}
                </label>
              ))}
            </div>
          </fieldset>
        )}
        <Field id="np-stock" type="number" inputMode="numeric" min={0} label={t("Stok awal per ukuran", "Starting stock per size")} value={form.stock} onChange={(e: any) => set({ stock: Number(e.target.value) })} />
        <p><Switch id="np-publish" checked={form.publish} onChange={(publish) => set({ publish })} label={t("Terbitkan langsung di toko", "Publish to the store now")} showLabel={t("Terbitkan langsung di toko", "Publish to the store now")} /></p>
        <button type="submit" className="button primary wide">{t("Simpan produk", "Save product")}</button>
      </form>
    </Dialog>
  );
}

const REASONS: [string, string][] = [["Stok opname", "Stock count"], ["Barang datang", "Delivery received"], ["Rusak atau cacat", "Damaged or faulty"], ["Koreksi salah catat", "Correcting an entry"]];

/** Stock as a size chart per product: a colour per row, a size per column. */
export function InventoryAdmin({ view }: { view: string }) {
  const state = useStore();
  const { t, pick, locale } = useI18n();
  const report = useAdminMessage();
  const [query, setQuery] = useState("");
  const [target, setTarget] = useState<number | null>(null);
  const [count, setCount] = useState("");
  const [reason, setReason] = useState("0");
  const [note, setNote] = useState("");
  const writable = can(state.role, "inventory:adjust");
  const level = (v: Variant) => (available(v) === 0 ? "out" : available(v) <= 2 ? "low" : "");
  const shown = view === "low" || view === "out" ? view : "";
  const needle = query.trim().toLowerCase();
  const own = (p: Product) => state.variants.filter((v) => v.productId === p.id);
  const products = state.products.filter((p) => own(p).some((v) =>
    (!shown || level(v) === shown) && (!needle || `${p.name.id} ${p.name.en} ${v.sku}`.toLowerCase().includes(needle))));
  const total = (kind: string) => state.variants.filter((v) => level(v) === kind).length;
  const owner = (v: Variant) => state.products.find((p) => p.id === v.productId)!;
  const selected = state.variants.find((v) => v.id === target);
  const start = (v: Variant) => { setTarget(v.id); setCount(String(v.onHand)); setReason("0"); setNote(""); };
  const save = (e: any) => {
    e.preventDefault();
    const why = [REASONS[Number(reason)]![locale === "id" ? 0 : 1], note.trim()].filter(Boolean).join(": ");
    if (report(adjustStock(target!, count === "" ? NaN : Number(count), why), t("Stok disimpan dan tercatat di log.", "Stock saved and logged."))) setTarget(null);
  };
  return (
    <>
      <PageHead title={t("Stok", "Inventory")} note={writable ? t("Angka yang bisa dijual. Tekan satu kotak untuk mengubahnya.", "Units available to sell. Tap a box to change it.") : t("Angka yang bisa dijual.", "Units available to sell.")}>
        <Search id="stock-search" value={query} onChange={setQuery} label={t("Cari stok", "Find stock")} placeholder={t("Nama atau SKU", "Name or SKU")} />
      </PageHead>
      <Tabs base="admin-inventory" current={shown} label={t("Tingkat stok", "Stock level")} items={[
        { id: "", name: t("Semua", "All"), count: state.variants.length },
        { id: "low", name: t("Hampir habis", "Running low"), count: total("low") },
        { id: "out", name: t("Habis", "Sold out"), count: total("out") },
      ]} />
      {products.length ? (
        <div className="stock-grid">
          {products.map((p) => {
            const sizes = [...new Set(own(p).map((v) => v.size))];
            return (
              <section className="panel stock-card" key={p.id} aria-label={pick(p.name)}>
                <div className="cell-product">
                  <span className="thumb"><ProductArt art={p.art} color={p.colors[0]!} seed={p.id} label="" /></span>
                  <span><strong>{pick(p.name)}</strong><small>{t(`${own(p).reduce((a, v) => a + available(v), 0)} bisa dijual`, `${own(p).reduce((a, v) => a + available(v), 0)} available`)}</small></span>
                </div>
                <table className="size-chart">
                  <thead><tr><th><span className="visually-hidden">{t("Warna", "Colour")}</span></th>{sizes.map((s) => <th key={s}>{s === ONE_SIZE ? t("Satu ukuran", "One size") : s}</th>)}</tr></thead>
                  <tbody>
                    {p.colors.map((c) => (
                      <tr key={c}>
                        <th scope="row"><span className={c === "stripe" ? "dot striped" : "dot"} style={c === "stripe" ? undefined : { background: COLORS[c]?.hex }} />{COLORS[c]?.name[locale]}</th>
                        {sizes.map((s) => {
                          const v = own(p).find((x) => x.color === c && x.size === s);
                          if (!v) return <td key={s} />;
                          const inside = <>{available(v)}{v.reserved > 0 && <small>{t(`+${v.reserved} dipesan`, `+${v.reserved} held`)}</small>}</>;
                          const faded = shown && level(v) !== shown ? " faded" : "";
                          return (
                            <td key={s}>
                              {writable
                                ? <button type="button" className={`stock ${level(v)}${faded}`} onClick={() => start(v)} aria-label={t(`Sesuaikan stok ${v.sku}`, `Adjust stock for ${v.sku}`)} aria-description={`${optionLabel(v, locale)}: ${available(v)}`}>{inside}</button>
                                : <span className={`stock ${level(v)}${faded}`}>{inside}</span>}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </section>
            );
          })}
        </div>
      ) : <Nothing>{t("Tidak ada stok yang cocok.", "No matching stock.")}</Nothing>}
      {selected && (
        <Dialog title={t("Sesuaikan stok", "Adjust stock")} onClose={() => setTarget(null)}>
          <div className="stock-target">
            <span className="thumb"><ProductArt art={owner(selected).art} color={selected.color} seed={selected.productId} label="" /></span>
            <p><strong>{pick(owner(selected).name)}</strong><br />{optionLabel(selected, locale)}<small>{selected.sku}. {t("Sedang dipesan", "Currently reserved")}: {selected.reserved}</small></p>
          </div>
          <form onSubmit={save} noValidate>
            <Field id="new-count" type="number" inputMode="numeric" min={0} label={t("Jumlah di gudang sekarang", "Count on hand now")} value={count} onChange={(e: any) => setCount(e.target.value)} />
            <label className="field" htmlFor="reason"><span>{t("Alasan", "Reason")}</span>
              <select id="reason" value={reason} onChange={(e) => setReason(e.target.value)}>
                {REASONS.map((r, i) => <option key={r[1]} value={i}>{r[locale === "id" ? 0 : 1]}</option>)}
              </select>
            </label>
            <Field id="note" label={t("Catatan (opsional)", "Note (optional)")} value={note} maxLength={120} onChange={(e: any) => setNote(e.target.value)} />
            <button type="submit" className="button primary">{t("Simpan stok", "Save stock")}</button>
          </form>
        </Dialog>
      )}
    </>
  );
}

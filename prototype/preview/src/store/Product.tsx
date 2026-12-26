import { useEffect, useRef, useState } from "react";
import { CARE_LABELS, CareIcon, ProductArt, type ArtView } from "../art";
import { flyToBag, tappedColor } from "../motion";
import { CATEGORIES, COLORS, ONE_SIZE, priceOf, SHIPPING_METHODS, SIZE_GUIDE } from "../data";
import { unitPrice } from "../domain";
import { addToCart, available, useStore } from "../store";
import { Dialog, Icon, Stepper, toast, useI18n } from "../ui";
import { ProductCard } from "./Browse";
import { Dyed } from "./Dyed";
import { Spin } from "./Spin";

const VIEWS: ArtView[] = ["front", "back", "detail"];

export function ProductPage({ slug, onAdded }: { slug: string; onAdded: () => void }) {
  const state = useStore();
  const { t, money, pick, locale, day } = useI18n();
  const product = state.products.find((p) => p.slug === slug && p.status === "published");
  const [color, setColor] = useState(() => {
    const wanted = tappedColor(slug);
    return wanted && product?.colors.includes(wanted) ? wanted : product?.colors[0] ?? "";
  });
  const [turning, setTurning] = useState(false);
  const flying = useRef(false);
  const [size, setSize] = useState(() => (product?.sizes[0] === ONE_SIZE ? ONE_SIZE : ""));
  const [qty, setQty] = useState(1);
  const [error, setError] = useState("");
  const [guide, setGuide] = useState(false);
  const [view, setView] = useState(0);
  const [showBar, setShowBar] = useState(false);
  const track = useRef<HTMLDivElement | null>(null);
  const buyButton = useRef<HTMLButtonElement | null>(null);
  const sizeGroup = useRef<HTMLFieldSetElement | null>(null);

  // A bar with the buy button appears on small screens once the real one scrolls away.
  useEffect(() => {
    const node = buyButton.current;
    if (!node) return;
    const observer = new IntersectionObserver(([entry]) => setShowBar(!entry!.isIntersecting && entry!.boundingClientRect.top < 0));
    observer.observe(node);
    return () => observer.disconnect();
  }, [product?.id]);

  if (!product) {
    return (
      <div className="empty page">
        <h1>{t("Produk tidak ditemukan", "Product not found")}</h1>
        <a className="button secondary" href="#shop">{t("Lihat semua produk", "See all products")}</a>
      </div>
    );
  }

  const { price, compareAt } = unitPrice(priceOf(product), Date.now());
  const variants = state.variants.filter((v) => v.productId === product.id);
  const variant = variants.find((v) => v.color === color && v.size === size);
  const inCart = state.cart.find((i) => i.variantId === variant?.id)?.qty ?? 0;
  const canAdd = variant ? Math.max(0, available(variant) - inCart) : 0;
  const soldOut = variants.every((v) => available(v) === 0);
  const category = CATEGORIES.find((c) => c.id === product.categoryId)!;
  const name = pick(product.name);
  const viewName = (v: ArtView) => ({ front: t("tampak depan", "front"), back: t("tampak belakang", "back"), detail: t("detail bahan", "fabric detail") })[v];

  const show = (index: number) => {
    setTurning(false);
    const node = track.current;
    const next = (index + VIEWS.length) % VIEWS.length;
    node?.scrollTo({ left: node.clientWidth * next, behavior: "smooth" });
    setView(next);
  };

  const choose = (next: string) => { setSize(next); setError(""); setQty(1); };

  const add = (e: any) => {
    const button = e.currentTarget as HTMLElement;
    if (flying.current) return;
    if (!variant) {
      setError(t("Pilih ukuran dulu.", "Choose a size first."));
      sizeGroup.current?.scrollIntoView({ block: "center" });
      sizeGroup.current?.querySelector<HTMLInputElement>("input:not(:disabled)")?.focus();
      return;
    }
    if (addToCart(variant.id, Math.min(qty, canAdd)) === "ok") {
      setQty(1);
      flying.current = true;
      // The garment flies to the bag first, then the cart opens.
      void flyToBag(track.current?.children[view]?.querySelector("svg") ?? null, button).then(() => {
        flying.current = false;
        toast(t("Ditambahkan ke keranjang.", "Added to your cart."));
        onAdded();
      });
    } else {
      setError(t("Stok ukuran ini sudah semua ada di keranjang Anda.", "All the stock in this size is already in your cart."));
    }
  };

  const addLabel = soldOut ? t("Stok habis", "Sold out") : variant && canAdd === 0 ? t("Tidak bisa ditambah", "None left to add") : t("Tambah ke keranjang", "Add to cart");
  const blocked = soldOut || (!!variant && canAdd === 0);

  return (
    <div className="product-page">
      <nav className="crumbs" aria-label={t("Jejak halaman", "Breadcrumb")}>
        <a href="#home">{t("Beranda", "Home")}</a>
        <a href={`#shop-${category.slug}`}>{pick(category.name)}</a>
        <span aria-current="page">{name}</span>
      </nav>

      <div className="product">
        <section className="gallery" aria-label={t("Gambar produk", "Product pictures")}>
          <div className={turning ? "stage turning" : "stage"}>
          <div
            className="track" ref={track} tabIndex={turning ? -1 : 0}
            onScroll={(e) => setView(Math.round(e.currentTarget.scrollLeft / Math.max(1, e.currentTarget.clientWidth)))}
            onKeyDown={(e) => { if (e.key === "ArrowRight") { e.preventDefault(); show(view + 1); } if (e.key === "ArrowLeft") { e.preventDefault(); show(view - 1); } }}
          >
            {VIEWS.map((v) => (
              <div className="slide" key={v}>
                <Dyed art={product.art} color={color} seed={product.id} view={v} label={`${name}, ${COLORS[color]?.name[locale]}, ${viewName(v)}`} />
              </div>
            ))}
          </div>
          {turning && <Spin key={color} art={product.art} color={color} name={name} />}
          <button type="button" className="button sun spin-toggle" aria-pressed={turning} onClick={() => setTurning(!turning)}>
            {turning ? t("Tutup 3D", "Close 3D") : t("Putar 3D", "Turn in 3D")}
          </button>
          </div>
          <div className="gallery-controls">
            <button type="button" className="icon-button" onClick={() => show(view - 1)} aria-label={t("Gambar sebelumnya", "Previous picture")}><Icon name="left" /></button>
            <div className="thumbs">
              {VIEWS.map((v, i) => (
                <button type="button" key={v} aria-label={viewName(v)} aria-pressed={!turning && view === i} onClick={() => show(i)}>
                  <ProductArt art={product.art} color={color} seed={product.id} view={v} label="" />
                </button>
              ))}
            </div>
            <button type="button" className="icon-button" onClick={() => show(view + 1)} aria-label={t("Gambar berikutnya", "Next picture")}><Icon name="right" /></button>
          </div>
        </section>

        <section className="buy">
          <h1>{name}</h1>
          <p className="price">
            {money(price)} {compareAt !== null && <s aria-label={t("Harga sebelumnya", "Previous price") + " " + money(compareAt)}>{money(compareAt)}</s>}
          </p>
          {compareAt !== null && product.scheduled && <p className="hint">{t("Harga promo sampai", "Offer price until")} {day(product.scheduled.endsAt - 1)}.</p>}
          <p>{pick(product.summary)}</p>

          <fieldset className="options">
            <legend>{t("Warna", "Colour")}: <strong>{COLORS[color]?.name[locale]}</strong></legend>
            <div className="color-options">
              {product.colors.map((c) => (
                <label key={c} className="swatch">
                  <input type="radio" id={`color-${c}`} name="color" value={c} checked={c === color} onChange={() => { setColor(c); setError(""); setQty(1); }} />
                  <span className={c === "stripe" ? "dot striped" : "dot"} style={{ background: c === "stripe" ? undefined : COLORS[c]?.hex }} />
                  <span className="visually-hidden">{COLORS[c]?.name[locale]}</span>
                </label>
              ))}
            </div>
          </fieldset>

          {product.sizes[0] !== ONE_SIZE && (
            <fieldset className="options" ref={sizeGroup} aria-describedby={error ? "buy-error" : undefined}>
              <legend>{t("Ukuran", "Size")}</legend>
              <div className="sizes">
                {product.sizes.map((s) => {
                  const stock = available(variants.find((v) => v.color === color && v.size === s)!);
                  return (
                    <label key={s} className={stock ? "size" : "size out"}>
                      <input type="radio" id={`size-${s}`} name="size" value={s} checked={s === size} disabled={!stock} onChange={() => choose(s)} />
                      <span>{s}</span>
                      {!stock && <span className="visually-hidden">{t("habis", "sold out")}</span>}
                    </label>
                  );
                })}
              </div>
              <button type="button" className="link" onClick={() => setGuide(true)}>{t("Panduan ukuran", "Size guide")}</button>
            </fieldset>
          )}

          <p className="stock-line">
            {soldOut ? t("Semua ukuran sedang habis.", "Every size is sold out.") : variant ? (available(variant) ? t("Tersedia", "In stock") : t("Warna dan ukuran ini habis.", "This colour and size is sold out.")) : t("Pilih ukuran untuk melihat ketersediaan.", "Choose a size to check availability.")}
          </p>
          <div className="buy-row">
            <Stepper value={Math.min(qty, Math.max(1, canAdd || 1))} max={Math.max(1, Math.min(99, canAdd || 1))} onChange={setQty} label={t("Jumlah", "Quantity")} />
            <button type="button" ref={buyButton} className="button primary" disabled={blocked} onClick={add}>{addLabel}</button>
          </div>
          {error && <p className="error" id="buy-error" role="alert">{error}</p>}
          {inCart > 0 && <p className="hint">{t(`${inCart} sudah ada di keranjang.`, `${inCart} already in your cart.`)}</p>}

          <div className="care-label">
            <p className="care-brand">LABEL 01</p>
            <p>{pick(product.composition)}</p>
            {product.weight && <p>{t("Berat kain", "Fabric weight")} {product.weight}</p>}
            <ul>
              {product.care.map((c) => (
                <li key={c}><CareIcon code={c} /><span>{pick(CARE_LABELS[c])}</span></li>
              ))}
            </ul>
          </div>

          <details className="accordion">
            <summary>{t("Pengiriman", "Delivery")}</summary>
            <ul>{SHIPPING_METHODS.map((m) => <li key={m.code}>{m.name[locale]}: {m.eta[locale]}, {money(m.price)} ({t("tarif contoh", "sample rate")})</li>)}</ul>
          </details>
          <details className="accordion">
            <summary>{t("Retur dan tukar", "Returns and exchanges")}</summary>
            <p>{t("Belum ditetapkan oleh pemilik toko.", "Not yet decided by the owner.")}</p>
          </details>
          <details className="accordion">
            <summary>{t("Foto dan model 3D", "Photos and 3D model")}</summary>
            <p>{t("Gambar dan putaran 3D di sini dibuat dari ilustrasi. Penampil untuk model 3D produk asli dibangun di fase M5.", "The pictures and the 3D turn here are made from drawings. A viewer for real product 3D models is built in phase M5.")}</p>
          </details>
        </section>
      </div>

      {product.related.length > 0 && (
        <section className="section" aria-labelledby="related-heading">
          <h2 id="related-heading">{t("Cocok dipadukan", "Wear it with")}</h2>
          <div className="grid">
            {product.related.map((id) => state.products.find((p) => p.id === id && p.status === "published")).map((p) => p && <ProductCard key={p.id} product={p} />)}
          </div>
        </section>
      )}

      {showBar && !soldOut && (
        <div className="sticky-buy only-narrow">
          <p><span>{name}</span><strong>{money(price)}</strong></p>
          <button type="button" className="button primary" disabled={blocked} onClick={add}>{variant ? t("Tambah", "Add") : t("Pilih ukuran", "Choose size")}</button>
        </div>
      )}

      {guide && (
        <Dialog title={t("Panduan ukuran", "Size guide")} onClose={() => setGuide(false)}>
          {(() => {
            const table = SIZE_GUIDE[product.categoryId === 2 ? "bottom" : "top"];
            return (
              <div className="table-scroll">
                <table>
                  <thead><tr>{table.headers.map((h) => <th key={h.en} scope="col">{pick(h)}</th>)}</tr></thead>
                  <tbody>{table.rows.map((row) => <tr key={row[0]}>{row.map((cell, i) => (i === 0 ? <th key={i} scope="row">{cell}</th> : <td key={i}>{cell}</td>))}</tr>)}</tbody>
                </table>
              </div>
            );
          })()}
          <p className="hint">{t("Angka contoh. Ukur pakaian yang pas di badan Anda lalu bandingkan.", "Sample figures. Measure a garment that fits you and compare.")}</p>
        </Dialog>
      )}
    </div>
  );
}

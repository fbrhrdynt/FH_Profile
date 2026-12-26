import { useRef, useState } from "react";
import { SHIPPING_METHODS } from "../data";
import {
  applyCoupon, cartProblems, cartQuote, confirmPayment, expireOrder, placeOrder, removeCoupon, reorder,
  updateDraft, useStore, type CheckoutDraft, type CouponError, type Order,
} from "../store";
import { Field, go, StatusBadge, STATUS_LABEL, toast, useCouponMessage, useI18n, useNow } from "../ui";
import { ProductArt } from "../art";

const SAMPLE: Partial<CheckoutDraft> = {
  email: "pembeli.contoh@example.com", name: "Pembeli Contoh", phone: "0800 1234 5678",
  address: "Jl. Contoh No. 10, RT 01/RW 02", city: "Kota Contoh", postal: "12345",
};

type Errors = Partial<Record<"email" | "name" | "phone" | "address" | "city" | "postal", string>>;

function Summary() {
  const state = useStore();
  const { t, money, pick } = useI18n();
  const describe = useCouponMessage();
  const [code, setCode] = useState("");
  const [problem, setProblem] = useState<{ reason: CouponError; shortfall: number } | null>(null);
  const [open, setOpen] = useState(false);
  const q = cartQuote(state, state.draft.shippingCode);
  if (!q) return null;
  const apply = (e: any) => {
    e.preventDefault();
    const result = applyCoupon(code);
    if (result.ok) { setCode(""); setProblem(null); toast(t("Voucher dipakai.", "Voucher applied.")); }
    else setProblem(result);
  };
  const stale = state.couponCode && q.couponRejection ? { reason: q.couponRejection, shortfall: q.couponShortfall } : null;
  const shown = problem ?? stale;
  return (
    <aside className="summary" aria-labelledby="summary-heading">
      <button type="button" className="summary-toggle only-narrow" aria-expanded={open} aria-controls="summary-body" onClick={() => setOpen(!open)}>
        <span>{open ? t("Tutup ringkasan", "Hide summary") : t("Ringkasan dan voucher", "Summary and voucher")}</span>
        <strong>{money(q.total)}</strong>
      </button>
      <div id="summary-body" className={open ? "summary-body open" : "summary-body"}>
        <h2 id="summary-heading">{t("Ringkasan pesanan", "Order summary")}</h2>
        <ul className="summary-lines">
          {q.lines.map((line) => {
            const v = state.variants.find((x) => x.id === line.variantId)!;
            const p = state.products.find((x) => x.id === v.productId)!;
            return (
              <li key={v.id}>
                <span className="thumb"><ProductArt art={p.art} color={v.color} seed={p.id} label="" /></span>
                <span>{pick(p.name)}<small>{v.size !== "OS" ? `${t("Ukuran", "Size")} ${v.size}, ` : ""}{line.quantity}×</small></span>
                <span>{money(line.subtotal)}</span>
              </li>
            );
          })}
        </ul>
        <form className="coupon" onSubmit={apply} noValidate>
          <label htmlFor="coupon-code">{t("Kode voucher", "Voucher code")}</label>
          <div className="row">
            <input id="coupon-code" autoCapitalize="characters" autoComplete="off" value={code} aria-invalid={shown ? true : undefined} aria-describedby={shown ? "coupon-error" : "coupon-hint"} onChange={(e) => { setCode(e.target.value); setProblem(null); }} />
            <button type="submit" className="button secondary" disabled={!code.trim()}>{t("Pakai", "Apply")}</button>
          </div>
          {shown ? <p className="error" id="coupon-error" role="alert">{describe(shown.reason, shown.shortfall)}</p> : <p className="hint" id="coupon-hint">{t("Kode contoh: SELAMATDATANG, HEMAT50, ATASAN15, ONGKIRGRATIS", "Sample codes: SELAMATDATANG, HEMAT50, ATASAN15, ONGKIRGRATIS")}</p>}
          {state.couponCode && (
            <p className="applied">
              <span>{state.couponCode}{!q.couponRejection && q.shippingDiscount > 0 && q.discount === 0 ? ` (${t("ongkir", "delivery")})` : ""}</span>
              <button type="button" className="link" onClick={() => { removeCoupon(); setProblem(null); }}>{t("Lepas", "Remove")}</button>
            </p>
          )}
        </form>
        <dl className="totals">
          <div><dt>{t("Subtotal", "Subtotal")}</dt><dd>{money(q.subtotal)}</dd></div>
          {q.discount > 0 && <div className="discount"><dt>{t("Diskon voucher", "Voucher discount")}</dt><dd>−{money(q.discount)}</dd></div>}
          <div><dt>{t("Ongkir", "Delivery")}</dt><dd>{q.shippingDiscount > 0 && <s>{money(q.shipping + q.shippingDiscount)}</s>} {q.shipping === 0 ? t("Gratis", "Free") : money(q.shipping)}</dd></div>
          <div className="grand"><dt>{t("Total", "Total")}</dt><dd>{money(q.total)}</dd></div>
          <div className="tax"><dt>{t(`Sudah termasuk pajak ${state.settings.taxRate / 100}% (contoh)`, `Includes ${state.settings.taxRate / 100}% tax (sample)`)}</dt><dd>{money(q.tax)}</dd></div>
        </dl>
      </div>
    </aside>
  );
}

export function Checkout() {
  const state = useStore();
  const { t, money, locale } = useI18n();
  const describe = useCouponMessage();
  const [errors, setErrors] = useState<Errors>({});
  const [failure, setFailure] = useState("");
  const [busy, setBusy] = useState(false);
  const submitting = useRef(false);
  const d = state.draft;
  const problems = cartProblems(state);

  if (!state.cart.length) {
    return (
      <div className="empty page">
        <h1>{t("Keranjang kosong", "Your cart is empty")}</h1>
        <p>{t("Tambahkan produk sebelum checkout.", "Add something before checking out.")}</p>
        <a className="button primary" href="#shop">{t("Lihat produk", "Browse products")}</a>
      </div>
    );
  }

  const field = (name: keyof Errors) => ({
    value: d[name], error: errors[name],
    onChange: (e: any) => { updateDraft({ [name]: e.target.value }); setErrors((x) => ({ ...x, [name]: undefined })); },
  });

  const validate = (): Errors => {
    const found: Errors = {};
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(d.email.trim())) found.email = t("Isi email yang benar, mis. nama@contoh.com.", "Enter a valid email, like name@example.com.");
    if (d.name.trim().length < 2) found.name = t("Isi nama penerima.", "Enter the recipient's name.");
    if (d.phone.replace(/\D/g, "").length < 8) found.phone = t("Isi nomor HP, minimal 8 angka.", "Enter a phone number of at least 8 digits.");
    if (d.address.trim().length < 8) found.address = t("Isi alamat lengkap dengan nomor rumah.", "Enter the full street address.");
    if (d.city.trim().length < 2) found.city = t("Isi kota atau kabupaten.", "Enter the city.");
    if (!/^\d{5}$/.test(d.postal.trim())) found.postal = t("Kode pos terdiri dari 5 angka.", "A postcode has 5 digits.");
    return found;
  };

  const submit = (e: any) => {
    e.preventDefault();
    if (submitting.current) return;
    const found = validate();
    setErrors(found);
    setFailure("");
    const first = Object.keys(found)[0];
    if (first) { document.getElementById(first)?.focus(); return; }
    submitting.current = true;
    setBusy(true);
    const result = placeOrder();
    if (result.ok) { go(`order-${result.number}`); return; }
    submitting.current = false;
    setBusy(false);
    setFailure(result.error === "coupon" ? describe(result.reason, 0) + " " + t("Lepas voucher atau sesuaikan keranjang.", "Remove the voucher or change your cart.")
      : t("Stok berubah. Buka keranjang untuk memperbarui.", "Stock changed. Open your cart to update it."));
  };

  const freeFrom = state.settings.freeShippingFrom;
  const subtotal = cartQuote(state, "regular");

  return (
    <div className="checkout">
      <div className="checkout-main">
        <h1>{t("Checkout", "Checkout")}</h1>
        <p className="hint">{t("Data yang Anda ketik hanya disimpan di browser ini dan tidak dikirim ke mana pun.", "What you type stays in this browser and is sent nowhere.")}</p>
        <button type="button" className="link" onClick={() => { updateDraft(SAMPLE); setErrors({}); }}>{t("Isi dengan data contoh", "Fill in sample details")}</button>
        {problems.size > 0 && <p className="error" role="alert">{t("Ada barang di keranjang yang stoknya berubah. Perbarui keranjang dulu.", "Some cart items changed stock. Update your cart first.")}</p>}
        <form id="checkout-form" onSubmit={submit} noValidate>
          <fieldset>
            <legend>{t("1. Kontak", "1. Contact")}</legend>
            <Field id="email" type="email" autoComplete="email" label={t("Email", "Email")} hint={t("Konfirmasi pesanan dikirim ke sini.", "The order confirmation goes here.")} {...field("email")} />
            <Field id="name" autoComplete="name" label={t("Nama penerima", "Recipient name")} {...field("name")} />
            <Field id="phone" type="tel" autoComplete="tel" inputMode="tel" label={t("Nomor HP", "Phone")} {...field("phone")} />
          </fieldset>
          <fieldset>
            <legend>{t("2. Alamat dan pengiriman", "2. Address and delivery")}</legend>
            <Field id="address" autoComplete="street-address" label={t("Alamat", "Street address")} {...field("address")} />
            <div className="two">
              <Field id="city" autoComplete="address-level2" label={t("Kota atau kabupaten", "City")} {...field("city")} />
              <Field id="postal" autoComplete="postal-code" inputMode="numeric" maxLength={5} label={t("Kode pos", "Postcode")} {...field("postal")} />
            </div>
            <div className="choices" role="radiogroup" aria-label={t("Metode pengiriman", "Delivery method")}>
              {SHIPPING_METHODS.map((m) => {
                const free = freeFrom !== null && subtotal !== null && subtotal.subtotal - subtotal.discount >= freeFrom;
                return (
                  <label key={m.code} className="choice">
                    <input type="radio" id={`ship-${m.code}`} name="shipping" checked={d.shippingCode === m.code} onChange={() => updateDraft({ shippingCode: m.code })} />
                    <span><strong>{m.name[locale]}</strong><small>{m.eta[locale]}, {t("tarif contoh", "sample rate")}</small></span>
                    <span>{free ? t("Gratis", "Free") : money(m.price)}</span>
                  </label>
                );
              })}
            </div>
          </fieldset>
          <fieldset>
            <legend>{t("3. Pembayaran", "3. Payment")}</legend>
            <div className="choices">
              <label className="choice">
                <input type="radio" id="pay-qris" name="method" checked={d.method === "qris"} onChange={() => updateDraft({ method: "qris" })} />
                <span><strong>QRIS</strong><small>{t(`Bayar dalam ${state.settings.qrisMinutes} menit`, `Pay within ${state.settings.qrisMinutes} minutes`)}</small></span>
              </label>
              <label className="choice">
                <input type="radio" id="pay-va" name="method" checked={d.method === "bank_va"} onChange={() => updateDraft({ method: "bank_va" })} />
                <span><strong>{t("Virtual account bank", "Bank virtual account")}</strong><small>{t(`Bayar dalam ${state.settings.vaHours} jam`, `Pay within ${state.settings.vaHours} hours`)}</small></span>
              </label>
              <label className="choice disabled">
                <input type="radio" name="method" disabled />
                <span><strong>{t("Kartu dan e-wallet", "Cards and e-wallets")}</strong><small>{t("Tersedia setelah penyedia pembayaran menyetujui akun toko.", "Available once a payment provider approves the store.")}</small></span>
              </label>
            </div>
          </fieldset>
          {failure && <p className="error" role="alert">{failure}</p>}
          <button type="submit" className="button primary wide" disabled={busy || problems.size > 0}>
            {busy ? t("Membuat pesanan…", "Placing order…") : t("Buat pesanan", "Place order")}
          </button>
        </form>
      </div>
      <Summary />
    </div>
  );
}

/** A square that looks like a payment code but encodes nothing, and says so. */
function SampleCode({ seed, label }: { seed: string; label: string }) {
  let h = 0;
  for (const c of seed) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  const cells: string[] = [];
  for (let y = 0; y < 21; y++) for (let x = 0; x < 21; x++) {
    h = (h * 1103515245 + 12345) >>> 0;
    if ((h >>> 16) % 2) cells.push(`M${x} ${y}h1v1h-1z`);
  }
  return (
    <svg className="sample-code" viewBox="-1 -1 23 23" role="img" aria-label={label}>
      <rect x="-1" y="-1" width="23" height="23" fill="#fff" />
      <path d={cells.join("")} fill="#171B2C" opacity=".35" />
      <rect x="-1" y="7.500" width="23" height="6" fill="#171B2C" />
      <text x="10.500" y="11.900" textAnchor="middle" className="sample-word">CONTOH</text>
    </svg>
  );
}

async function copy(text: string, done: string, failed: string) {
  try { await navigator.clipboard.writeText(text); toast(done); }
  catch { toast(failed); }
}

function OrderDetails({ order }: { order: Order }) {
  const { t, money, pick, when } = useI18n();
  return (
    <>
      <ul className="order-lines">
        {order.lines.map((l) => (
          <li key={l.variantId}><span>{pick(l.name)}<small>{l.option}, {l.qty}×</small></span><span>{money(l.total + l.discount)}</span></li>
        ))}
      </ul>
      <dl className="totals">
        <div><dt>{t("Subtotal", "Subtotal")}</dt><dd>{money(order.subtotal)}</dd></div>
        {order.discount > 0 && <div className="discount"><dt>{t("Diskon", "Discount")} ({order.couponCode})</dt><dd>−{money(order.discount)}</dd></div>}
        <div><dt>{t("Ongkir", "Delivery")}</dt><dd>{order.shipping ? money(order.shipping) : t("Gratis", "Free")}</dd></div>
        <div className="grand"><dt>{t("Total", "Total")}</dt><dd>{money(order.total)}</dd></div>
      </dl>
      <h2>{t("Dikirim ke", "Delivering to")}</h2>
      <p>{order.name}<br />{order.address}<br />{order.city} {order.postal}<br />{order.phone}</p>
      <h2>{t("Riwayat", "History")}</h2>
      <ol className="timeline">
        {order.history.map((h, i) => <li key={i}><time>{when(h.at)}</time><span>{pick(STATUS_LABEL[h.to])}{h.note && <small>{pick(h.note)}</small>}</span></li>)}
      </ol>
    </>
  );
}

/** A rubber stamp for a paid order, with a few scraps of cloth thrown up as it lands. */
function Stamp() {
  const { t } = useI18n();
  return (
    <div className="stamp-wrap" aria-hidden="true">
      <span className="stamp">{t("Lunas", "Paid")}</span>
      <span className="burst">{Array.from({ length: 14 }, (_, i) => <i key={i} style={{ "--i": i }} />)}</span>
    </div>
  );
}

export function OrderPage({ number }: { number: string }) {
  const state = useStore();
  const { t, money, clock } = useI18n();
  const now = useNow(1000);
  const order = state.orders.find((o) => o.number === number && o.mine);

  if (!order) {
    return (
      <div className="empty page">
        <h1>{t("Pesanan tidak ditemukan", "Order not found")}</h1>
        <p>{t("Pesanan hanya bisa dibuka dari browser yang membuatnya.", "An order opens only in the browser that placed it.")}</p>
        <a className="button secondary" href="#orders">{t("Pesanan saya", "My orders")}</a>
      </div>
    );
  }

  const left = Math.max(0, Math.floor((order.deadline - now) / 1000));
  const remaining = `${String(Math.floor(left / 3600)).padStart(2, "0")}:${String(Math.floor((left % 3600) / 60)).padStart(2, "0")}:${String(left % 60).padStart(2, "0")}`;
  const va = "0000 0000 0000 0000";

  return (
    <div className="order-page">
      <p className="order-number">{t("Pesanan", "Order")} {order.number} <StatusBadge status={order.status} /></p>

      {order.status === "pending_payment" && (
        <>
          <h1>{t("Selesaikan pembayaran", "Complete your payment")}</h1>
          <p className="amount">{money(order.total)}</p>
          <p>{t("Bayar sebelum", "Pay before")} <strong>{clock(order.deadline)}</strong>. {t("Sisa waktu", "Time left")} <span className="tabular">{remaining}</span></p>
          {order.method === "qris" ? (
            <div className="pay-box">
              <SampleCode seed={order.number} label={t("Gambar contoh, bukan kode QR yang bisa dibayar", "Sample picture, not a payable QR code")} />
              <p>{t("Di toko sungguhan, kode QRIS dari penyedia pembayaran tampil di sini. Gambar ini tidak bisa dipakai membayar.", "A live store shows the provider's QRIS code here. This picture can't be used to pay.")}</p>
            </div>
          ) : (
            <div className="pay-box">
              <p>Bank Contoh, virtual account</p>
              <p className="va tabular">{va}</p>
              <button type="button" className="button secondary" onClick={() => copy(va, t("Nomor disalin.", "Number copied."), t("Tidak bisa menyalin. Salin manual.", "Couldn't copy. Copy it by hand."))}>{t("Salin nomor", "Copy number")}</button>
              <p className="hint">{t("Nomor contoh, bukan rekening.", "A sample number, not an account.")}</p>
            </div>
          )}
          <button type="button" className="button secondary" onClick={() => toast(t("Belum ada pembayaran yang masuk.", "No payment received yet."))}>{t("Cek status", "Check status")}</button>
          <div className="simulate">
            <h2>{t("Kontrol pratinjau", "Preview controls")}</h2>
            <p>{t("Tombol ini menggantikan notifikasi penyedia pembayaran. Di produksi, status hanya berubah setelah server memverifikasinya.", "These stand in for the payment provider's notification. In production, status changes only after the server verifies it.")}</p>
            <div className="row">
              <button type="button" className="button primary" onClick={() => confirmPayment(order.number)}>{t("Simulasikan pembayaran berhasil", "Simulate a successful payment")}</button>
              <button type="button" className="button secondary" onClick={() => expireOrder(order.number)}>{t("Simulasikan kedaluwarsa", "Simulate expiry")}</button>
            </div>
          </div>
        </>
      )}

      {order.status === "expired" && (
        <>
          <h1>{t("Waktu pembayaran habis", "The payment window closed")}</h1>
          <p>{t("Pesanan ini ditutup dan stoknya sudah dikembalikan.", "This order is closed and its stock has been released.")}</p>
          <div className="row">
            <button type="button" className="button primary" onClick={() => { const added = reorder(order.number); toast(added ? t("Barang dimasukkan lagi ke keranjang.", "Items are back in your cart.") : t("Stok barang ini sudah habis.", "These items are sold out.")); if (added) go("checkout"); }}>{t("Pesan ulang", "Order again")}</button>
          </div>
          <div className="simulate">
            <h2>{t("Kontrol pratinjau", "Preview controls")}</h2>
            <p>{t("Pembayaran kadang masuk setelah waktunya habis. Uang tidak boleh hilang begitu saja.", "A payment can arrive after the window closes. It must not be lost.")}</p>
            <button type="button" className="button secondary" onClick={() => confirmPayment(order.number)}>{t("Simulasikan pembayaran terlambat", "Simulate a late payment")}</button>
          </div>
        </>
      )}

      {!["pending_payment", "expired"].includes(order.status) && (
        <>
          {["paid", "processing", "shipped", "delivered", "completed"].includes(order.status) && <Stamp />}
          <h1>
            {order.status === "needs_review" ? t("Pembayaran diterima, sedang kami periksa", "Payment received, being checked")
              : order.status === "cancelled" ? t("Pesanan dibatalkan", "Order cancelled")
              : order.status === "refunded" ? t("Dana dikembalikan", "Payment refunded")
              : t("Pesanan dikonfirmasi", "Order confirmed")}
          </h1>
          {order.status === "paid" && <p>{t("Pembayaran sudah diverifikasi. Berikutnya pesanan dikemas.", "Your payment is verified. Packing comes next.")}</p>}
          {order.status === "needs_review" && <p>{t("Pembayaran masuk setelah batas waktu, jadi toko memeriksa stok sebelum memprosesnya.", "The payment arrived after the deadline, so the store checks stock before going ahead.")}</p>}
          {order.tracking && <p>{t("Nomor resi", "Tracking number")}: <strong>{order.tracking}</strong></p>}
        </>
      )}

      <OrderDetails order={order} />
      <p><a className="button secondary" href="#shop">{t("Lanjut belanja", "Keep shopping")}</a></p>
    </div>
  );
}

export function Orders() {
  const { orders } = useStore();
  const { t, money, when } = useI18n();
  const mine = orders.filter((o) => o.mine);
  return (
    <div className="order-page">
      <h1>{t("Pesanan saya", "My orders")}</h1>
      <p className="hint">{t("Akun pelanggan (daftar, masuk, alamat tersimpan) dibangun di fase M2 dan M3. Pratinjau menampilkan pesanan yang dibuat di browser ini.", "Customer accounts (sign-up, sign-in, saved addresses) come in phases M2 and M3. The preview lists orders made in this browser.")}</p>
      {mine.length ? (
        <ul className="order-list">
          {mine.map((o) => (
            <li key={o.number}>
              <a href={`#order-${o.number}`}><strong>{o.number}</strong><small>{when(o.createdAt)}</small></a>
              <StatusBadge status={o.status} />
              <span>{money(o.total)}</span>
            </li>
          ))}
        </ul>
      ) : (
        <div className="empty">
          <p>{t("Belum ada pesanan.", "No orders yet.")}</p>
          <a className="button primary" href="#shop">{t("Lihat produk", "Browse products")}</a>
        </div>
      )}
    </div>
  );
}

const INFO: Record<string, { id: string; en: string; needs: [string, string] }> = {
  pengiriman: { id: "Pengiriman", en: "Delivery", needs: ["wilayah kirim, kurir, tarif, dan waktu proses", "delivery areas, couriers, rates and handling time"] },
  retur: { id: "Retur dan tukar", en: "Returns and exchanges", needs: ["jangka waktu retur, syarat barang, dan cara pengembalian dana", "the return window, item conditions and how refunds are paid"] },
  privasi: { id: "Privasi", en: "Privacy", needs: ["data apa yang dikumpulkan, alasannya, lama penyimpanan, dan kontak", "what data is collected, why, how long it is kept and whom to contact"] },
  syarat: { id: "Syarat dan ketentuan", en: "Terms", needs: ["badan usaha, alamat, dan ketentuan jual beli", "the legal entity, address and terms of sale"] },
};

export function InfoPage({ slug }: { slug: string }) {
  const { t, locale } = useI18n();
  const info = INFO[slug] ?? INFO.pengiriman!;
  return (
    <div className="order-page">
      <h1>{info[locale]}</h1>
      <p>{t(`Halaman ini menunggu pemilik toko. Yang perlu diisi: ${info.needs[0]}.`, `This page is waiting for the store owner. It needs: ${info.needs[1]}.`)}</p>
      <p className="hint">{t("Kami tidak menulis kebijakan karangan, karena pelanggan akan mengandalkannya.", "No policy is invented here, because customers would rely on it.")}</p>
    </div>
  );
}

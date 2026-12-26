import { useState } from "react";
import { ProductArt } from "../art";
import { can, canMove, type OrderStatus, type Permission } from "../domain";
import { changeOrder, useStore, type Order, type OrderLine } from "../store";
import { Dialog, Field, Icon, StatusBadge, STATUS_LABEL, useI18n } from "../ui";
import { mask, Nothing, PageHead, Search, Tabs, useAdminMessage } from "./shared";

const VIEWS: { id: string; name: [string, string]; holds: OrderStatus[] | null }[] = [
  { id: "", name: ["Semua", "All"], holds: null },
  { id: "review", name: ["Perlu ditinjau", "Needs review"], holds: ["needs_review"] },
  { id: "pack", name: ["Perlu dikemas", "To pack"], holds: ["paid"] },
  { id: "ship", name: ["Perlu dikirim", "To ship"], holds: ["processing"] },
  { id: "unpaid", name: ["Belum bayar", "Unpaid"], holds: ["pending_payment"] },
  { id: "sent", name: ["Dikirim", "Shipped"], holds: ["shipped"] },
  { id: "done", name: ["Selesai", "Done"], holds: ["delivered", "completed"] },
  { id: "closed", name: ["Batal", "Closed"], holds: ["cancelled", "expired", "refunded"] },
];

function LineArt({ line }: { line: OrderLine }) {
  const { products, variants } = useStore();
  const product = products.find((p) => p.id === line.productId);
  const variant = variants.find((v) => v.id === line.variantId);
  if (!product) return null;
  return <span className="thumb"><ProductArt art={product.art} color={variant?.color ?? product.colors[0]!} seed={product.id} label="" /></span>;
}

export function OrdersAdmin({ view }: { view: string }) {
  const state = useStore();
  const { t, money, when, pick, locale } = useI18n();
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const masked = !can(state.role, "customers:read_pii") && !can(state.role, "orders:fulfil");
  const active = VIEWS.find((v) => v.id === view) ?? VIEWS[0]!;
  const inView = (o: Order, v: (typeof VIEWS)[number]) => !v.holds || v.holds.includes(o.status);
  const needle = query.trim().toLowerCase();
  const orders = state.orders
    // A role that may not see names may not find people by name either.
    .filter((o) => inView(o, active) && (!needle || (masked ? o.number : `${o.number} ${o.name}`).toLowerCase().includes(needle)))
    .sort((a, b) => b.createdAt - a.createdAt);
  const current = state.orders.find((o) => o.number === open);
  return (
    <>
      <PageHead title={t("Pesanan", "Orders")}>
        <Search id="order-search" value={query} onChange={setQuery} label={t("Cari pesanan", "Find an order")} placeholder={masked ? t("Nomor pesanan", "Order number") : t("Nomor atau nama", "Number or name")} />
      </PageHead>
      <Tabs base="admin-orders" current={active.id} label={t("Status pesanan", "Order status")} items={VIEWS.map((v) => ({ id: v.id, name: v.name[locale === "id" ? 0 : 1], count: state.orders.filter((o) => inView(o, v)).length }))} />
      {orders.length ? (
        <div className="table-scroll">
          <table className="order-table">
            <thead><tr><th>{t("Pesanan", "Order")}</th><th>{t("Barang", "Items")}</th><th>{t("Pelanggan", "Customer")}</th><th>{t("Status", "Status")}</th><th className="num">{t("Total", "Total")}</th></tr></thead>
            <tbody>
              {orders.map((o) => (
                <tr key={o.number}>
                  <td className="o-number"><button type="button" className="row-open" onClick={() => setOpen(o.number)}>{o.number}</button><small>{when(o.createdAt)}</small></td>
                  <td className="o-items"><span className="thumbs-row" title={o.lines.map((l) => pick(l.name)).join(", ")}>{o.lines.slice(0, 3).map((l) => <LineArt key={l.variantId} line={l} />)}<span>{t(`${o.lines.reduce((a, l) => a + l.qty, 0)} barang`, `${o.lines.reduce((a, l) => a + l.qty, 0)} pcs`)}</span></span></td>
                  <td className="o-name">{masked ? mask(o.name) : o.name}</td>
                  <td className="o-status"><StatusBadge status={o.status} /></td>
                  <td className="o-total num"><strong>{money(o.total)}</strong><small>{o.method === "qris" ? "QRIS" : "Virtual account"}</small></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <Nothing>{needle ? t("Tidak ada pesanan yang cocok dengan pencarian ini.", "No order matches this search.") : t("Tidak ada pesanan di sini.", "No orders here.")}</Nothing>}
      {current && <OrderPanel order={current} masked={masked} onClose={() => setOpen(null)} />}
    </>
  );
}

const STEPS: OrderStatus[] = ["paid", "processing", "shipped", "delivered"];

function OrderPanel({ order, masked, onClose }: { order: Order; masked: boolean; onClose: () => void }) {
  const { role } = useStore();
  const { t, money, when, pick } = useI18n();
  const report = useAdminMessage();
  const [tracking, setTracking] = useState("");
  const [missing, setMissing] = useState(false);
  const [confirm, setConfirm] = useState<"cancelled" | "refunded" | null>(null);
  const run = (to: OrderStatus, done: string) => {
    const ok = report(changeOrder(order.number, to, tracking), done);
    setMissing(!ok && to === "shipped" && !tracking.trim());
    if (ok) setConfirm(null);
  };
  const may = (to: OrderStatus, permission: Permission) => canMove(order.status, to) && can(role, permission);
  const refundable = order.paidAt !== null && may("refunded", "orders:refund");
  const reached = order.status === "completed" ? STEPS.length - 1 : STEPS.indexOf(order.status);

  const next = may("processing", "orders:fulfil") ? <button type="button" className="button primary" onClick={() => run("processing", t("Pesanan masuk antrean kemas.", "Order moved to packing."))}>{t("Mulai kemas", "Start packing")}</button>
    : may("shipped", "orders:fulfil") ? <button type="button" className="button primary" onClick={() => run("shipped", t("Ditandai dikirim.", "Marked as shipped."))}>{t("Tandai dikirim", "Mark shipped")}</button>
    : may("delivered", "orders:fulfil") ? <button type="button" className="button primary" onClick={() => run("delivered", t("Ditandai diterima.", "Marked as delivered."))}>{t("Tandai diterima", "Mark delivered")}</button>
    : may("completed", "orders:fulfil") ? <button type="button" className="button primary" onClick={() => run("completed", t("Pesanan selesai.", "Order completed."))}>{t("Selesaikan", "Complete")}</button>
    : null;
  const cancel = may("cancelled", "orders:cancel");

  const footer = confirm ? (
    <div className="confirm" role="alertdialog" aria-label={t("Konfirmasi", "Confirm")}>
      <p>
        {confirm === "refunded"
          ? t(`Catat pengembalian penuh ${money(order.total)}. Stok tidak otomatis kembali. Di produksi, langkah ini meminta verifikasi ulang dan dikirim lewat penyedia pembayaran.`, `Record a full refund of ${money(order.total)}. Stock isn't returned automatically. In production this asks you to verify again and goes through the payment provider.`)
          : t("Batalkan pesanan dan kembalikan stoknya. Pembayaran yang sudah masuk harus dikembalikan terpisah.", "Cancel the order and return its stock. Any payment received must be refunded separately.")}
      </p>
      <div className="row">
        <button type="button" className="button danger" onClick={() => run(confirm, confirm === "refunded" ? t("Pengembalian dicatat.", "Refund recorded.") : t("Pesanan dibatalkan.", "Order cancelled."))}>
          {confirm === "refunded" ? t("Ya, kembalikan dana", "Yes, refund") : t("Ya, batalkan", "Yes, cancel it")}
        </button>
        <button type="button" className="button secondary" onClick={() => setConfirm(null)}>{t("Tidak", "No")}</button>
      </div>
    </div>
  ) : next || cancel || refundable ? (
    <>
      {may("shipped", "orders:fulfil") && (
        <Field id="tracking" label={t("Nomor resi", "Tracking number")} value={tracking} error={missing ? t("Isi nomor resi dulu.", "Enter a tracking number first.") : undefined} onChange={(e: any) => { setTracking(e.target.value); setMissing(false); }} />
      )}
      <div className="row wrap">
        {next}
        {cancel && <button type="button" className="button secondary" onClick={() => setConfirm("cancelled")}>{t("Batalkan pesanan", "Cancel order")}</button>}
        {refundable && <button type="button" className="button secondary" onClick={() => setConfirm("refunded")}>{t("Kembalikan dana", "Refund")}</button>}
      </div>
    </>
  ) : undefined;

  return (
    <Dialog title={order.number} side="right" onClose={onClose} footer={footer}>
      <p className="order-state"><StatusBadge status={order.status} /><span>{when(order.createdAt)}</span></p>
      {reached >= 0 && (
        <ol className="steps">
          {STEPS.map((s, i) => <li key={s} className={i <= reached ? "done" : undefined} aria-current={i === reached ? "step" : undefined}><i>{i <= reached && <Icon name="check" />}</i>{pick(STATUS_LABEL[s])}</li>)}
        </ol>
      )}

      <h3>{t("Barang", "Items")}</h3>
      <ul className="panel-lines">
        {order.lines.map((l) => <li key={l.variantId}><LineArt line={l} /><span>{pick(l.name)}<small>{l.option}, {l.qty}×</small></span><span className="tabular">{money(l.total)}</span></li>)}
      </ul>
      <dl className="totals">
        <div><dt>{t("Subtotal", "Subtotal")}</dt><dd>{money(order.subtotal)}</dd></div>
        {order.discount > 0 && <div><dt>{t("Diskon", "Discount")} {order.couponCode}</dt><dd>-{money(order.discount)}</dd></div>}
        <div><dt>{t("Ongkir", "Delivery")}</dt><dd>{money(order.shipping)}</dd></div>
        <div className="grand"><dt>{t("Total", "Total")}</dt><dd>{money(order.total)}</dd></div>
      </dl>

      <h3>{t("Kirim ke", "Deliver to")}</h3>
      <p>
        <strong>{masked ? mask(order.name) : order.name}</strong><br />
        {masked ? order.email.replace(/^(.).*(@.*)$/, "$1•••$2") : order.email}<br />
        {masked ? t("Alamat disembunyikan untuk peran ini", "Address hidden for this role") : `${order.address}, ${order.city} ${order.postal}`}
      </p>
      <dl className="facts">
        <div><dt>{t("Pembayaran", "Payment")}</dt><dd>{order.method === "qris" ? "QRIS" : "Virtual account"}</dd></div>
        {order.tracking && <div><dt>{t("Resi", "Tracking")}</dt><dd>{order.tracking}</dd></div>}
      </dl>

      <h3>{t("Riwayat", "History")}</h3>
      <ol className="timeline">
        {[...order.history].reverse().map((h, i) => <li key={i}><time>{when(h.at)}</time><span>{pick(STATUS_LABEL[h.to])} <small>{h.by}</small>{h.note && <small>{pick(h.note)}</small>}</span></li>)}
      </ol>
    </Dialog>
  );
}

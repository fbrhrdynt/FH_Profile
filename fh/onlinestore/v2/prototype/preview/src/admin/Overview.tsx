import { useState } from "react";
import { ProductArt } from "../art";
import { can, type OrderStatus } from "../domain";
import { available, optionLabel, useStore, type Order } from "../store";
import { Icon, StatusBadge, useI18n } from "../ui";
import { mask, PageHead } from "./shared";

const DAYS = 14;
const jakartaDay = (ms: number): string => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Jakarta" }).format(ms);

/** Round steps for the money axis: four at most, the top one at or above the highest bar. */
function axis(highest: number): number[] {
  const rough = Math.max(highest, 100_000) / 4;
  const size = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 2.5, 5, 10].map((n) => n * size).find((n) => n >= rough)!;
  return Array.from({ length: Math.ceil(Math.max(highest, 1) / step) + 1 }, (_, i) => i * step);
}

function Sales({ orders }: { orders: Order[] }) {
  const { t, money, locale } = useI18n();
  const now = Date.now();
  const tag = locale === "id" ? "id-ID" : "en-GB";
  const days = Array.from({ length: DAYS }, (_, i) => {
    const at = now - (DAYS - 1 - i) * 86_400_000;
    const paid = orders.filter((o) => o.paidAt && jakartaDay(o.paidAt) === jakartaDay(at) && o.status !== "refunded" && o.status !== "cancelled");
    return { at, count: paid.length, total: paid.reduce((a, o) => a + o.total, 0) };
  });
  const [chosen, setChosen] = useState(DAYS - 1);
  const day = days[chosen]!;
  const ticks = axis(Math.max(...days.map((d) => d.total)));
  const top = ticks[ticks.length - 1]!;
  const long = (ms: number) => new Intl.DateTimeFormat(tag, { weekday: "long", day: "numeric", month: "long", timeZone: "Asia/Jakarta" }).format(ms);
  const short = (ms: number) => new Intl.DateTimeFormat(tag, { day: "numeric", timeZone: "Asia/Jakarta" }).format(ms);
  const compact = (n: number) => (n === 0 ? "0" : new Intl.NumberFormat(tag, { notation: "compact", maximumFractionDigits: 1 }).format(n));
  const orderCount = (n: number) => t(`${n} pesanan`, n === 1 ? "1 order" : `${n} orders`);
  const sum = days.reduce((a, d) => a + d.total, 0);
  const point = (e: any) => {
    const box = e.currentTarget.getBoundingClientRect();
    setChosen(Math.max(0, Math.min(DAYS - 1, Math.floor(((e.clientX - box.left) / box.width) * DAYS))));
  };
  return (
    <section className="panel sales" aria-labelledby="sales-heading">
      <h2 id="sales-heading">{t("Penjualan", "Sales")}</h2>
      <div className="sales-read" aria-live="polite">
        <p className="figure">{money(day.total)}</p>
        <p>{chosen === DAYS - 1 ? t("Hari ini", "Today") : long(day.at)}, {orderCount(day.count)}</p>
      </div>
      <div className="chart" aria-hidden="true">
        {ticks.map((n) => <span className="tick" key={n} style={{ bottom: `${(n / top) * 100}%` }}>{compact(n)}</span>)}
      </div>
      <div
        className="bars" tabIndex={0} role="slider" aria-label={t("Pilih hari", "Choose a day")}
        aria-valuemin={1} aria-valuemax={DAYS} aria-valuenow={chosen + 1} aria-valuetext={`${long(day.at)}: ${money(day.total)}, ${orderCount(day.count)}`}
        onPointerMove={point} onPointerDown={point} onPointerLeave={(e: any) => { if (e.pointerType === "mouse") setChosen(DAYS - 1); }}
        onKeyDown={(e) => {
          const by = e.key === "ArrowLeft" ? -1 : e.key === "ArrowRight" ? 1 : 0;
          if (by) { e.preventDefault(); setChosen((c) => Math.max(0, Math.min(DAYS - 1, c + by))); }
        }}
      >
        {days.map((d, i) => (
          <span key={d.at} className={i === chosen ? "bar on" : "bar"}><i style={{ height: `${Math.round((d.total / top) * 170)}px`, animationDelay: `${i * 22}ms` }} /><small>{short(d.at)}</small></span>
        ))}
      </div>
      <p className="hint">{t(`14 hari terakhir: ${money(sum)}. Termasuk ongkir, tanpa pesanan yang dibatalkan atau dikembalikan.`, `Last 14 days: ${money(sum)}. Includes delivery, excludes cancelled and refunded orders.`)}</p>
      <details className="as-table">
        <summary>{t("Lihat sebagai tabel", "View as a table")}</summary>
        <table>
          <thead><tr><th>{t("Hari", "Day")}</th><th className="num">{t("Pesanan", "Orders")}</th><th className="num">{t("Penjualan", "Sales")}</th></tr></thead>
          <tbody>{days.map((d) => <tr key={d.at}><td>{long(d.at)}</td><td className="num">{d.count}</td><td className="num">{money(d.total)}</td></tr>)}</tbody>
        </table>
      </details>
    </section>
  );
}

export function Overview() {
  const state = useStore();
  const { t, money, when, day, pick, locale } = useI18n();
  const role = state.role;
  const orders = can(role, "orders:read");
  const stock = can(role, "inventory:read");
  const masked = !can(role, "customers:read_pii") && !can(role, "orders:fulfil");
  const count = (s: OrderStatus) => state.orders.filter((o) => o.status === s).length;
  const short = state.variants
    .flatMap((v) => { const p = state.products.find((x) => x.id === v.productId); return p?.status === "published" && available(v) <= 2 ? [{ v, p }] : []; })
    .sort((a, b) => available(b.v) - available(a.v));
  const low = short.filter(({ v }) => available(v) > 0).length;

  const tasks = [
    { n: count("needs_review"), title: t("Perlu ditinjau", "Needs review"), note: t("Pembayaran masuk terlambat", "Payment came in late"), href: "#admin-orders-review", icon: "alert", tone: "danger", show: orders },
    { n: count("paid"), title: t("Perlu dikemas", "To pack"), note: t("Sudah dibayar", "Already paid"), href: "#admin-orders-pack", icon: "box", tone: "main", show: orders },
    { n: count("processing"), title: t("Perlu dikirim", "To ship"), note: t("Tinggal isi nomor resi", "Only needs a tracking number"), href: "#admin-orders-ship", icon: "truck", tone: "main", show: orders },
    { n: low, title: t("Hampir habis", "Running low"), note: t("Ukuran dengan sisa 1–2", "Sizes with 1–2 left"), href: "#admin-inventory-low", icon: "shirt", tone: "warn", show: stock },
    { n: short.length - low, title: t("Habis", "Sold out"), note: t("Ukuran yang tidak bisa dibeli", "Sizes nobody can buy"), href: "#admin-inventory-out", icon: "shirt", tone: "warn", show: stock },
  ].filter((q) => q.show && q.n > 0);

  return (
    <>
      <PageHead title={t("Ringkasan", "Overview")} note={day(Date.now())} />
      <div className="overview">
        {can(role, "reports:read") && <Sales orders={state.orders} />}
        <section className="panel tasks">
          <h2>{t("Perlu dikerjakan", "Work waiting")}</h2>
          {tasks.length ? (
            <ul>
              {tasks.map((q) => (
                <li key={q.title}>
                  <a href={q.href}>
                    <span className={`task-icon ${q.tone}`}><Icon name={q.icon} /></span>
                    <span>{q.title}<small>{q.note}</small></span>
                    <strong>{q.n}</strong>
                    <Icon name="right" />
                  </a>
                </li>
              ))}
            </ul>
          ) : <p className="hint">{t("Tidak ada antrean untuk peran ini.", "No queues for this role.")}</p>}
        </section>
        {orders && (
          <section className="panel recent">
            <div className="panel-head"><h2>{t("Pesanan terbaru", "Latest orders")}</h2><a className="link" href="#admin-orders">{t("Semua pesanan", "All orders")}</a></div>
            <ul>
              {[...state.orders].sort((a, b) => b.createdAt - a.createdAt).slice(0, 5).map((o) => (
                <li key={o.number}>
                  <span><strong>{masked ? mask(o.name) : o.name}</strong><small>{o.number}, {when(o.createdAt)}</small></span>
                  <span><strong className="tabular">{money(o.total)}</strong><StatusBadge status={o.status} /></span>
                </li>
              ))}
            </ul>
          </section>
        )}
        {stock && (
          <section className="panel recent">
            <div className="panel-head"><h2>{t("Stok menipis", "Low stock")}</h2><a className="link" href="#admin-inventory-low">{t("Buka stok", "Open inventory")}</a></div>
            <ul>
              {short.slice(0, 5).map(({ v, p }) => (
                <li key={v.id}>
                  <span className="cell-product">
                    <span className="thumb"><ProductArt art={p.art} color={v.color} seed={p.id} label="" /></span>
                    <span><strong>{pick(p.name)}</strong><small>{optionLabel(v, locale)}</small></span>
                  </span>
                  <span className={available(v) ? "left low" : "left out"}>{available(v) ? t(`Sisa ${available(v)}`, `${available(v)} left`) : t("Habis", "Sold out")}</span>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </>
  );
}

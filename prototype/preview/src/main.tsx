import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { Admin } from "./admin/Admin";
import { ArtDefs } from "./art";
import { expireDue, getState, initStore, useStore } from "./store";
import { Checkout, InfoPage, OrderPage, Orders } from "./store/Checkout";
import { filtersForRoute, Home, Shop, type Filters } from "./store/Browse";
import { ProductPage } from "./store/Product";
import { CartDrawer, DemoBar, Footer, Header, SearchDialog } from "./store/Shell";
import { go, Toaster, useI18n, useRoute } from "./ui";

function App() {
  const route = useRoute();
  const { theme, locale } = useStore();
  const { t } = useI18n();
  const [shop, setShop] = useState<{ route: string; filters: Filters }>(() => ({ route: "shop", filters: filtersForRoute("shop") }));
  const [cartOpen, setCartOpen] = useState(false);
  const [searching, setSearching] = useState(false);
  const main = useRef<HTMLElement | null>(null);
  const first = useRef(true);
  const isShop = route === "shop" || route.startsWith("shop-");

  // A different listing starts with its own filters; coming back to one keeps them.
  if (isShop && shop.route !== route) setShop({ route, filters: filtersForRoute(route) });

  useEffect(() => {
    for (const [name, value] of Object.entries(theme.published)) document.documentElement.style.setProperty(`--${name}`, value);
  }, [theme.published]);

  useEffect(() => { document.documentElement.lang = locale; }, [locale]);

  useEffect(() => {
    expireDue();
    const id = setInterval(() => expireDue(), 1000);
    return () => clearInterval(id);
  }, []);

  useEffect(() => {
    setCartOpen(false);
    setSearching(false);
    if (first.current) { first.current = false; return; }
    // A closing dialog hands focus back to its button first, so wait one turn.
    const id = setTimeout(() => main.current?.focus({ preventScroll: true }), 0);
    return () => clearTimeout(id);
  }, [route]);

  if (route === "admin" || route.startsWith("admin-")) return <><Admin route={route} /><Toaster /></>;

  const search = (query: string) => {
    setShop({ route: "shop-hasil", filters: { ...filtersForRoute("shop"), query, sort: query ? "relevance" : "newest" } });
    go("shop-hasil");
  };

  let page;
  if (isShop) page = <Shop filters={shop.filters} setFilters={(filters) => setShop({ route, filters })} />;
  else if (route.startsWith("p-")) page = <ProductPage key={route} slug={route.slice(2)} onAdded={() => setCartOpen(true)} />;
  else if (route === "checkout") page = <Checkout />;
  else if (route.startsWith("order-")) page = <OrderPage key={route} number={route.slice(6)} />;
  else if (route === "orders") page = <Orders />;
  else if (route.startsWith("info-")) page = <InfoPage slug={route.slice(5)} />;
  else page = <Home />;

  const focused = route === "checkout";

  return (
    <>
      <button type="button" className="button primary skip" onClick={() => main.current?.focus()}>{t("Lewati ke isi halaman", "Skip to content")}</button>
      <DemoBar />
      {focused ? (
        <header className="site-header">
          <a className="wordmark" href="#home">LABEL 01</a>
          <a className="link" href="#shop">{t("Kembali belanja", "Back to shopping")}</a>
        </header>
      ) : (
        <Header route={route} onCart={() => setCartOpen(true)} onSearch={() => setSearching(true)} />
      )}
      <main ref={main} tabIndex={-1}>{page}</main>
      {!focused && <Footer />}
      {cartOpen && <CartDrawer onClose={() => setCartOpen(false)} />}
      {searching && <SearchDialog onClose={() => setSearching(false)} onSearch={search} />}
      <Toaster />
    </>
  );
}

// Keeps what a reviewer has done when a new version of this page is published.
const hot = (window as any).claude?.hot;
hot?.snapshot?.(() => ({ state: getState() }));

function start(data: any): void {
  initStore(data?.state);
  createRoot(document.getElementById("root")!).render(<><ArtDefs /><App /></>);
}

if (hot?.ready) hot.ready(start);
else start(hot?.data ?? {});

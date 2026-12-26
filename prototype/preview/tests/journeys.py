"""Browser journeys for the preview, following 09_QA_ACCEPTANCE.md.

    python3 -m http.server 8765 --directory preview/dist &
    python3 preview/tests/journeys.py [screenshot-directory]

Needs Playwright for Python and Google Chrome.
"""

from __future__ import annotations

import json
import re
import sys
import traceback
from pathlib import Path

from playwright.sync_api import Page, expect, sync_playwright

BASE = "http://127.0.0.1:8765/index.html"
SHOTS = Path(sys.argv[1]) if len(sys.argv) > 1 else None
results: list[tuple[str, bool, str]] = []
problems: list[str] = []


def journey(name: str):
    def wrap(fn):
        def run(page: Page):
            try:
                fn(page)
                results.append((name, True, ""))
            except Exception as error:  # noqa: BLE001 - report every journey
                line = [f.lineno for f in traceback.extract_tb(error.__traceback__) if f.filename == __file__][-1]
                results.append((name, False, f"line {line}: " + " / ".join(str(error).split("\n")[:4])))
        return run
    return wrap


def goto(page: Page, route: str = "home") -> None:
    page.evaluate("route => { location.hash = route }", route)
    page.wait_for_timeout(120)


def fresh(page: Page) -> None:
    page.goto(BASE + "#home", wait_until="domcontentloaded")
    page.evaluate("localStorage.clear()")
    page.reload(wait_until="domcontentloaded")
    expect(page.locator(".hero h1")).to_be_visible()


def state(page: Page) -> dict:
    return json.loads(page.evaluate("localStorage.getItem('label01-preview')"))


def variant(page: Page, slug: str, color: str, size: str) -> dict:
    s = state(page)
    product = next(p for p in s["products"] if p["slug"] == slug)
    return next(v for v in s["variants"] if v["productId"] == product["id"] and v["color"] == color and v["size"] == size)


def money(n: int) -> re.Pattern:
    text = f"{n:,}".replace(",", ".")
    return re.compile(r"Rp\s?" + re.escape(text) + r"(?!\d)")


def add(page: Page, slug: str, size: str | None = None) -> None:
    goto(page, f"p-{slug}")
    if size:
        page.locator(f"label.size:has(#size-{size})").click()
    page.locator(".buy-row .button").click()
    expect(page.locator("dialog[open]")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("dialog[open]")).to_have_count(0)


def fill_checkout(page: Page) -> None:
    goto(page, "checkout")
    page.get_by_role("button", name="Isi dengan data contoh").click()


def open_summary(page: Page) -> None:
    toggle = page.locator(".summary-toggle")
    if toggle.is_visible() and toggle.get_attribute("aria-expanded") == "false":
        toggle.click()


def apply_code(page: Page, code: str) -> None:
    open_summary(page)
    page.fill("#coupon-code", code)
    page.locator(".coupon button[type=submit]").click()


def no_overflow(page: Page, label: str) -> None:
    width, client = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
    assert width <= client, f"{label}: page scrolls sideways ({width} > {client})"


# ---- Shopper journeys -----------------------------------------------------------

@journey("filter, choose a size, add to cart")
def filter_to_cart(page: Page):
    fresh(page)
    goto(page, "shop")
    phone = page.viewport_size["width"] < 900
    if phone:
        page.get_by_role("button", name=re.compile("^Filter")).click()
    panel = page.locator("dialog[open]") if phone else page.locator(".shop-layout .filters")
    panel.get_by_label("Atasan").check()
    panel.get_by_role("button", name="XL", exact=True).click()
    if phone:
        show = panel.get_by_role("button", name=re.compile("^Tampilkan"))
        expect(show).to_have_text("Tampilkan 3")  # the tarum linen shirt has no XL left in either colour
        show.click()
    expect(page.locator(".chips")).to_contain_text("Atasan")
    expect(page.locator(".result-count")).to_have_text("3 produk")
    expect(page.locator(".grid")).not_to_contain_text("Kemeja Linen Tarum")
    page.locator(".card", has_text="Kaus Katun Combed 24s").click()
    page.locator("label.size:has(#size-L)").click()
    page.locator(".buy-row .button").click()
    expect(page.locator("dialog[open] .cart-lines li")).to_have_count(1)
    expect(page.locator("dialog[open]")).to_contain_text(money(149000))


@journey("guest checkout with voucher, QRIS pending, paid, confirmed")
def checkout_paid(page: Page):
    fresh(page)
    add(page, "kemeja-linen-tarum", "M")
    add(page, "tote-kanvas")
    before = variant(page, "kemeja-linen-tarum", "indigo", "M")
    fill_checkout(page)
    apply_code(page, "selamatdatang")
    expect(page.locator(".applied")).to_contain_text("SELAMATDATANG")
    # 429.000 + 179.000 = 608.000; 10% = 60.800 (below the 75.000 cap); delivery 20.000.
    expect(page.locator(".summary .discount")).to_contain_text(money(60800))
    expect(page.locator(".summary .grand")).to_contain_text(money(567200))
    page.locator("#checkout-form button[type=submit]").dblclick()
    expect(page.locator(".order-page h1")).to_have_text("Selesaikan pembayaran")
    expect(page.locator(".amount")).to_contain_text(money(567200))
    mine = [o for o in state(page)["orders"] if o["mine"]]
    assert len(mine) == 1, f"double click made {len(mine)} orders"
    held = variant(page, "kemeja-linen-tarum", "indigo", "M")
    assert (held["onHand"], held["reserved"]) == (before["onHand"], before["reserved"] + 1)
    page.get_by_role("button", name="Simulasikan pembayaran berhasil").click()
    expect(page.locator(".order-page h1")).to_have_text("Pesanan dikonfirmasi")
    expect(page.locator(".order-number")).to_contain_text("Dibayar")
    after = variant(page, "kemeja-linen-tarum", "indigo", "M")
    assert (after["onHand"], after["reserved"]) == (before["onHand"] - 1, before["reserved"])


@journey("expiry frees stock; a late payment is not lost")
def expiry(page: Page):
    fresh(page)
    before = variant(page, "jaket-kerja-kanvas", "khaki", "M")
    add(page, "jaket-kerja-kanvas", "M")
    fill_checkout(page)
    page.check("#pay-va")
    page.locator("#checkout-form button[type=submit]").click()
    expect(page.locator(".va")).to_be_visible()
    assert variant(page, "jaket-kerja-kanvas", "khaki", "M")["reserved"] == before["reserved"] + 1
    page.get_by_role("button", name="Simulasikan kedaluwarsa").click()
    expect(page.locator(".order-page h1")).to_have_text("Waktu pembayaran habis")
    assert variant(page, "jaket-kerja-kanvas", "khaki", "M") == before
    page.get_by_role("button", name="Simulasikan pembayaran terlambat").click()
    expect(page.locator(".order-number")).to_contain_text("Dibayar")


@journey("a payment window that runs out expires on its own")
def timed_expiry(page: Page):
    fresh(page)
    add(page, "topi-bucket")
    fill_checkout(page)
    page.locator("#checkout-form button[type=submit]").click()
    expect(page.locator(".order-page h1")).to_have_text("Selesaikan pembayaran")
    page.evaluate("""() => { const s = JSON.parse(localStorage.getItem('label01-preview'));
        s.orders.find(o => o.mine).deadline = Date.now() + 1500; localStorage.setItem('label01-preview', JSON.stringify(s)); }""")
    page.reload(wait_until="domcontentloaded")
    expect(page.locator(".order-page h1")).to_have_text("Waktu pembayaran habis", timeout=6000)


@journey("invalid vouchers explain themselves")
def bad_coupons(page: Page):
    fresh(page)
    add(page, "kaus-combed-24s", "M")
    fill_checkout(page)
    for code, message in [("NGAWUR", "tidak kami kenal"), ("LEBARAN26", "sudah berakhir"), ("HEMAT50", "Tambah belanja"), ("??", "3–32 huruf")]:
        apply_code(page, code)
        expect(page.locator("#coupon-error")).to_contain_text(message)


@journey("sold-out items cannot be bought")
def sold_out(page: Page):
    fresh(page)
    goto(page, "p-kardigan-rajut")
    button = page.locator(".buy-row .button")
    expect(button).to_be_disabled()
    expect(button).to_have_text("Stok habis")
    goto(page, "p-kemeja-linen-tarum")
    expect(page.locator("#size-XL")).to_be_disabled()
    page.locator(".buy-row .button").click()
    expect(page.locator("#buy-error")).to_have_text("Pilih ukuran dulu.")


@journey("cannot add more than the stock")
def stock_cap(page: Page):
    fresh(page)
    add(page, "jaket-kerja-kanvas", "S")  # one unit only
    goto(page, "p-jaket-kerja-kanvas")
    page.locator("label.size:has(#size-S)").click()
    expect(page.locator(".buy-row .button")).to_be_disabled()


@journey("checkout form reports what is wrong")
def validation(page: Page):
    fresh(page)
    add(page, "topi-bucket")
    goto(page, "checkout")
    page.locator("#checkout-form button[type=submit]").click()
    expect(page.locator("#email-error")).to_be_visible()
    expect(page.locator("#postal-error")).to_be_visible()
    assert page.evaluate("document.activeElement.id") == "email", "focus did not move to the first error"


@journey("language switch, remembered after reload")
def locale(page: Page):
    fresh(page)
    if page.locator(".site-header .lang").is_visible():
        page.locator(".site-header .lang button", has_text="EN").click()
    else:
        page.get_by_role("button", name="Buka menu").click()
        page.locator("dialog[open] .lang button", has_text="EN").click()
        page.keyboard.press("Escape")
    expect(page.locator(".hero h1")).to_have_text("Cool all day.")
    assert page.evaluate("document.documentElement.lang") == "en"
    page.reload(wait_until="domcontentloaded")
    expect(page.locator(".hero h1")).to_have_text("Cool all day.")


@journey("search finds by name and material")
def search(page: Page):
    fresh(page)
    page.get_by_role("button", name="Cari produk").click()
    page.fill("#search-input", "rayon")
    expect(page.locator(".suggestions li")).to_have_count(2)
    page.keyboard.press("Enter")
    expect(page.locator(".shop h1")).to_contain_text("rayon")
    expect(page.locator(".grid .card")).to_have_count(2)
    page.get_by_role("button", name="Hapus semua", exact=True).click()
    expect(page.locator(".grid .card")).to_have_count(12)


@journey("catalog loading, error and empty states")
def states(page: Page):
    fresh(page)
    page.get_by_role("button", name="Kontrol pratinjau").click()
    page.check("#sim-slow")
    page.check("#sim-error")
    page.keyboard.press("Escape")
    goto(page, "shop")
    expect(page.get_by_role("alert")).to_contain_text("Katalog gagal dimuat")
    page.get_by_role("button", name="Coba lagi").click()
    expect(page.locator(".grid[aria-busy=true]")).to_be_visible()
    expect(page.locator(".grid .card:not(.skeleton)")).to_have_count(12, timeout=5000)


@journey("another customer's order does not open")
def private_orders(page: Page):
    fresh(page)
    goto(page, "order-L01-DEMO4R")
    expect(page.locator("h1")).to_have_text("Pesanan tidak ditemukan")
    assert "example.com" not in page.locator("main").inner_text()


@journey("keyboard: skip link, dialog focus and Escape")
def keyboard(page: Page):
    fresh(page)
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.classList.contains('skip')"), "skip link is not first"
    page.keyboard.press("Enter")
    assert page.evaluate("document.activeElement.tagName") == "MAIN"
    opener = page.get_by_role("button", name="Cari produk")
    opener.focus()
    page.keyboard.press("Enter")
    expect(page.locator("dialog[open]")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("dialog[open]")).to_have_count(0)
    assert page.evaluate("document.activeElement.getAttribute('aria-label')") == "Cari produk", "focus was not returned"


# ---- Admin journeys ---------------------------------------------------------------

def admin(page: Page, section: str = "admin") -> None:
    goto(page, section)
    gate = page.get_by_role("button", name="Buka pratinjau admin")
    if gate.is_visible():
        gate.click()


@journey("admin: add a product and see it in the store")
def create_product(page: Page):
    fresh(page)
    admin(page, "admin-products")
    page.get_by_role("button", name="Tambah produk").click()
    page.fill("#np-name-id", "Kaus Uji Coba")
    page.fill("#np-price", "125000")
    page.locator("dialog[open] button[type=submit]").click()
    expect(page.locator("tbody")).to_contain_text("Kaus Uji Coba")
    goto(page, "shop-baru")
    expect(page.locator(".grid .card").first).to_contain_text("Kaus Uji Coba")


@journey("admin: adjust stock with a reason, written to the audit log")
def stock_adjust(page: Page):
    fresh(page)
    admin(page, "admin-inventory")
    page.fill("#stock-search", "L01-003-BLA-M")
    page.get_by_role("button", name="Sesuaikan stok L01-003-BLA-M").click()
    page.fill("#new-count", "1")  # two units are reserved by a waiting order
    page.locator("dialog[open] button[type=submit]").click()
    expect(page.locator(".toast")).to_contain_text("Stok tidak cukup")
    page.fill("#new-count", "25")
    page.fill("#note", "hitung ulang rak A")
    page.locator("dialog[open] button[type=submit]").click()
    expect(page.locator("dialog[open]")).to_have_count(0)
    assert variant(page, "kaus-combed-24s", "black", "M")["onHand"] == 25
    admin(page, "admin-audit")
    expect(page.locator("tbody tr").first).to_contain_text("inventory.adjust")
    expect(page.locator("tbody tr").first).to_contain_text("hitung ulang rak A")


@journey("admin: theme draft, preview, publish, roll back")
def theme(page: Page):
    fresh(page)
    primary = lambda: page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--primary').trim().toUpperCase()")
    admin(page, "admin-theme")
    page.fill("#hex-primary", "#7A1F3D")
    page.get_by_role("button", name="Simpan draf").click()
    assert primary() == "#2F2DAA", "a draft changed the live store"
    expect(page.locator(".theme-preview .button")).to_have_css("background-color", "rgb(122, 31, 61)")
    live = lambda value: page.wait_for_function(
        "v => getComputedStyle(document.documentElement).getPropertyValue('--primary').trim().toUpperCase() === v", arg=value)
    page.get_by_role("button", name="Terbitkan").click()
    live("#7A1F3D")
    page.get_by_role("button", name="Pulihkan versi sebelumnya").click()
    live("#2F2DAA")
    page.fill("#hex-foreground", "#CCCCCC")
    expect(page.locator(".contrast li.fail").first).to_be_visible()
    page.get_by_role("button", name="Terbitkan").click()
    expect(page.locator(".confirm")).to_contain_text("sulit dibaca")
    page.get_by_role("button", name="Perbaiki dulu").click()
    page.fill("#hex-foreground", "red; } body { display:none")
    expect(page.get_by_role("button", name="Terbitkan")).to_be_disabled()


@journey("admin: pack, ship with tracking, deliver")
def fulfil(page: Page):
    fresh(page)
    admin(page, "admin-orders")
    page.get_by_role("button", name="L01-DEMO4R").click()
    dialog = page.locator("dialog[open]")
    dialog.get_by_role("button", name="Mulai kemas").click()
    dialog.get_by_role("button", name="Tandai dikirim").click()
    expect(page.locator(".toast")).to_contain_text("nomor resi")
    page.fill("#tracking", "RESI-UJI-123")
    dialog.get_by_role("button", name="Tandai dikirim").click()
    dialog.get_by_role("button", name="Tandai diterima").click()
    expect(dialog.locator(".badge").first).to_have_text("Diterima")
    dialog.get_by_role("button", name="Kembalikan dana").click()
    dialog.get_by_role("button", name="Ya, kembalikan dana").click()
    expect(dialog.locator(".badge").first).to_have_text("Dana dikembalikan")


@journey("admin: a voucher limit is enforced")
def voucher_limit(page: Page):
    fresh(page)
    admin(page, "admin-vouchers")
    page.get_by_role("button", name="Buat voucher").click()
    page.fill("#v-code", "satu-saja")
    page.fill("#v-total", "1")
    page.locator("dialog[open] button[type=submit]").click()
    expect(page.locator(".tickets")).to_contain_text("SATU-SAJA")
    add(page, "topi-bucket")
    fill_checkout(page)
    apply_code(page, "SATU-SAJA")
    page.locator("#checkout-form button[type=submit]").click()
    expect(page.locator(".order-page h1")).to_have_text("Selesaikan pembayaran")
    add(page, "topi-bucket")
    goto(page, "checkout")
    page.fill("#email", "orang.lain@example.com")
    apply_code(page, "SATU-SAJA")
    expect(page.locator("#coupon-error")).to_contain_text("Kuota voucher ini sudah habis")


@journey("admin: limited roles see and do less")
def roles(page: Page):
    fresh(page)
    admin(page)
    page.select_option("#role", "analyst")
    expect(page.locator(".admin-nav a")).to_have_count(1)
    goto(page, "admin-orders")
    expect(page.locator(".admin-body")).to_contain_text("tidak punya akses")
    page.select_option("#role", "fulfillment")
    goto(page, "admin-inventory")
    expect(page.get_by_role("button", name=re.compile("^Sesuaikan"))).to_have_count(0)
    page.select_option("#role", "support")
    goto(page, "admin-orders")
    expect(page.locator("tbody")).to_contain_text("•")
    expect(page.locator("tbody")).not_to_contain_text("Pelanggan Contoh")
    page.get_by_role("button", name="L01-DEMO4R").click()
    expect(page.locator("dialog[open]")).to_contain_text("Alamat disembunyikan")
    expect(page.locator("dialog[open]").get_by_role("button", name="Kembalikan dana")).to_have_count(0)


@journey("menu navigation and product gallery")
def menu_and_gallery(page: Page):
    fresh(page)
    if page.viewport_size["width"] < 900:
        page.get_by_role("button", name="Buka menu").click()
        page.locator("dialog[open]").get_by_role("button", name="Aksesori").click()
        expect(page.locator("dialog[open]")).to_have_count(0)
    else:
        page.locator(".main-nav").get_by_role("link", name="Aksesori").click()
    expect(page.locator(".shop h1")).to_have_text("Aksesori")
    expect(page.locator(".grid .card")).to_have_count(2)
    page.locator(".grid .card").first.click()
    thumbs = page.locator(".thumbs button")
    expect(thumbs.nth(0)).to_have_attribute("aria-pressed", "true")
    page.get_by_role("button", name="Gambar berikutnya").click()
    expect(thumbs.nth(1)).to_have_attribute("aria-pressed", "true")
    thumbs.nth(2).click()
    expect(thumbs.nth(2)).to_have_attribute("aria-pressed", "true")


@journey("admin: order views, search, and a chart that answers the keyboard")
def admin_lists(page: Page):
    fresh(page)
    admin(page)
    chart = page.get_by_role("slider")
    today = chart.get_attribute("aria-valuetext")
    chart.focus()
    page.keyboard.press("ArrowLeft")
    assert chart.get_attribute("aria-valuetext") != today
    page.locator(".tasks a", has_text="Perlu dikemas").click()
    expect(page.locator(".tabs a[aria-current]")).to_contain_text("Perlu dikemas")
    expect(page.locator("tbody tr")).to_have_count(int(page.locator(".tabs a[aria-current] span").inner_text()))
    page.locator(".tabs a", has_text="Semua").click()
    page.fill("#order-search", "demo9m")
    expect(page.locator("tbody tr")).to_have_count(1)
    page.fill("#order-search", "tidak ada")
    expect(page.locator(".nothing")).to_be_visible()


@journey("admin: hide a product, and reach every section")
def admin_switch_and_menu(page: Page):
    fresh(page)
    admin(page, "admin-products")
    page.get_by_role("switch", name="Tampilkan Topi Bucket Twill di toko").click()
    if page.viewport_size["width"] < 900:
        page.get_by_role("button", name="Lainnya").click()
        page.locator("dialog[open]").get_by_role("link", name="Log audit").click()
        expect(page.locator("dialog[open]")).to_have_count(0)
    else:
        page.locator(".admin-nav").get_by_role("link", name="Log audit").click()
    expect(page.locator("tbody tr").first).to_contain_text("product.status")
    goto(page, "shop")
    expect(page.locator(".grid .card")).to_have_count(11)


@journey("admin: a store setting reaches the store and the audit log")
def settings_change(page: Page):
    fresh(page)
    admin(page, "admin-store")
    page.fill("#s-free", "100000")
    page.locator(".settings-form button[type=submit]").click()
    expect(page.locator(".toast")).to_contain_text("Pengaturan disimpan")
    admin(page, "admin-audit")
    expect(page.locator("tbody tr").first).to_contain_text("settings.update")
    add(page, "topi-bucket")
    goto(page, "checkout")
    open_summary(page)
    expect(page.locator(".summary .grand")).to_contain_text(money(159000))


# ---- Motion and the new pieces of the home and product pages --------------------

def line_pose(page: Page) -> list[str]:
    return page.locator(".line .swing").evaluate_all("els => els.map(e => e.style.transform)")


@journey("washing line: a garment opens its product in that colour")
def clothesline(page: Page):
    fresh(page)
    phone = page.viewport_size["width"] < 900
    expect(page.locator(".line a.hung:visible")).to_have_count(3 if phone else 5)
    dress = page.locator('.line a.hung[href="#p-gaun-lilit-rayon"]')
    dress.focus()  # it never holds still long enough for a plain click, so this also checks the keyboard
    page.keyboard.press("Enter")
    expect(page.locator(".buy h1")).to_have_text("Gaun Lilit Rayon")
    expect(page.locator("#color-rust")).to_be_checked()


@journey("motion runs, can be stopped, and stays stopped")
def motion_switch(page: Page):
    fresh(page)
    if page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches"):
        expect(page.locator(".motion-toggle")).to_have_count(0)
        assert page.evaluate("document.documentElement.dataset.motion") == "off"
        before = line_pose(page)
        page.wait_for_timeout(400)
        assert line_pose(page) == before and set(before) == {"rotate(0rad)"}, f"the line moves: {before}"
        return
    before = line_pose(page)
    page.wait_for_timeout(400)
    assert line_pose(page) != before, "the line does not swing"
    page.get_by_role("button", name="Hentikan gerakan").click()
    assert page.evaluate("document.documentElement.dataset.motion") == "off"
    page.reload(wait_until="domcontentloaded")
    expect(page.get_by_role("button", name="Jalankan gerakan")).to_be_visible()
    before = line_pose(page)
    page.wait_for_timeout(400)
    assert line_pose(page) == before, "the line still moves after stopping"
    assert page.locator(".ribbon-track").evaluate("e => getComputedStyle(e).animationName") == "none"
    page.get_by_role("button", name="Jalankan gerakan").click()
    page.wait_for_timeout(400)
    assert line_pose(page) != before, "the line did not start again"


@journey("colour pots change the tee and carry the colour to its page")
def dye_lab(page: Page):
    fresh(page)
    pots = page.locator(".lab .pots button")
    black = pots.filter(has_text="Hitam")
    black.click()
    expect(black).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".lab .dyed > svg")).to_have_attribute("aria-label", "Kaus Katun Combed 24s, Hitam")
    expect(page.locator(".lab .dyed-over")).to_have_count(0, timeout=3000)
    page.get_by_role("link", name=re.compile("^Lihat kausnya")).click()
    expect(page.locator("#color-black")).to_be_checked()


@journey("3D view opens, turns with the keyboard and closes")
def turnable(page: Page):
    fresh(page)
    goto(page, "p-kemeja-linen-tarum")
    page.get_by_role("button", name="Putar 3D").click()
    canvas = page.locator(".spin canvas")
    expect(canvas).to_be_visible()
    page.wait_for_function("() => { const c = document.querySelector('.spin canvas'); return c && c.width !== 300; }")
    expect(page.locator(".spin-note")).to_have_count(0)
    canvas.focus()
    before = canvas.screenshot()
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(250)
    assert canvas.screenshot() != before, "the garment did not turn"
    no_overflow(page, "3D view")
    page.get_by_role("button", name="Tutup 3D").click()
    expect(page.locator(".spin")).to_have_count(0)


# ---- Layout ----------------------------------------------------------------------

ROUTES = ["home", "shop", "p-kemeja-linen-tarum", "p-kardigan-rajut", "checkout", "orders", "info-retur",
          "order-L01-NONE", "admin", "admin-orders", "admin-products", "admin-inventory", "admin-vouchers",
          "admin-theme", "admin-store", "admin-audit"]


@journey("no sideways scrolling on any page, with dialogs open too")
def overflow(page: Page):
    fresh(page)
    width = page.viewport_size["width"]
    add(page, "kemeja-linen-tarum", "M")
    for route in ROUTES:
        if route.startswith("admin"):
            admin(page, route)
        else:
            goto(page, route)
        no_overflow(page, f"{route} @{width}")
    goto(page, "checkout")
    fill_checkout(page)
    page.locator("#checkout-form button[type=submit]").click()
    no_overflow(page, f"order page @{width}")
    admin(page, "admin-products")
    page.get_by_role("button", name="Tambah produk").click()
    box = page.locator("dialog[open] .dialog-body").evaluate("e => [e.scrollWidth, e.clientWidth]")
    assert box[0] <= box[1], f"product dialog scrolls sideways {box} @{width}"


JOURNEYS = [filter_to_cart, checkout_paid, expiry, timed_expiry, bad_coupons, sold_out, stock_cap, validation,
            locale, search, states, private_orders, keyboard, create_product, stock_adjust, theme, fulfil,
            voucher_limit, roles, menu_and_gallery, settings_change, admin_lists, admin_switch_and_menu, clothesline, motion_switch, dye_lab,
            turnable, overflow]


def screenshots(page: Page, width: int) -> None:
    assert SHOTS is not None
    fresh(page)

    def shot(name: str, full: bool = False):
        page.wait_for_timeout(350)
        page.screenshot(path=str(SHOTS / f"{name}-{width}.png"), full_page=full)

    shot("01-home", True)
    goto(page, "shop")
    shot("02-shop", width != 360)
    goto(page, "p-kemeja-linen-tarum")
    shot("03-product", True)
    page.locator("label.size:has(#size-M)").click()
    page.locator(".buy-row .button").click()
    expect(page.locator("dialog[open]")).to_be_visible()  # it opens after the garment lands in the bag
    shot("04-cart")
    page.keyboard.press("Escape")
    fill_checkout(page)
    apply_code(page, "SELAMATDATANG")
    page.wait_for_timeout(3600)  # let the toast leave
    shot("05-checkout", True)
    page.locator("#checkout-form button[type=submit]").click()
    shot("06-payment", True)
    page.get_by_role("button", name="Simulasikan pembayaran berhasil").click()
    shot("07-confirmed", True)
    page.wait_for_timeout(3600)
    admin(page)
    shot("08-admin-overview")
    goto(page, "admin-orders")
    shot("09-admin-orders")
    goto(page, "admin-theme")
    shot("10-admin-theme", True)


def main() -> int:
    with sync_playwright() as p:
        # Software WebGL, so the 3D view can be tested on a machine without a graphics card.
        browser = p.chromium.launch(channel="chrome", args=["--disable-background-networking", "--disable-component-update",
                                                            "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        for width, height in [(360, 780), (1280, 860)]:
            context = browser.new_context(viewport={"width": width, "height": height}, has_touch=width < 500, reduced_motion="reduce" if width < 500 else "no-preference")
            context.route(re.compile(r"https?://(?!127\.0\.0\.1).*"), lambda route: route.abort())
            page = context.new_page()
            page.set_default_timeout(5000)
            page.on("pageerror", lambda error: problems.append(f"page error: {error}"))
            page.on("console", lambda m: m.type == "error" and "Failed to load resource" not in m.text and problems.append(f"console: {m.text}"))
            start = len(results)
            for run in JOURNEYS:
                run(page)
            results[start:] = [(f"[{width}px] {n}", ok, why) for n, ok, why in results[start:]]
            context.close()
        if SHOTS:
            SHOTS.mkdir(parents=True, exist_ok=True)
            for width, height in [(360, 780), (768, 1024), (1280, 860)]:
                context = browser.new_context(viewport={"width": width, "height": height})
                context.route(re.compile(r"https?://(?!127\.0\.0\.1).*"), lambda route: route.abort())
                page = context.new_page()
                page.on("pageerror", lambda error: problems.append(f"page error: {error}"))
                screenshots(page, width)
                context.close()
        browser.close()
    failed = [r for r in results if not r[1]]
    for name, ok, why in results:
        print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"\n     {why}"))
    print(f"\n{len(results) - len(failed)} of {len(results)} journeys passed; {len(problems)} browser errors")
    for line in dict.fromkeys(problems):
        print("  " + line[:300])
    return 1 if failed or problems else 0


if __name__ == "__main__":
    raise SystemExit(main())

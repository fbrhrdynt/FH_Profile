import asyncio
import io
import re
from datetime import timedelta

import httpx
import pyotp
import pytest
from PIL import Image
from sqlalchemy import func, select

from app.core.errors import ShopError
from app.core.i18n import catalog
from app.core.security import decrypt, new_token
from app.db import SessionLocal, now
from app.models import Product, Variant
from app.modules.auth import service as auth
from app.modules.auth.models import AdminUser
from app.modules.cart import service as cart
from app.modules.checkout import service as checkout
from app.modules.media import service as media
from app.modules.orders import service as orders
from app.modules.orders.models import Order
from app.modules.payments import service as payments
from app.modules.settings.schemas import Shipping, Theme
from app.modules.settings.service import save
from app.modules.vouchers.models import Voucher
from tests.messages import shop_messages

ADDRESS = {
    "name": "Sari Contoh", "email": "sari@example.com", "phone": "0812 3456 7890", "street": "Jl. Contoh No. 12",
    "district": "Coblong", "city": "Bandung", "province": "Jawa Barat", "postal_code": "40132",
}  # fmt: skip


async def buy(v: Variant, qty: int = 1, codes: list[str] | None = None, email: str = "sari@example.com") -> Order:
    form, errors = checkout.parse({**ADDRESS, "email": email})
    assert form, errors
    async with SessionLocal() as db:
        token = await cart.add(db, None, v.id, qty)
        c = await cart.get(db, token)
        assert c
        order, _ = await checkout.place(db, c, form, 0, "", codes or [], new_token(), "id", {})
        return order


async def stock(v: Variant) -> tuple[int, int]:
    async with SessionLocal() as db:
        fresh = await db.get_one(Variant, v.id)
        return fresh.stock_on_hand, fresh.stock_reserved


async def make_admin(role: str = "owner") -> AdminUser:
    async with SessionLocal() as db:
        await auth.invite(db, f"{role}@example.com", role)
        return (await db.scalars(select(AdminUser).where(AdminUser.email == f"{role}@example.com"))).one()


async def add_voucher(**k: object) -> None:
    async with SessionLocal() as db:
        db.add(Voucher(**{"code": "HEMAT", "kind": "percent", "value": 10, **k}))
        await db.commit()


# Totals


async def test_totals_are_computed_on_the_server(variant: Variant) -> None:
    await add_voucher(max_discount=15_000)
    order = await buy(variant, 2, ["hemat"])
    assert (order.subtotal, order.product_discount) == (200_000, 15_000)
    assert order.shipping_cost == 45_000  # 2.4 kg rounds up to 3 kg
    assert 1 <= order.fee_total <= 999
    assert order.grand_total == 200_000 - 15_000 + 45_000 + order.fee_total
    assert await stock(variant) == (5, 2)


async def test_free_shipping_is_capped(variant: Variant) -> None:
    async with SessionLocal() as db:
        await save(db, Shipping(free_min_spend=100_000, free_max_subsidy=20_000))
        await db.commit()
    order = await buy(variant)
    assert (order.shipping_cost, order.shipping_discount) == (30_000, 20_000)


# Races


async def test_only_one_buyer_gets_the_last_item(variant: Variant) -> None:
    async with SessionLocal() as db:
        (await db.get_one(Variant, variant.id)).stock_on_hand = 1
        await db.commit()
    results = await asyncio.gather(*(buy(variant, email=f"a{i}@example.com") for i in range(4)), return_exceptions=True)
    assert sum(isinstance(r, Order) for r in results) == 1
    assert all(isinstance(r, Order | ShopError) for r in results), results
    assert await stock(variant) == (1, 1)


async def test_voucher_quota_holds_under_concurrency(variant: Variant) -> None:
    await add_voucher(quota_total=1)
    jobs = (buy(variant, codes=["HEMAT"], email=f"a{i}@example.com") for i in range(4))
    results = await asyncio.gather(*jobs, return_exceptions=True)
    assert sum(isinstance(r, Order) for r in results) == 1
    assert all(isinstance(r, Order | ShopError) for r in results), results


async def test_same_form_twice_makes_one_order(variant: Variant) -> None:
    form, _ = checkout.parse(ADDRESS)
    assert form
    async with SessionLocal() as db:
        token = await cart.add(db, None, variant.id, 1)
    key = new_token()

    async def send() -> object:
        async with SessionLocal() as db:
            c = await cart.get(db, token)
            assert c
            return await checkout.place(db, c, form, 0, "", [], key, "id", {})

    results = await asyncio.gather(send(), send(), return_exceptions=True)
    assert sum(isinstance(r, tuple) for r in results) == 1
    assert any(isinstance(r, checkout.DuplicateOrder | ShopError) for r in results)
    async with SessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(Order)) == 1
    assert await stock(variant) == (5, 1)


# Vouchers


@pytest.mark.parametrize(
    "rule",
    [
        {"min_spend": 500_000},
        {"is_active": False},
        {"ends_at": now() - timedelta(days=1)},
        {"starts_at": now() + timedelta(days=1)},
        {"quota_total": 1, "used_count": 1},
    ],
)
async def test_voucher_rules(variant: Variant, rule: dict[str, object]) -> None:
    await add_voucher(**rule)
    with pytest.raises(ShopError):
        await buy(variant, codes=["HEMAT"])
    assert await stock(variant) == (5, 0)


async def test_voucher_once_per_customer(variant: Variant) -> None:
    await add_voucher(quota_per_customer=1)
    await buy(variant, codes=["HEMAT"])
    with pytest.raises(ShopError):
        await buy(variant, codes=["HEMAT"], email="SARI@example.com")


# Payment states


async def test_expiry_returns_stock_and_voucher(variant: Variant) -> None:
    await add_voucher(quota_total=1)
    order = await buy(variant, 2, ["HEMAT"])
    async with SessionLocal() as db:
        (await db.get_one(Order, order.id)).expires_at = now() - timedelta(minutes=1)
        await db.commit()
        assert await orders.expire_due(db) == 1
        assert await orders.expire_due(db) == 0
    assert await stock(variant) == (5, 0)
    await buy(variant, codes=["HEMAT"])


async def test_order_under_review_does_not_expire(variant: Variant) -> None:
    order = await buy(variant)
    async with SessionLocal() as db:
        await payments.attach_proof(db, order.id, "x.jpg")
        (await db.get_one(Order, order.id)).expires_at = now() - timedelta(minutes=1)
        await db.commit()
        assert await orders.expire_due(db) == 0


async def test_approval_sells_the_stock_once(variant: Variant) -> None:
    order, admin = await buy(variant, 2), await make_admin()
    async with SessionLocal() as db:
        await payments.approve(db, order.id, admin)
        await db.commit()
    assert await stock(variant) == (3, 0)
    async with SessionLocal() as db:
        with pytest.raises(ShopError):
            await payments.approve(db, order.id, admin)
        await db.rollback()
        with pytest.raises(ShopError):
            await orders.release(db, await orders.locked(db, order.id), "cancelled")
    assert await stock(variant) == (3, 0)


@pytest.mark.parametrize(("left", "revived"), [(5, True), (1, False)])
async def test_late_payment(variant: Variant, left: int, revived: bool) -> None:
    order, admin = await buy(variant, 2), await make_admin()
    async with SessionLocal() as db:
        await orders.release(db, await orders.locked(db, order.id), "expired")
        (await db.get_one(Variant, variant.id)).stock_on_hand = left
        await db.commit()
    async with SessionLocal() as db:
        if revived:
            assert (await payments.approve(db, order.id, admin)).status == "paid"
            await db.commit()
        else:
            with pytest.raises(ShopError):
                await payments.approve(db, order.id, admin)
    assert await stock(variant) == ((3, 0) if revived else (1, 0))


async def test_rejected_proof_opens_a_new_attempt(variant: Variant) -> None:
    order, admin = await buy(variant), await make_admin()
    async with SessionLocal() as db:
        await payments.attach_proof(db, order.id, "x.jpg")
        await payments.reject(db, order.id, admin, "Nominal kurang")
        await db.commit()
    async with SessionLocal() as db:
        fresh = await db.get_one(Order, order.id)
        assert [p.status for p in fresh.payments] == ["failed", "pending"]
        await payments.attach_proof(db, order.id, "y.jpg")


# Uploads and settings


def test_only_real_images_are_accepted() -> None:
    for bad in (b"<svg xmlns='http://www.w3.org/2000/svg'/>", b"\xff\xd8\xff not a jpeg", b""):
        with pytest.raises(ShopError):
            media.save_proof(bad)
    with pytest.raises(ShopError):
        media.save_model(b"glTF" + b"\0" * 40)


def test_theme_refuses_unreadable_colours() -> None:
    with pytest.raises(ValueError, match="Kontras"):
        Theme(primary="#FFE680")
    with pytest.raises(ValueError):
        Theme(primary="red;}")


def test_every_shop_text_is_translated() -> None:
    en = catalog("en")
    missing = {m for m in shop_messages() if m not in en}
    assert not missing
    broken = {m for m in shop_messages() if set(re.findall(r"%\(\w+\)s", m)) != set(re.findall(r"%\(\w+\)s", en[m]))}
    assert not broken


# HTTP


def token_in(html: str) -> str:
    found = re.search(r'name="_csrf" value="(\w+)"', html) or re.search(r'"X-CSRF-Token":"(\w+)"', html)
    assert found
    return found.group(1)


async def test_whole_purchase_over_http(client: httpx.AsyncClient, variant: Variant) -> None:
    page = await client.get("/id/p/kemeja")
    csrf = token_in(page.text)
    r = await client.post("/id/cart/add", data={"_csrf": csrf, "variant": str(variant.id), "price": "1"})
    assert r.status_code == 303
    page = await client.get("/id/checkout")
    key = re.search(r'name="idempotency_key" value="([^"]+)"', page.text)
    assert key
    data = {"_csrf": csrf, "idempotency_key": key.group(1), **ADDRESS, "grand_total": "1"}
    bad = await client.post("/id/checkout", data={**data, "postal_code": "12"})
    assert bad.status_code == 422 and "Kode pos terdiri dari 5 angka." in bad.text and "Sari Contoh" in bad.text
    first = await client.post("/id/checkout", data=data)
    again = await client.post("/id/checkout", data=data)
    assert first.status_code == again.status_code == 303
    assert first.headers["location"] == again.headers["location"]
    pay = first.headers["location"]
    buf = io.BytesIO()
    Image.new("RGB", (40, 40)).save(buf, "PNG")
    r = await client.post(f"{pay}/proof", data={"_csrf": csrf}, files={"file": ("a.png", buf.getvalue())})
    assert r.status_code == 303
    assert "Bukti sudah diterima" in (await client.get(pay)).text
    assert (await client.get("/id/pay/not-a-real-token")).status_code == 404


async def test_product_without_photo_still_renders(client: httpx.AsyncClient, variant: Variant) -> None:
    for path in ("/id/", "/en/", "/id/p/kemeja", "/id/search", "/id/c/atasan"):
        assert (await client.get(path)).status_code == 200, path


async def test_post_without_csrf_is_refused(client: httpx.AsyncClient, variant: Variant) -> None:
    await client.get("/id/")
    for path in ("/id/cart/add", "/id/checkout", "/id/track", "/admin/login", "/admin/vouchers"):
        assert (await client.post(path, data={"variant": str(variant.id)})).status_code == 403


ADMIN_PAGES = (
    "/",
    "/orders",
    "/products",
    "/vouchers",
    "/payments",
    "/shipping",
    "/appearance",
    "/pages",
    "/store",
    "/audit",
)


async def sign_in(client: httpx.AsyncClient, role: str) -> None:
    async with SessionLocal() as db:
        setup = await auth.invite(db, f"{role}@example.com", role)
    page = await client.get(f"/admin/setup/{setup}")
    csrf = token_in(page.text)
    secret = re.search(r"<code>([A-Z2-7]+)</code>", page.text)
    assert secret
    totp = pyotp.TOTP(secret.group(1))
    password = "kata sandi panjang"
    code = totp.now()
    r = await client.post(f"/admin/setup/{setup}", data={"_csrf": csrf, "password": password, "code": code})
    assert r.status_code == 200
    assert (await client.get(f"/admin/setup/{setup}")).status_code == 404
    login = {"_csrf": csrf, "email": f"{role}@example.com", "password": password}
    replay = await client.post("/admin/login", data={**login, "code": code})
    assert replay.status_code == 401, "a code already used once must not work again"
    recovery = re.search(r"<code>([0-9a-f-]+)</code>", r.text)
    assert recovery
    assert (await client.post("/admin/login", data={**login, "code": recovery.group(1)})).status_code == 303


async def test_admin_needs_login(client: httpx.AsyncClient) -> None:
    for page in ADMIN_PAGES:
        r = await client.get(f"/admin{page}")
        assert r.status_code == 303 and r.headers["location"] == "/admin/login"


async def test_owner_sees_everything_and_handles_an_order(client: httpx.AsyncClient, variant: Variant) -> None:
    await sign_in(client, "owner")
    order = await buy(variant)
    for page in (*ADMIN_PAGES, f"/orders/{order.id}", f"/products/{variant.product_id}"):
        assert (await client.get(f"/admin{page}")).status_code == 200, page
    csrf = token_in((await client.get(f"/admin/orders/{order.id}")).text)
    for action, extra in (
        ("approve", {}),
        ("process", {}),
        ("ship", {"courier": "JNE", "tracking": "JX1"}),
        ("complete", {}),
    ):
        r = await client.post(f"/admin/orders/{order.id}/{action}", data={"_csrf": csrf, **extra})
        assert r.status_code == 303, action
    assert (await client.post(f"/admin/orders/{order.id}/cancel", data={"_csrf": csrf})).status_code == 422
    public = await client.get(f"/en/order/{decrypt(order.public_token_enc)}")
    assert "JX1" in public.text and "Completed" in public.text
    label = await client.get(f"/admin/orders/{order.id}/label")
    assert label.status_code == 200 and 'class="logo"' in label.text
    audit = (await client.get("/admin/audit")).text
    assert "menandai lunas" in audit and order.number in audit


async def test_staff_cannot_touch_money_or_settings(client: httpx.AsyncClient, variant: Variant) -> None:
    await sign_in(client, "staff")
    order = await buy(variant)
    csrf = token_in((await client.get("/admin/orders")).text)
    for page in ("/payments", "/shipping", "/appearance", "/pages", "/store", "/categories"):
        assert (await client.get(f"/admin{page}")).status_code == 403, page
    for path in (
        f"/orders/{order.id}/approve",
        "/vouchers",
        "/payments/banks",
        "/store",
        f"/products/{variant.product_id}",
    ):
        assert (await client.post(f"/admin{path}", data={"_csrf": csrf})).status_code == 403, path


async def test_bank_account_needs_fresh_identity(client: httpx.AsyncClient) -> None:
    await sign_in(client, "owner")
    csrf = token_in((await client.get("/admin/payments")).text)
    data = {"_csrf": csrf, "bank_name": "BCA", "account_number": "99887766", "holder_name": "Penyusup"}
    r = await client.post("/admin/payments/banks", data=data)
    assert r.status_code == 403 and r.headers["x-confirm"] == "1"
    wrong = await client.post("/admin/confirm/password", data={"_csrf": csrf, "password": "salah", "code": "000000"})
    assert wrong.status_code == 422
    assert (await client.post("/admin/payments/banks", data=data)).status_code == 403
    assert "99887766" not in (await client.get("/admin/payments")).text


async def test_stock_form_applies_only_the_difference(client: httpx.AsyncClient, variant: Variant) -> None:
    await sign_in(client, "staff")
    csrf = token_in((await client.get("/admin/orders")).text)
    await buy(variant, 2)
    path = f"/admin/products/{variant.product_id}/stock"
    data = {"_csrf": csrf, "reason": "Barang masuk", f"was_{variant.id}": "5", f"stock_{variant.id}": "9"}
    assert (await client.post(path, data=data)).status_code == 303
    assert await stock(variant) == (9, 2)
    low = {**data, f"was_{variant.id}": "9", f"stock_{variant.id}": "1"}
    r = await client.post(path, data=low)
    assert r.status_code == 422 and "sudah dipesan pembeli" in r.text
    assert await stock(variant) == (9, 2)


async def test_new_product_opens_and_goes_live_only_with_a_variant(client: httpx.AsyncClient, variant: Variant) -> None:
    await sign_in(client, "manager")
    csrf = token_in((await client.get("/admin/products")).text)
    async with SessionLocal() as db:
        cat = (await db.get_one(Product, variant.product_id)).category_id
    r = await client.post("/admin/products", data={"_csrf": csrf, "name": "Rok Baru", "category": str(cat)})
    page = r.headers["location"]
    assert (await client.get(page)).status_code == 200
    await client.post(f"{page}/status", data={"_csrf": csrf, "live": "true"})
    assert (await client.get("/id/p/rok-baru")).status_code == 404


async def test_order_panel_and_sales(client: httpx.AsyncClient, variant: Variant) -> None:
    await sign_in(client, "owner")
    order = await buy(variant)
    hx = {"hx-request": "true", "x-csrf-token": token_in((await client.get("/admin/orders")).text)}
    panel = await client.get(f"/admin/orders/{order.id}", headers=hx)
    assert "<html" not in panel.text and "Sari Contoh" in panel.text
    done = await client.post(f"/admin/orders/{order.id}/approve", headers=hx)
    assert done.status_code == 200 and "orders-changed" in done.headers["hx-trigger"]
    for days in (7, 30, 90):
        sales = await client.get(f"/admin/sales?days={days}", headers=hx)
        assert "data-chart" in sales.text and f"{order.grand_total:,}".replace(",", ".") in sales.text
    assert order.number in (await client.get("/admin/find?q=sari", headers=hx)).text

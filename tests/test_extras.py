"""What v2 adds to the engine: promos, refunds, scoped vouchers, staff, categories, reordering."""

from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select, update

from app.core.errors import ShopError
from app.core.security import decrypt
from app.db import SessionLocal, now
from app.models import Category, CategoryTranslation, Product, Variant
from app.modules.auth.models import AdminSession, AdminUser
from app.modules.cart import service as cart
from app.modules.catalog import service as catalog
from app.modules.orders.models import Order
from app.modules.payments import service as payments
from app.modules.settings.schemas import Payments
from app.modules.settings.service import save
from tests.test_shop import add_voucher, buy, make_admin, sign_in, stock, token_in


async def put_on_sale(v: Variant, **times: object) -> None:
    async with SessionLocal() as db:
        await db.execute(update(Variant).where(Variant.id == v.id).values(sale_price=80_000, **times))
        await db.commit()


async def test_promo_price_only_while_it_runs(variant: Variant) -> None:
    await put_on_sale(variant, sale_starts_at=now() + timedelta(hours=1))
    assert (await buy(variant)).subtotal == 100_000
    await put_on_sale(variant, sale_starts_at=None, sale_ends_at=now() + timedelta(hours=1))
    assert (await buy(variant)).subtotal == 80_000
    async with SessionLocal() as db:
        assert len(await catalog.search(db, max_price=90_000)) == 1, "filters use the price a buyer pays"
    await put_on_sale(variant, sale_ends_at=now() - timedelta(minutes=1))
    assert (await buy(variant)).subtotal == 100_000
    async with SessionLocal() as db:
        assert not await catalog.search(db, max_price=90_000)


async def test_tax_is_shown_not_added(variant: Variant) -> None:
    async with SessionLocal() as db:
        await save(db, Payments(tax_percent=11, unique_code=False))
        await db.commit()
    order = await buy(variant)
    assert order.tax_included == 100_000 * 11 // 111
    assert order.grand_total == order.subtotal + order.shipping_cost


async def test_voucher_for_one_category(variant: Variant) -> None:
    async with SessionLocal() as db:
        other = Category(slug="tas", names=[CategoryTranslation(locale="id", name="Tas")])
        db.add(other)
        await db.commit()
        mine = (await db.get_one(Product, variant.product_id)).category_id
    await add_voucher(code="TAS", category_id=other.id)
    await add_voucher(code="ATASAN", category_id=mine)
    with pytest.raises(ShopError):
        await buy(variant, codes=["TAS"])
    assert (await buy(variant, codes=["ATASAN"])).product_discount == 10_000


async def test_first_order_voucher(variant: Variant) -> None:
    await add_voucher(first_order_only=True)
    order, admin = await buy(variant), await make_admin()
    await buy(variant, codes=["HEMAT"])  # an unpaid order does not count as a first purchase
    async with SessionLocal() as db:
        await payments.approve(db, order.id, admin)
        await db.commit()
    with pytest.raises(ShopError):
        await buy(variant, codes=["HEMAT"], email="Sari@Example.com")


async def test_refund_in_parts(variant: Variant) -> None:
    order, admin = await buy(variant, 2), await make_admin()
    total = order.grand_total

    async def give_back(amount: int, restock: bool = False) -> str:
        async with SessionLocal() as db:
            done = await payments.refund(db, order.id, admin, amount, "Rusak", restock)
            await db.commit()
            return done.status

    with pytest.raises(ShopError):
        await give_back(1000)  # not paid yet
    async with SessionLocal() as db:
        await payments.approve(db, order.id, admin)
        await db.commit()
    assert await stock(variant) == (3, 0)
    assert await give_back(50_000) == "paid"
    for wrong in (0, -5, total - 50_000 + 1):
        with pytest.raises(ShopError):
            await give_back(wrong)
    assert await give_back(total - 50_000, restock=True) == "refunded"
    assert await stock(variant) == (5, 0)
    with pytest.raises(ShopError):
        await give_back(1)


async def test_refund_needs_role_and_identity(client: httpx.AsyncClient, variant: Variant) -> None:
    order = await buy(variant)
    for role in ("staff", "manager"):
        client.cookies.clear()
        await sign_in(client, role)
        csrf = token_in((await client.get("/admin/orders")).text)
        data = {"_csrf": csrf, "amount": "1000", "note": "x"}
        assert (await client.post(f"/admin/orders/{order.id}/refund", data=data)).status_code == 403


async def test_order_again_and_my_orders(client: httpx.AsyncClient, variant: Variant) -> None:
    order = await buy(variant, 2)
    token = decrypt(order.public_token_enc)
    csrf = token_in((await client.get(f"/id/order/{token}")).text)
    assert order.number in (await client.get("/id/orders")).text
    r = await client.post(f"/id/order/{token}/again", data={"_csrf": csrf})
    assert r.status_code == 303
    async with SessionLocal() as db:
        c = await cart.get(db, client.cookies.get("toko2_cart"))
        assert c and [i.qty for i in c.items] == [2]


async def test_best_sellers_need_real_sales(variant: Variant) -> None:
    order, admin = await buy(variant), await make_admin()
    async with SessionLocal() as db:
        assert await catalog.best_sellers(db) == []
        await payments.approve(db, order.id, admin)
        await db.commit()
        assert [p.id for p in await catalog.best_sellers(db)] == [variant.product_id]


async def test_filters_and_suggestions(client: httpx.AsyncClient, variant: Variant) -> None:
    assert "Kemeja" in (await client.get("/id/suggest?q=kem")).text
    for query, there in (
        ("warna=nila", True),
        ("warna=merah", False),
        ("ukuran=M&tersedia=1", True),
        ("harga=tinggi", False),
    ):
        assert ("/p/kemeja" in (await client.get(f"/id/search?{query}")).text) is there, query


async def test_csv_export_defuses_formulas(client: httpx.AsyncClient, variant: Variant) -> None:
    order = await buy(variant)
    async with SessionLocal() as db:
        o = await db.get_one(Order, order.id)
        o.contact = {**o.contact, "name": '=HYPERLINK("http://x")'}
        await db.commit()
    await sign_in(client, "manager")
    r = await client.get("/admin/orders/export.csv")
    assert r.status_code == 200 and "'=HYPERLINK" in r.text and ",=HYPERLINK" not in r.text


async def test_staff_accounts(client: httpx.AsyncClient) -> None:
    await sign_in(client, "owner")
    headers = {"x-csrf-token": token_in((await client.get("/admin/users")).text)}
    new = {"email": "baru@example.com", "role": "staff"}
    assert (await client.post("/admin/users", data=new, headers=headers)).status_code == 403, "identity first"
    async with SessionLocal() as db:
        await db.execute(update(AdminSession).values(confirmed_at=now()))
        await db.commit()
    invited = await client.post("/admin/users", data=new, headers=headers)
    assert "/admin/setup/" in invited.text
    async with SessionLocal() as db:
        me = (await db.scalars(select(AdminUser).where(AdminUser.role == "owner"))).one()
    demote = await client.post(f"/admin/users/{me.id}", data={"role": "staff"}, headers=headers)
    assert demote.status_code == 422, "the last owner cannot remove themselves"


async def test_category_with_products_stays(client: httpx.AsyncClient, variant: Variant) -> None:
    await sign_in(client, "manager")
    csrf = token_in((await client.get("/admin/categories")).text)
    async with SessionLocal() as db:
        cat = (await db.scalars(select(Category))).one()
    r = await client.post(f"/admin/categories/{cat.id}", data={"_csrf": csrf, "action": "delete"})
    assert r.status_code == 422
    assert (await client.post("/admin/categories", data={"_csrf": csrf, "name_id": "Sepatu"})).status_code == 303

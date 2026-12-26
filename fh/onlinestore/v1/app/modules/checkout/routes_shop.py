from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, Response

from app import attribution
from app.core.errors import ShopError
from app.core.i18n import translator
from app.core.ratelimit import client_ip, hit
from app.core.security import decrypt, new_token
from app.db import DB
from app.modules.cart import service as cart
from app.modules.checkout import service as checkout
from app.modules.orders.models import Order
from app.modules.payments.service import bank_accounts
from app.modules.settings.schemas import Payments
from app.modules.settings.service import load
from app.modules.shipping.service import PROVINCES
from app.web import CART, Locale, check_csrf, go, render

router = APIRouter(dependencies=[Depends(check_csrf)])
FIELDS = tuple(checkout.CheckoutForm.model_fields)


async def _form(request: Request) -> tuple[dict[str, str], list[str]]:
    form = await request.form()
    codes = [str(c)[:30] for c in form.getlist("voucher") if isinstance(c, str) and c.strip()]
    return {k: str(form.get(k, ""))[:400] for k in FIELDS}, codes[:3]


async def _summary(
    db: DB, request: Request, locale: str, values: dict[str, str], codes: list[str], drop_invalid: bool = True
) -> dict[str, Any]:
    """Recalculated from the cart every time. A voucher that stopped applying is dropped with its reason."""
    _ = translator(locale)
    view = await cart.view(db, await cart.get(db, request.cookies.get(CART)))
    error, good = "", list(codes)
    while True:
        try:
            q = await checkout.price(db, view.subtotal, view.grams, values["province"], good, values["email"])
            break
        except ShopError as e:
            error = _(e.message, **e.params)
            good.pop()
    return {"cart": view, "quote": q, "codes": [v.code for v in q.vouchers], "voucher_error": error}


@router.get("/{locale}/checkout", response_class=HTMLResponse)
async def form(request: Request, db: DB, locale: Locale) -> Response:
    values = dict.fromkeys(FIELDS, "")
    linked = request.cookies.get(attribution.VOUCHER, "")
    summary = await _summary(db, request, locale, values, [linked] if linked else [])
    if not summary["cart"].count:
        return go(f"/{locale}/cart")
    return await _page(request, db, locale, values, summary)


async def _page(
    request: Request, db: DB, locale: str, values: dict[str, str], summary: dict[str, Any],
    errors: dict[str, str] | None = None, problem: str = "", key: str = "", status: int = 200,
) -> Response:  # fmt: skip
    return await render(
        request, db, "shop/checkout.html", locale, status,
        values=values, errors=errors or {}, problem=problem, key=key or new_token(), provinces=PROVINCES,
        payments=await load(db, Payments), banks=await bank_accounts(db), **summary,
    )  # fmt: skip


@router.post("/{locale}/checkout/quote", response_class=HTMLResponse)
async def quote(request: Request, db: DB, locale: Locale) -> Response:
    await hit(f"quote:{client_ip(request)}", 60, 60)
    values, codes = await _form(request)
    return await render(
        request, db, "partials/summary.html", locale, **await _summary(db, request, locale, values, codes)
    )


@router.post("/{locale}/checkout", response_class=HTMLResponse)
async def place(request: Request, db: DB, locale: Locale) -> Response:
    await hit(f"checkout:{client_ip(request)}", 15, 600)
    values, codes = await _form(request)
    key = str((await request.form()).get("idempotency_key", ""))[:64]
    _ = translator(locale)
    if len(key) < 20:
        return go(f"/{locale}/checkout")
    if order := await checkout.existing(db, key):
        return _to_payment(order, locale)
    data, errors = checkout.parse(values)
    basket = await cart.get(db, request.cookies.get(CART))
    if basket is None:
        return go(f"/{locale}/cart")
    problem = ""
    if data:
        try:
            order, token = await checkout.place(db, basket, data, codes, key, locale, attribution.read(request))
            return go(f"/{locale}/pay/{token}")
        except checkout.DuplicateOrder:
            await db.rollback()
            if order := await checkout.existing(db, key):
                return _to_payment(order, locale)
            problem = _("Pesanan belum tersimpan. Tekan sekali lagi.")
        except ShopError as e:
            await db.rollback()
            problem = _(e.message, **e.params)
    summary = await _summary(db, request, locale, values, codes)
    return await _page(request, db, locale, values, summary, errors, problem, key, 422)


def _to_payment(order: Order, locale: str) -> Response:
    return go(f"/{locale}/pay/{decrypt(order.public_token_enc)}")

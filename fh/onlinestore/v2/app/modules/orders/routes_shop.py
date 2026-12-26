from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import select

from app.core.errors import ShopError
from app.core.i18n import translator
from app.core.ratelimit import client_ip, hit
from app.core.security import decrypt
from app.db import DB
from app.modules.cart import service as cart
from app.modules.media.service import MAX_IMAGE, save_proof
from app.modules.orders import service as orders
from app.modules.orders.models import Order
from app.modules.payments import service as payments
from app.modules.shipping.service import tracking
from app.web import CART, Locale, check_csrf, go, remember_order, remembered_orders, render, set_cookie

router = APIRouter(dependencies=[Depends(check_csrf)])


async def _order(db: DB, token: str) -> Order:
    order = await orders.by_token(db, token)
    if order is None:
        raise HTTPException(404)
    return order


@router.get("/{locale}/pay/{token}", response_class=HTMLResponse)
async def pay(request: Request, db: DB, locale: Locale, token: str) -> Response:
    order = await _order(db, token)
    if order.status != "pending_payment":
        return go(f"/{locale}/order/{token}")
    return await _pay_page(request, db, locale, order, token)


async def _pay_page(request: Request, db: DB, locale: str, order: Order, token: str, error: str = "") -> Response:
    return await render(
        request, db, "shop/pay.html", locale, 422 if error else 200,
        order=order, token=token, banks=await payments.bank_accounts(db), error=error,
    )  # fmt: skip


@router.get("/{locale}/pay/{token}/status", response_class=HTMLResponse)
async def status(request: Request, db: DB, locale: Locale, token: str) -> Response:
    order = await _order(db, token)
    if order.status != "pending_payment":
        return go(f"/{locale}/order/{token}", request)
    return await render(request, db, "partials/payment_status.html", locale, order=order, token=token)


@router.post("/{locale}/pay/{token}/proof")
async def proof(request: Request, db: DB, locale: Locale, token: str, file: UploadFile) -> Response:
    await hit(f"proof:{client_ip(request)}", 12, 3600)
    order = await _order(db, token)
    try:
        if order.status != "pending_payment":
            raise ShopError("Pesanan ini sudah tidak menunggu pembayaran.")
        await payments.attach_proof(db, order.id, save_proof(await file.read(MAX_IMAGE + 1)))
    except ShopError as e:
        await db.rollback()
        return await _pay_page(
            request, db, locale, await _order(db, token), token, translator(locale)(e.message, **e.params)
        )
    return go(f"/{locale}/pay/{token}")


@router.get("/{locale}/order/{token}", response_class=HTMLResponse)
async def order_page(request: Request, db: DB, locale: Locale, token: str) -> Response:
    order = await _order(db, token)
    response = await render(request, db, "shop/order.html", locale, order=order, token=token)
    remember_order(request, response, token)
    return response


@router.get("/{locale}/track", response_class=HTMLResponse)
async def track_form(request: Request, db: DB, locale: Locale) -> Response:
    return await render(request, db, "shop/track.html", locale, error="", number="", email="")


@router.post("/{locale}/track", response_class=HTMLResponse)
async def track(
    request: Request, db: DB, locale: Locale, number: Annotated[str, Form()] = "", email: Annotated[str, Form()] = ""
) -> Response:
    await hit(f"track:{client_ip(request)}", 10, 600)
    order = await db.scalar(select(Order).where(Order.number == number.strip().upper()))
    if order is None or order.contact.get("email") != email.strip().lower():
        error = translator(locale)("Tidak ada pesanan dengan nomor dan email itu.")
        return await render(
            request, db, "shop/track.html", locale, 404, error=error, number=number[:40], email=email[:200]
        )
    return go(f"/{locale}/order/{decrypt(order.public_token_enc)}")


@router.get("/{locale}/orders", response_class=HTMLResponse)
async def mine(request: Request, db: DB, locale: Locale) -> Response:
    """Orders placed from this browser."""
    found = [(t, o) for t in remembered_orders(request) if (o := await orders.by_token(db, t))]
    return await render(request, db, "shop/orders.html", locale, orders=found)


@router.post("/{locale}/order/{token}/again")
async def again(request: Request, db: DB, locale: Locale, token: str) -> Response:
    await hit(f"cart:{client_ip(request)}", 60, 60)
    order = await _order(db, token)
    wanted = [(i.variant_id, i.qty) for i in order.items if i.variant_id]
    cart_token, _ = await cart.add_again(db, request.cookies.get(CART), wanted)
    response = go(f"/{locale}/cart")
    if cart_token:
        set_cookie(response, CART, cart_token, 30)
    return response


@router.get("/{locale}/order/{token}/tracking", response_class=HTMLResponse)
async def parcel(request: Request, db: DB, locale: Locale, token: str) -> Response:
    await hit(f"tracking:{client_ip(request)}", 30, 600)
    order = await _order(db, token)
    s = order.shipment
    found = None
    if s.tracking_number:
        found = await tracking(db, s.courier_code, s.tracking_number, order.contact["phone"])
    return await render(request, db, "partials/tracking.html", locale, parcel=found)

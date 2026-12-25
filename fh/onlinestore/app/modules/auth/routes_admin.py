import base64
import io
from typing import Annotated

import pyotp
import qrcode
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from qrcode.image.svg import SvgPathImage
from sqlalchemy import func, select

from app.core.errors import ShopError
from app.core.ratelimit import client_ip, hit
from app.db import DB
from app.modules.auth import service as auth
from app.modules.auth.models import AdminUser
from app.modules.catalog.models import Product, Variant
from app.modules.orders.models import Order
from app.modules.payments.models import Payment
from app.modules.settings.schemas import Store
from app.modules.settings.service import load
from app.web import ADMIN, Admin, check_csrf, drop_cookie, go, render, set_cookie

router = APIRouter(prefix="/admin", dependencies=[Depends(check_csrf)])


@router.get("/login", response_class=HTMLResponse)
async def login_form(request: Request, db: DB) -> Response:
    return await render(request, db, "admin/login.html", error="", email="")


@router.post("/login", response_class=HTMLResponse)
async def login(
    request: Request,
    db: DB,
    email: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
    code: Annotated[str, Form()] = "",
) -> Response:
    await hit(f"login:{client_ip(request)}", 20, 900)
    try:
        token = await auth.login(db, request, email, password[:200], code[:20])
    except ShopError as e:
        return await render(request, db, "admin/login.html", http_status=401, error=e.message, email=email[:200])
    response = go("/admin/")
    set_cookie(response, ADMIN, token, 0.5)
    return response


@router.post("/logout")
async def logout(request: Request, db: DB) -> Response:
    await auth.logout(db, request.cookies.get(ADMIN, ""))
    response = go("/admin/login")
    drop_cookie(response, ADMIN)
    return response


async def _setup_page(request: Request, db: DB, user: AdminUser, token: str, error: str = "") -> Response:
    secret = auth.pending_secret(user)
    name = (await load(db, Store)).name
    uri = pyotp.TOTP(secret).provisioning_uri(user.email, issuer_name=name)
    buf = io.BytesIO()
    qrcode.make(uri, image_factory=SvgPathImage, border=2).save(buf)
    await db.commit()
    return await render(
        request, db, "admin/setup.html", http_status=422 if error else 200, error=error, email=user.email,
        secret=secret, token=token, qr=base64.b64encode(buf.getvalue()).decode(),
    )  # fmt: skip


@router.get("/setup/{token}", response_class=HTMLResponse)
async def setup_form(request: Request, db: DB, token: str) -> Response:
    await hit(f"setup:{client_ip(request)}", 30, 900)
    user = await auth.by_setup_token(db, token)
    if user is None:
        raise HTTPException(404)
    return await _setup_page(request, db, user, token)


@router.post("/setup/{token}", response_class=HTMLResponse)
async def setup(
    request: Request, db: DB, token: str, password: Annotated[str, Form()] = "", code: Annotated[str, Form()] = ""
) -> Response:
    await hit(f"setup:{client_ip(request)}", 30, 900)
    user = await auth.by_setup_token(db, token)
    if user is None:
        raise HTTPException(404)
    try:
        codes = await auth.finish_setup(db, user, password[:200], code)
    except ShopError as e:
        return await _setup_page(request, db, user, token, e.message)
    return await render(request, db, "admin/recovery.html", codes=codes)


@router.get("/", response_class=HTMLResponse)
async def dashboard(request: Request, db: DB, user: Admin) -> Response:
    counts = {s: n for s, n in await db.execute(select(Order.status, func.count()).group_by(Order.status))}
    review = list(
        await db.scalars(
            select(Order)
            .join(Payment, Payment.order_id == Order.id)
            .where(Payment.status == "review")
            .order_by(Order.created_at)
            .limit(20)
        )
    )
    paid = ("paid", "processing", "shipped", "completed")
    since = func.now() - func.make_interval(0, 0, 0, 30)
    sales = await db.scalar(
        select(func.coalesce(func.sum(Order.grand_total), 0)).where(Order.status.in_(paid), Order.created_at > since)
    )
    source = Order.utm["last"]["utm_campaign"].astext
    campaigns = list(
        await db.execute(
            select(source, func.count(), func.sum(Order.grand_total))
            .where(Order.status.in_(paid), source.is_not(None))
            .group_by(source)
            .order_by(func.sum(Order.grand_total).desc())
            .limit(10)
        )
    )
    low = list(
        await db.execute(
            select(Variant, Product)
            .join(Product, Product.id == Variant.product_id)
            .where(Product.status == "active", Variant.stock_on_hand - Variant.stock_reserved <= 3)
            .order_by(Variant.stock_on_hand - Variant.stock_reserved)
            .limit(12)
        )
    )
    return await render(
        request, db, "admin/dashboard.html", user=user,
        counts=counts, review=review, sales=int(sales or 0), low=low, campaigns=campaigns,
    )  # fmt: skip

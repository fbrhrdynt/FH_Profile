import base64
import io
from typing import Annotated

import pyotp
import qrcode
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from qrcode.image.svg import SvgPathImage

from app.core.errors import ShopError
from app.core.ratelimit import client_ip, hit
from app.db import DB
from app.modules.auth import service as auth
from app.modules.auth.models import AdminUser
from app.modules.catalog import service as catalog
from app.modules.settings.schemas import Store
from app.modules.settings.service import load
from app.web import ADMIN, check_csrf, drop_cookie, go, render, set_cookie

router = APIRouter(prefix="/admin", dependencies=[Depends(check_csrf)])


async def _login_page(request: Request, db: DB, error: str = "", email: str = "") -> Response:
    lead = await catalog.featured(db)
    return await render(
        request, db, "admin/login.html", http_status=401 if error else 200, error=error, email=email, lead=lead
    )


@router.get("/login", response_class=HTMLResponse)
async def login_form(request: Request, db: DB) -> Response:
    return await _login_page(request, db)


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
        return await _login_page(request, db, e.message, email[:200])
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
    # Signed in right away, so the next step can be adding a passkey.
    session = auth.open_session(db, request, user)
    await db.commit()
    response = await render(request, db, "admin/recovery.html", codes=codes)
    set_cookie(response, ADMIN, session, 0.5)
    return response

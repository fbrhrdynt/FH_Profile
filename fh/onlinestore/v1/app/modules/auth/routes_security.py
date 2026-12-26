"""Passkeys, identity checks before sensitive changes, and the admin's own sessions."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel
from sqlalchemy import delete, func, select

from app.core.errors import ShopError
from app.core.ratelimit import client_ip, hit
from app.db import DB, now
from app.modules.audit.service import record
from app.modules.auth import passkeys
from app.modules.auth import service as auth
from app.modules.auth.models import AdminSession, Passkey, RecoveryCode
from app.modules.settings.schemas import Store
from app.modules.settings.service import load
from app.web import ADMIN, Admin, check_csrf, device_name, go, need_confirmation, render, set_cookie, url

router = APIRouter(prefix="/admin", dependencies=[Depends(check_csrf)])


class Answer(BaseModel):
    ceremony: str
    credential: dict[str, Any]
    name: str = ""


def refused(e: ShopError) -> JSONResponse:
    return JSONResponse({"error": e.message}, 422)


@router.post("/passkey/login/options")
async def login_options(request: Request, db: DB) -> Response:
    await hit(f"passkey:{client_ip(request)}", 60, 900)
    return JSONResponse(await passkeys.ask(db, "login"))


@router.post("/passkey/login")
async def login(request: Request, db: DB, body: Answer) -> Response:
    await hit(f"login:{client_ip(request)}", 20, 900)
    try:
        token = await passkeys.login(db, request, body.ceremony, body.credential)
    except ShopError as e:
        await db.rollback()
        return refused(e)
    response = JSONResponse({"go": url("/admin/")})
    set_cookie(response, ADMIN, token, 0.5)
    return response


@router.get("/confirm")
async def confirm_state(request: Request, db: DB, user: Admin, for_passkey: bool = False) -> Response:
    fresh = await auth.confirmed(db, request.cookies.get(ADMIN), after_login=for_passkey)
    return JSONResponse({"fresh": fresh, "passkey": bool(await passkeys.of_user(db, user.id))})


@router.post("/confirm/options")
async def confirm_options(request: Request, db: DB, user: Admin) -> Response:
    await hit(f"passkey:{client_ip(request)}", 60, 900)
    return JSONResponse(await passkeys.ask(db, "confirm", user))


@router.post("/confirm/passkey")
async def confirm_passkey(request: Request, db: DB, user: Admin, body: Answer) -> Response:
    await hit(f"confirm:{user.id}", 15, 900)
    try:
        await passkeys.answer(db, "confirm", body.ceremony, body.credential, user)
    except ShopError as e:
        await db.rollback()
        return refused(e)
    await auth.mark_confirmed(db, request.cookies.get(ADMIN))
    return JSONResponse({"ok": True})


@router.post("/confirm/password")
async def confirm_password(
    request: Request, db: DB, user: Admin, password: Annotated[str, Form()] = "", code: Annotated[str, Form()] = ""
) -> Response:
    await hit(f"confirm:{user.id}", 15, 900)
    try:
        await auth.confirm_password(db, user.id, request.cookies.get(ADMIN), password[:200], code[:20])
    except ShopError as e:
        await db.rollback()
        return refused(e)
    return JSONResponse({"ok": True})


@router.post("/passkey/options")
async def register_options(request: Request, db: DB, user: Admin) -> Response:
    await need_confirmation(request, db, after_login=True)
    try:
        return JSONResponse(await passkeys.offer(db, user, (await load(db, Store)).name))
    except ShopError as e:
        return refused(e)


@router.post("/passkey")
async def register(request: Request, db: DB, user: Admin, body: Answer) -> Response:
    await need_confirmation(request, db, after_login=True)
    try:
        name = body.name or device_name(request.headers.get("user-agent", ""))
        key = await passkeys.register(db, user, body.ceremony, body.credential, name)
    except ShopError as e:
        await db.rollback()
        return refused(e)
    record(db, user, client_ip(request), "passkey.create", "passkey", key.name)
    await db.commit()
    return JSONResponse({"ok": True})


@router.post("/passkey/{key_id}/delete")
async def delete_passkey(request: Request, db: DB, user: Admin, key_id: uuid.UUID) -> Response:
    await need_confirmation(request, db)
    key = await db.scalar(select(Passkey).where(Passkey.id == key_id, Passkey.user_id == user.id))
    if key is None:
        raise HTTPException(404)
    await db.delete(key)
    record(db, user, client_ip(request), "passkey.delete", "passkey", key.name)
    await db.commit()
    return go("/admin/security?saved")


async def _page(request: Request, db: DB, user: Admin, codes: list[str] | None = None) -> Response:
    sessions = await db.scalars(
        select(AdminSession)
        .where(
            AdminSession.user_id == user.id,
            AdminSession.expires_at > now(),
            AdminSession.last_seen_at > now() - auth.IDLE,
        )
        .order_by(AdminSession.last_seen_at.desc())
    )
    left = await db.scalar(select(func.count()).where(RecoveryCode.user_id == user.id, RecoveryCode.used_at.is_(None)))
    here = await auth.session_of(db, request.cookies.get(ADMIN))
    return await render(
        request, db, "admin/security.html", user=user, keys=await passkeys.of_user(db, user.id),
        sessions=list(sessions), here=here.id if here else None, codes=codes, codes_left=left,
        saved="saved" in request.query_params,
    )  # fmt: skip


@router.get("/security", response_class=HTMLResponse)
async def security(request: Request, db: DB, user: Admin) -> Response:
    return await _page(request, db, user)


@router.post("/security/codes")
async def new_codes(request: Request, db: DB, user: Admin) -> Response:
    await need_confirmation(request, db)
    codes = await auth.renew_recovery_codes(db, user)
    record(db, user, client_ip(request), "recovery.renew", "admin_user", user.email)
    await db.commit()
    return await _page(request, db, user, codes)


@router.post("/security/sessions/close")
async def close_sessions(request: Request, db: DB, user: Admin) -> Response:
    here = await auth.session_of(db, request.cookies.get(ADMIN))
    await db.execute(
        delete(AdminSession).where(AdminSession.user_id == user.id, AdminSession.id != (here.id if here else None))
    )
    record(db, user, client_ip(request), "session.close_others", "admin_user", user.email)
    await db.commit()
    return go("/admin/security?saved")

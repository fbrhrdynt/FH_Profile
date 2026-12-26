"""Who may use the admin. Owners only, and each change needs fresh identity."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import delete, func, select

from app.core.ratelimit import client_ip
from app.db import DB
from app.modules.audit.service import record
from app.modules.auth import service as auth
from app.modules.auth.models import ROLES, AdminSession, AdminUser
from app.web import Admin, Owner, check_csrf, go, need_confirmation, public, render

router = APIRouter(prefix="/admin/users", dependencies=[Depends(check_csrf)])


async def _page(request: Request, db: DB, user: Admin, error: str = "", link: str = "", invited: str = "") -> Response:
    people = list(await db.scalars(select(AdminUser).order_by(AdminUser.created_at)))
    return await render(
        request, db, "admin/users.html", http_status=422 if error else 200, user=user, people=people, roles=ROLES,
        error=error, link=link, invited=invited, saved="saved" in request.query_params,
    )  # fmt: skip


@router.get("", response_class=HTMLResponse)
async def index(request: Request, db: DB, user: Owner) -> Response:
    return await _page(request, db, user)


@router.post("")
async def invite(
    request: Request, db: DB, user: Owner, email: Annotated[str, Form()] = "", role: Annotated[str, Form()] = "staff"
) -> Response:
    await need_confirmation(request, db)
    email = email.strip().lower()[:200]
    if "@" not in email or role not in ROLES:
        return await _page(request, db, user, "Isi email yang benar dan pilih perannya.")
    if await db.scalar(select(AdminUser.id).where(AdminUser.email == email, AdminUser.password_hash.is_not(None))):
        return await _page(request, db, user, "Email itu sudah punya akun.")
    token = await auth.invite(db, email, role)
    record(db, user, client_ip(request), "user.invite", "admin_user", email, None, {"role": role})
    await db.commit()
    return await _page(request, db, user, link=public(f"/admin/setup/{token}"), invited=email)


@router.post("/{user_id}")
async def change(
    request: Request,
    db: DB,
    user: Owner,
    user_id: uuid.UUID,
    role: Annotated[str, Form()] = "",
    active: Annotated[bool, Form()] = False,
) -> Response:
    await need_confirmation(request, db)
    target = await db.get(AdminUser, user_id, with_for_update=True)
    if target is None or role not in ROLES:
        raise HTTPException(404)
    if target.id == user.id:
        return await _page(request, db, user, "Kamu tidak bisa mengubah akunmu sendiri di sini.")
    q = select(func.count()).select_from(AdminUser).where(AdminUser.role == "owner", AdminUser.is_active)
    losing = target.role == "owner" and target.is_active and not (role == "owner" and active)
    if losing and (await db.scalar(q) or 0) < 2:
        return await _page(request, db, user, "Harus ada minimal satu pemilik yang aktif.")
    before = {"role": target.role, "active": target.is_active}
    target.role, target.is_active = role, active
    if not active:
        await db.execute(delete(AdminSession).where(AdminSession.user_id == target.id))
    after = {"role": role, "active": active}
    record(db, user, client_ip(request), "user.change", "admin_user", target.email, before, after)
    await db.commit()
    return go("/admin/users?saved")

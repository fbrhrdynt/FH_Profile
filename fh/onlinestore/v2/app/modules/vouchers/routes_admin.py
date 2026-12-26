import re
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.errors import ShopError
from app.core.ratelimit import client_ip
from app.db import DB
from app.modules.audit.service import record
from app.modules.catalog import service as catalog
from app.modules.catalog.routes_admin import moment, number
from app.modules.vouchers.models import Voucher
from app.web import Admin, Manager, check_csrf, go, render, undo

router = APIRouter(prefix="/admin/vouchers", dependencies=[Depends(check_csrf)])


async def _index(request: Request, db: DB, user: Admin, error: str = "") -> Response:
    rows = list(await db.scalars(select(Voucher).order_by(Voucher.is_active.desc(), Voucher.created_at.desc())))
    return await render(
        request,
        db,
        "admin/vouchers.html",
        http_status=422 if error else 200,
        user=user,
        vouchers=rows,
        error=error,
        cats=await catalog.categories(db),
    )


@router.get("", response_class=HTMLResponse)
async def index(request: Request, db: DB, user: Admin) -> Response:
    return await _index(request, db, user)


@router.post("")
async def create(
    request: Request,
    db: DB,
    user: Manager,
    code: Annotated[str, Form()] = "",
    kind: Annotated[str, Form()] = "",
    value: Annotated[str, Form()] = "",
    max_discount: Annotated[str, Form()] = "",
    min_spend: Annotated[str, Form()] = "",
    quota_total: Annotated[str, Form()] = "",
    quota_per_customer: Annotated[str, Form()] = "",
    starts_at: Annotated[str, Form()] = "",
    ends_at: Annotated[str, Form()] = "",
    first_order_only: Annotated[bool, Form()] = False,
    category: Annotated[str, Form()] = "",
) -> Response:
    try:
        code = code.strip().upper()
        if not re.fullmatch(r"[A-Z0-9]{3,30}", code):
            raise ShopError("Kode berisi 3-30 huruf atau angka, tanpa spasi.")
        if kind not in ("percent", "amount", "shipping"):
            raise ShopError("Pilih jenis voucher.")
        v = Voucher(
            code=code,
            kind=kind,
            value=number(value, "Nilai", 1, 100 if kind == "percent" else 100_000_000),
            max_discount=number(max_discount, "Maksimal potongan", 1) if max_discount else None,
            min_spend=number(min_spend, "Minimal belanja") if min_spend else 0,
            quota_total=number(quota_total, "Kuota", 1) if quota_total else None,
            quota_per_customer=number(quota_per_customer, "Kuota per pembeli", 1) if quota_per_customer else None,
            starts_at=moment(starts_at),
            ends_at=moment(ends_at),
            first_order_only=first_order_only,
            category_id=uuid.UUID(category) if category and kind != "shipping" else None,
        )
        if v.starts_at and v.ends_at and v.ends_at <= v.starts_at:
            raise ShopError("Waktu berakhir harus sesudah waktu mulai.")
        db.add(v)
        record(db, user, client_ip(request), "voucher.create", "voucher", code)
        await db.commit()
    except (ShopError, ValueError, IntegrityError) as e:
        known = {IntegrityError: "Kode itu sudah dipakai.", ValueError: "Tanggal belum benar."}
        message = e.message if isinstance(e, ShopError) else known.get(type(e), "Isian belum benar.")
        return await _index(request, db, await undo(db, user), message)
    return go("/admin/vouchers")


@router.post("/{voucher_id}/toggle")
async def toggle(request: Request, db: DB, user: Manager, voucher_id: uuid.UUID) -> Response:
    v = await db.get(Voucher, voucher_id)
    if v is None:
        raise HTTPException(404)
    v.is_active = not v.is_active
    record(db, user, client_ip(request), "voucher.toggle", "voucher", v.code, None, {"active": v.is_active})
    await db.commit()
    return go("/admin/vouchers")

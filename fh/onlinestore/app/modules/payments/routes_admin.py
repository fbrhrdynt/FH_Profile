import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import ValidationError
from sqlalchemy import select

from app.core.errors import ShopError
from app.core.ratelimit import client_ip, hit
from app.db import DB
from app.modules.audit.service import record
from app.modules.auth import service as auth
from app.modules.payments.models import BankAccount
from app.modules.settings.schemas import Payments
from app.modules.settings.service import load, save
from app.web import Admin, Manager, Owner, check_csrf, go, render, undo

router = APIRouter(prefix="/admin/payments", dependencies=[Depends(check_csrf)])


async def _index(request: Request, db: DB, user: Admin, error: str = "") -> Response:
    banks = list(await db.scalars(select(BankAccount).order_by(BankAccount.created_at)))
    return await render(
        request, db, "admin/payments.html", http_status=422 if error else 200, user=user,
        banks=banks, settings=await load(db, Payments), error=error, saved="saved" in request.query_params,
    )  # fmt: skip


@router.get("", response_class=HTMLResponse)
async def index(request: Request, db: DB, user: Manager) -> Response:
    return await _index(request, db, user)


@router.post("")
async def settings(
    request: Request,
    db: DB,
    user: Owner,
    transfer_hours: Annotated[int, Form()],
    transfer_enabled: Annotated[bool, Form()] = False,
    unique_code: Annotated[bool, Form()] = False,
) -> Response:
    try:
        new = Payments(transfer_enabled=transfer_enabled, transfer_hours=transfer_hours, unique_code=unique_code)
    except ValidationError:
        return await _index(request, db, user, "Batas waktu transfer 1 sampai 72 jam.")
    before = await load(db, Payments)
    await save(db, new)
    ip = client_ip(request)
    record(db, user, ip, "settings.payments", "settings", "payments", before.model_dump(), new.model_dump())
    await db.commit()
    return go("/admin/payments?saved")


@router.post("/banks")
async def add_bank(
    request: Request,
    db: DB,
    user: Owner,
    bank_name: Annotated[str, Form()] = "",
    account_number: Annotated[str, Form()] = "",
    holder_name: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
    code: Annotated[str, Form()] = "",
) -> Response:
    await hit(f"bank:{user.id}", 10, 900)
    digits = account_number.replace(" ", "").replace("-", "")
    try:
        if not bank_name.strip() or not holder_name.strip() or not digits.isdigit() or not 6 <= len(digits) <= 20:
            raise ShopError("Isi nama bank, nomor rekening, dan nama pemilik rekening.")
        await auth.confirm(db, user.id, password[:200], code)
        b = BankAccount(bank_name=bank_name.strip()[:40], account_number=digits, holder_name=holder_name.strip()[:80])
        db.add(b)
        after = {"bank": b.bank_name, "ending": digits[-4:]}
        record(db, user, client_ip(request), "bank.create", "bank_account", digits[-4:], None, after)
        await db.commit()
    except ShopError as e:
        return await _index(request, db, await undo(db, user), e.message)
    return go("/admin/payments?saved")


@router.post("/banks/{bank_id}/toggle")
async def toggle_bank(
    request: Request,
    db: DB,
    user: Owner,
    bank_id: uuid.UUID,
    password: Annotated[str, Form()] = "",
    code: Annotated[str, Form()] = "",
) -> Response:
    await hit(f"bank:{user.id}", 10, 900)
    b = await db.get(BankAccount, bank_id)
    if b is None:
        raise HTTPException(404)
    try:
        if not b.is_active:
            await auth.confirm(db, user.id, password[:200], code)
    except ShopError as e:
        return await _index(request, db, await undo(db, user), e.message)
    b.is_active = not b.is_active
    after = {"active": b.is_active}
    record(db, user, client_ip(request), "bank.toggle", "bank_account", b.account_number[-4:], None, after)
    await db.commit()
    return go("/admin/payments?saved")

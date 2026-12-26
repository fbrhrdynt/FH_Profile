import csv
import io
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, Response
from sqlalchemy import ColumnElement, func, or_, select

from app.core.errors import ShopError
from app.core.i18n import ZONE, translator
from app.core.ratelimit import client_ip
from app.db import DB, now
from app.modules.audit.service import record
from app.modules.desk.routes_admin import STOPS, stops
from app.modules.media.service import private_dir
from app.modules.orders import service as orders
from app.modules.orders.models import ORDER_STATUS, Order
from app.modules.payments import service as payments
from app.modules.payments.models import ManualProof, Payment
from app.modules.settings.schemas import COURIERS
from app.web import Admin, Manager, check_csrf, go, in_place, need_confirmation, render, templates, trigger, undo

router = APIRouter(prefix="/admin/orders", dependencies=[Depends(check_csrf)])
PER_PAGE = 30
STATUS_TEXT = {
    "pending_payment": "Menunggu pembayaran",
    "paid": "Lunas",
    "processing": "Disiapkan",
    "shipped": "Dikirim",
    "completed": "Selesai",
    "cancelled": "Dibatalkan",
    "expired": "Kedaluwarsa",
    "refunded": "Dana dikembalikan",
}
templates.globals["STATUS_TEXT"] = STATUS_TEXT


DONE_TEXT = {
    "approve": "Pembayaran %s dicatat lunas",
    "reject": "Bukti %s ditolak, pembeli bisa mengirim lagi",
    "cancel": "Pesanan %s dibatalkan",
    "process": "Pesanan %s mulai disiapkan",
    "ship": "Resi %s tersimpan",
    "complete": "Pesanan %s selesai",
    "refund": "Pengembalian dana %s dicatat",
}


@router.get("", response_class=HTMLResponse)
async def index(request: Request, db: DB, user: Admin, status: str = "", q: str = "", page: int = 1) -> Response:
    where: list[ColumnElement[bool]] = []
    if status in STOPS:
        where.append(STOPS[status])
    elif status in ORDER_STATUS:
        where.append(Order.status == status)
    if q.strip():
        like = f"%{q.strip()[:60]}%"
        contact = (Order.contact[k].astext.ilike(like) for k in ("name", "email", "phone"))
        where.append(or_(Order.number.ilike(like), *contact))
    page = max(1, min(page, 1000))
    total = await db.scalar(select(func.count()).select_from(Order).where(*where)) or 0
    rows = await db.scalars(
        select(Order).where(*where).order_by(Order.created_at.desc()).limit(PER_PAGE).offset((page - 1) * PER_PAGE)
    )
    counts = {s: n for s, n in await db.execute(select(Order.status, func.count()).group_by(Order.status))}
    counts |= {s.key: s.count for s in await stops(db)}
    template = "admin/_orders.html" if in_place(request) else "admin/orders.html"
    return await render(
        request, db, template, user=user,
        orders=list(rows), status=status, q=q, page=page, pages=-(-total // PER_PAGE), total=total,
        counts=counts, everything=await db.scalar(select(func.count()).select_from(Order)),
    )  # fmt: skip


async def _show(request: Request, db: DB, user: Admin, order_id: uuid.UUID, error: str = "") -> Response:
    """The same content as a side panel or as its own page."""
    order = await db.get(Order, order_id, populate_existing=True)
    if order is None:
        raise HTTPException(404)
    panel = in_place(request)
    template = "admin/_order.html" if panel else "admin/order.html"
    return await render(
        request, db, template, http_status=422 if error and not panel else 200,
        user=user, order=order, error=error, panel=panel, couriers=COURIERS,
    )  # fmt: skip


COLUMNS = ("nomor", "waktu", "status", "nama", "email", "hp", "kota", "provinsi", "barang", "subtotal", "potongan",
           "ongkir", "potongan_ongkir", "kode_unik", "total", "kurir", "resi", "kampanye")  # fmt: skip


def cell(value: object) -> str:
    """Spreadsheets run text that starts like a formula, so such text gets a leading quote."""
    text = str(value)
    return f"'{text}" if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


@router.get("/export.csv")
async def export(request: Request, db: DB, user: Manager) -> Response:
    rows = await db.scalars(select(Order).order_by(Order.created_at.desc()).limit(5000))
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(COLUMNS)
    count = 0
    for o in rows:
        goods = "; ".join(f"{i.name} {i.color} {i.size} x{i.qty}" for i in o.items)
        c, a, s = o.contact, o.address, o.shipment
        campaign = (o.utm.get("last") or {}).get("utm_campaign", "")
        w.writerow([
            cell(x) for x in (
                o.number, o.created_at.astimezone(ZONE).strftime("%Y-%m-%d %H:%M"), STATUS_TEXT[o.status], c["name"],
                c["email"], f"0{c['phone'][2:]}", a["city"], a["province"], goods,
            )
        ] + [o.subtotal, o.product_discount, o.shipping_cost, o.shipping_discount, o.fee_total, o.grand_total]
          + [cell(x) for x in (f"{s.courier} {s.service}".strip(), s.tracking_number or "", campaign)])  # fmt: skip
        count += 1
    record(db, user, client_ip(request), "order.export", "order", f"{count} pesanan")
    await db.commit()
    name = f"pesanan-{now().astimezone(ZONE):%Y%m%d}.csv"
    headers = {"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"}
    return Response("\ufeff" + out.getvalue(), media_type="text/csv; charset=utf-8", headers=headers)


@router.get("/{order_id}/label", response_class=HTMLResponse)
async def label(request: Request, db: DB, user: Admin, order_id: uuid.UUID) -> Response:
    order = await db.get(Order, order_id)
    if order is None:
        raise HTTPException(404)
    return await render(request, db, "admin/label.html", order=order)


@router.get("/{order_id}", response_class=HTMLResponse)
async def show(request: Request, db: DB, user: Admin, order_id: uuid.UUID) -> Response:
    return await _show(request, db, user, order_id)


@router.get("/{order_id}/proof/{proof_id}")
async def proof(db: DB, user: Admin, order_id: uuid.UUID, proof_id: uuid.UUID) -> Response:
    p = await db.get(ManualProof, proof_id)
    payment = await db.get(Payment, p.payment_id) if p else None
    if p is None or payment is None or payment.order_id != order_id:
        raise HTTPException(404)
    return FileResponse(private_dir() / p.file_path, media_type="image/jpeg")


@router.post("/{order_id}/{action}")
async def act(
    request: Request,
    db: DB,
    user: Admin,
    order_id: uuid.UUID,
    action: str,
    note: Annotated[str, Form()] = "",
    courier: Annotated[str, Form()] = "",
    tracking: Annotated[str, Form()] = "",
    amount: Annotated[str, Form()] = "",
    restock: Annotated[bool, Form()] = False,
) -> Response:
    if action in ("approve", "reject", "cancel", "refund") and user.role == "staff":
        raise HTTPException(403)
    if await db.get(Order, order_id) is None:
        raise HTTPException(404)
    if action == "refund":
        await need_confirmation(request, db)
    try:
        order = await orders.locked(db, order_id)
        before = {"status": order.status, "payment": order.payment.status}
        if action == "approve":
            await payments.approve(db, order_id, user)
        elif action == "reject":
            await payments.reject(db, order_id, user, note)
        elif action == "cancel":
            await orders.release(db, order, "cancelled")
        elif action == "refund":
            digits = amount.replace(".", "").replace("Rp", "").strip()
            await payments.refund(db, order_id, user, int(digits) if digits.isdigit() else 0, note, restock)
        elif action == "process" and order.status == "paid":
            order.status = "processing"
        elif action == "ship" and order.status in ("paid", "processing"):
            if not courier.strip() or not tracking.strip():
                raise ShopError("Isi kurir dan nomor resi.")
            order.shipment.courier = COURIERS.get(courier, courier.strip()[:60])
            order.shipment.courier_code = courier if courier in COURIERS else ""
            order.shipment.tracking_number = tracking.strip()[:60]
            order.shipment.shipped_at = now()
            order.status = "shipped"
        elif action == "complete" and order.status == "shipped":
            order.status = "completed"
        else:
            raise ShopError("Status pesanan sudah berubah. Muat ulang halaman ini.")
        after = {"status": order.status, "note": note[:300]}
        record(db, user, client_ip(request), f"order.{action}", "order", order.number, before, after)
        await db.commit()
    except ShopError as e:
        fresh = await undo(db, user)
        return await _show(request, db, fresh, order_id, translator("id")(e.message, **e.params))
    if in_place(request):
        response = await _show(request, db, user, order_id)
        return trigger(response, **{"orders-changed": True, "toast": DONE_TEXT[action] % order.number})
    return go(f"/admin/orders/{order_id}")

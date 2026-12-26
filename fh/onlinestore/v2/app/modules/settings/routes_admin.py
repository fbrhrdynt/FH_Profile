from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, ValidationError
from sqlalchemy import select

from app.core.ratelimit import client_ip
from app.core.security import encrypt
from app.db import DB
from app.modules.audit.models import AuditLog
from app.modules.audit.service import record
from app.modules.settings.schemas import (
    COURIERS,
    PAGES,
    PRESETS,
    ZONES,
    Courier,
    Page,
    Pages,
    Shipping,
    Store,
    Theme,
    ThemeHistory,
    Zone,
)
from app.modules.settings.service import GROUPS, load, save
from app.modules.shipping import rajaongkir
from app.modules.shipping.models import Place
from app.modules.shipping.rajaongkir import CourierError
from app.modules.shipping.service import calls_today, find_places, options, province_name
from app.web import Admin, Manager, Owner, check_csrf, go, render

router = APIRouter(prefix="/admin", dependencies=[Depends(check_csrf)])


def _message(e: ValidationError) -> str:
    first = e.errors()[0]
    if first["type"] == "value_error":
        return str(first["msg"]).removeprefix("Value error, ")
    return f"Isian {' '.join(str(x) for x in first['loc'])} belum benar."


async def _store(request: Request, db: DB, user: Admin, new: BaseModel) -> None:
    before = await load(db, type(new))
    await save(db, new)
    group = GROUPS[type(new)]
    record(db, user, client_ip(request), f"settings.{group}", "settings", group, before.model_dump(), new.model_dump())
    await db.commit()


async def _form(request: Request) -> dict[str, str]:
    return {k: str(v).strip() for k, v in (await request.form()).items() if k != "_csrf"}


async def _page(request: Request, db: DB, user: Admin, name: str, value: BaseModel, error: str = "") -> Response:
    return await render(
        request, db, f"admin/{name}.html", http_status=422 if error else 200, user=user, value=value, error=error,
        history=(await load(db, ThemeHistory)).items, courier=await load(db, Courier), couriers=COURIERS,
        calls=await calls_today(db), saved="saved" in request.query_params, presets=PRESETS, zones=ZONES, pages=PAGES,
    )  # fmt: skip


@router.get("/appearance", response_class=HTMLResponse)
async def appearance(request: Request, db: DB, user: Manager) -> Response:
    return await _page(request, db, user, "appearance", await load(db, Theme))


@router.post("/appearance")
async def save_appearance(request: Request, db: DB, user: Manager) -> Response:
    f = await _form(request)
    try:
        history = await load(db, ThemeHistory)
        back = f.pop("restore", "")
        if f.pop("reset", ""):
            new = Theme()
        elif back.isdigit() and int(back) < len(history.items):
            new = history.items[int(back)]
        else:
            new = Theme.model_validate(f)
    except ValidationError as e:
        return await _page(request, db, user, "appearance", await load(db, Theme), _message(e))
    before = await load(db, Theme)
    if before != new:
        await save(db, ThemeHistory(items=[before, *(t for t in history.items if t not in (before, new))][:6]))
    await _store(request, db, user, new)
    return go("/admin/appearance?saved")


@router.get("/store", response_class=HTMLResponse)
async def store(request: Request, db: DB, user: Manager) -> Response:
    return await _page(request, db, user, "store", await load(db, Store))


@router.post("/store")
async def save_store(request: Request, db: DB, user: Owner) -> Response:
    f = await _form(request)
    try:
        new = Store.model_validate({**f, "closed": "closed" in f, "sample_mode": "sample_mode" in f})
    except ValidationError as e:
        return await _page(request, db, user, "store", await load(db, Store), _message(e))
    await _store(request, db, user, new)
    return go("/admin/store?saved")


@router.get("/shipping", response_class=HTMLResponse)
async def shipping(request: Request, db: DB, user: Manager) -> Response:
    return await _page(request, db, user, "shipping", await load(db, Shipping))


@router.post("/shipping")
async def save_shipping(request: Request, db: DB, user: Manager) -> Response:
    f = await _form(request)
    try:
        new = Shipping(
            service=f.get("service", ""),
            zones={
                z: Zone.model_validate({"price_per_kg": f.get(f"price_{z}"), "days": f.get(f"days_{z}", "")})
                for z in ZONES
            },
            free_min_spend=int(f.get("free_min_spend") or 0),
            free_max_subsidy=int(f.get("free_max_subsidy") or 0),
        )
    except ValidationError as e:
        return await _page(request, db, user, "shipping", await load(db, Shipping), _message(e))
    except ValueError:
        return await _page(request, db, user, "shipping", await load(db, Shipping), "Isi angka bulat tanpa titik.")
    await _store(request, db, user, new)
    return go("/admin/shipping?saved")


async def _refused(request: Request, db: DB, user: Admin, message: str) -> Response:
    return await _page(request, db, user, "shipping", await load(db, Shipping), message)


PROBLEMS = {
    "key": "RajaOngkir menolak API key ini. Pakai key jenis Shipping Cost dari dashboard Komerce.",
    "quota": "Kuota permintaan RajaOngkir hari ini sudah habis.",
    "down": "RajaOngkir tidak menjawab. Coba beberapa menit lagi.",
}


@router.post("/courier")
async def save_courier(request: Request, db: DB, user: Owner) -> Response:
    """The key is tested against the API before it is kept, and never sent back to the browser."""
    form = await request.form()
    old = await load(db, Courier)
    key = str(form.get("api_key", "")).strip()[:200]
    picked = [str(c) for c in form.getlist("couriers")]
    origin = str(form.get("origin_id", ""))
    new = old.model_copy(update={"enabled": "enabled" in form, "couriers": Courier(couriers=picked).couriers})
    if key:
        try:
            await rajaongkir.search(key, "jakarta", 1)
        except CourierError as e:
            if e.reason != "empty":
                return await _refused(request, db, user, PROBLEMS[e.reason])
        new.api_key_enc, new.api_key_hint = encrypt(key), key[-4:]
    if origin.isdigit() and int(origin) != old.origin_id:
        place = await db.get(Place, int(origin))
        if place is None:
            return await _refused(request, db, user, "Pilih alamat asal dari hasil pencarian.")
        new.origin_id, new.origin_label = place.id, place.label
    if new.enabled and not new.ready:
        return await _refused(
            request, db, user, "Isi API key, alamat asal, dan minimal satu kurir sebelum menyalakannya."
        )
    await save(db, new)
    before, after = old.model_dump(exclude={"api_key_enc"}), new.model_dump(exclude={"api_key_enc"})
    record(db, user, client_ip(request), "settings.courier", "settings", "courier", before, after)
    await db.commit()
    return go("/admin/shipping?saved")


@router.get("/courier/places", response_class=HTMLResponse)
async def origin_places(request: Request, db: DB, user: Manager, cari: str = "") -> Response:
    problem, found = "", []
    if not (await load(db, Courier)).api_key_enc:
        problem = "Simpan API key dulu, lalu cari alamat asalnya."
    else:
        try:
            found = await find_places(db, cari)
        except CourierError as e:
            problem = PROBLEMS.get(e.reason, "")
    return await render(request, db, "admin/_places.html", user=user, places=found, problem=problem, q=cari.strip())


@router.post("/courier/try", response_class=HTMLResponse)
async def try_courier(
    request: Request, db: DB, user: Manager, place: Annotated[int, Form()], grams: Annotated[int, Form(ge=1, le=50000)]
) -> Response:
    """The same call the checkout makes, so what shows here is what buyers get."""
    target = await db.get(Place, place)
    rates = await options(db, province_name(target.province) if target else "", place, grams)
    return await render(request, db, "admin/_rates.html", user=user, rates=rates, target=target)


@router.get("/pages", response_class=HTMLResponse)
async def pages(request: Request, db: DB, user: Manager) -> Response:
    return await _page(request, db, user, "pages", await load(db, Pages))


@router.post("/pages")
async def save_pages(request: Request, db: DB, user: Manager) -> Response:
    f = await _form(request)
    try:
        new = Pages(**{p: Page(id=f.get(f"{p}_id", ""), en=f.get(f"{p}_en", "")) for p in PAGES})
    except ValidationError as e:
        return await _page(request, db, user, "pages", await load(db, Pages), _message(e))
    await _store(request, db, user, new)
    return go("/admin/pages?saved")


@router.get("/audit", response_class=HTMLResponse)
async def audit(request: Request, db: DB, user: Owner) -> Response:
    rows = list(await db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(200)))
    return await render(request, db, "admin/audit.html", user=user, rows=rows)

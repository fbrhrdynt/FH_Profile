from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, ValidationError
from sqlalchemy import select

from app.core.ratelimit import client_ip
from app.db import DB
from app.modules.audit.models import AuditLog
from app.modules.audit.service import record
from app.modules.settings.schemas import PAGES, PRESETS, ZONES, Page, Pages, Shipping, Store, Theme, Zone
from app.modules.settings.service import GROUPS, load, save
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
        saved="saved" in request.query_params, presets=PRESETS, zones=ZONES, pages=PAGES,
    )  # fmt: skip


@router.get("/appearance", response_class=HTMLResponse)
async def appearance(request: Request, db: DB, user: Manager) -> Response:
    return await _page(request, db, user, "appearance", await load(db, Theme))


@router.post("/appearance")
async def save_appearance(request: Request, db: DB, user: Manager) -> Response:
    f = await _form(request)
    try:
        if f.pop("reset", ""):
            new = Theme()
        else:
            new = Theme.model_validate(f)
    except ValidationError as e:
        return await _page(request, db, user, "appearance", await load(db, Theme), _message(e))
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

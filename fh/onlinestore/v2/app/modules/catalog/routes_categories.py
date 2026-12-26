import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import func, select

from app.core.ratelimit import client_ip
from app.db import DB
from app.modules.audit.service import record
from app.modules.catalog import service as catalog
from app.modules.catalog.models import Category, CategoryTranslation, Product
from app.modules.catalog.routes_admin import slugify
from app.web import Admin, Manager, check_csrf, go, render

router = APIRouter(prefix="/admin/categories", dependencies=[Depends(check_csrf)])


async def _page(request: Request, db: DB, user: Admin, error: str = "") -> Response:
    used = {c: n for c, n in await db.execute(select(Product.category_id, func.count()).group_by(Product.category_id))}
    return await render(
        request, db, "admin/categories.html", http_status=422 if error else 200, user=user, error=error,
        cats=await catalog.categories(db), used=used, saved="saved" in request.query_params,
    )  # fmt: skip


@router.get("", response_class=HTMLResponse)
async def index(request: Request, db: DB, user: Manager) -> Response:
    return await _page(request, db, user)


@router.post("")
async def create(
    request: Request, db: DB, user: Manager, name_id: Annotated[str, Form()] = "", name_en: Annotated[str, Form()] = ""
) -> Response:
    slug = slugify(name_id)
    if not slug or await db.scalar(select(Category.id).where(Category.slug == slug)):
        return await _page(request, db, user, "Nama kategori kosong atau sudah ada.")
    last = await db.scalar(select(func.max(Category.position)))
    c = Category(slug=slug, position=(last if last is not None else -1) + 1)
    names = {"id": name_id.strip()[:60], "en": name_en.strip()[:60] or name_id.strip()[:60]}
    c.names = [CategoryTranslation(locale=k, name=v) for k, v in names.items()]
    db.add(c)
    record(db, user, client_ip(request), "category.create", "category", slug)
    await db.commit()
    return go("/admin/categories?saved")


@router.post("/{category_id}")
async def change(
    request: Request,
    db: DB,
    user: Manager,
    category_id: uuid.UUID,
    action: Annotated[str, Form()] = "rename",
    name_id: Annotated[str, Form()] = "",
    name_en: Annotated[str, Form()] = "",
) -> Response:
    every = await catalog.categories(db)
    c = next((x for x in every if x.id == category_id), None)
    if c is None:
        raise HTTPException(404)
    at = every.index(c)
    if action == "delete":
        if await db.scalar(select(Product.id).where(Product.category_id == c.id).limit(1)):
            return await _page(request, db, user, "Kategori ini masih berisi produk. Pindahkan produknya dulu.")
        await db.delete(c)
    elif action in ("up", "down"):
        to = at + (1 if action == "down" else -1)
        if 0 <= to < len(every):
            every[at], every[to] = every[to], every[at]
        for i, x in enumerate(every):
            x.position = i
    elif not name_id.strip():
        return await _page(request, db, user, "Nama kategori wajib diisi.")
    else:
        # The slug stays, so links in running ads keep working.
        for t in c.names:
            t.name = (name_id if t.locale == "id" else name_en or name_id).strip()[:60]
    record(db, user, client_ip(request), f"category.{action}", "category", c.slug)
    await db.commit()
    return go("/admin/categories?saved")

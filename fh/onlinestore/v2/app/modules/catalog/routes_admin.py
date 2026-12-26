import re
import unicodedata
import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from app.core.errors import ShopError
from app.core.i18n import ZONE
from app.core.ratelimit import client_ip
from app.db import DB, now
from app.modules.audit.service import record
from app.modules.catalog import service as catalog
from app.modules.catalog.models import Category, Media, Product, ProductLink, ProductTranslation, StockMovement, Variant
from app.modules.media import service as media
from app.modules.settings.schemas import HEX
from app.web import Admin, Manager, check_csrf, go, in_place, render, trigger, undo

router = APIRouter(prefix="/admin/products", dependencies=[Depends(check_csrf)])
TEXT_FIELDS = ("name", "description", "material", "care")


def slugify(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:60]


def moment(value: str) -> datetime | None:
    return datetime.fromisoformat(value).replace(tzinfo=ZONE) if value else None


def number(value: object, name: str, low: int = 0, high: int = 1_000_000_000) -> int:
    digits = str(value or "").replace(".", "").replace("Rp", "").strip()
    if not digits.isdigit() or not low <= int(digits) <= high:
        raise ShopError(f"{name} harus berupa angka bulat, minimal {low}.")
    return int(digits)


async def _product(db: DB, product_id: uuid.UUID) -> Product:
    p = await db.get(Product, product_id, populate_existing=True)
    if p is None:
        raise HTTPException(404)
    return p


@router.get("", response_class=HTMLResponse)
async def index(request: Request, db: DB, user: Admin) -> Response:
    rows = list(await db.scalars(select(Product).order_by(Product.status, Product.position, Product.created_at)))
    cats = await catalog.categories(db)
    return await render(request, db, "admin/products.html", user=user, products=rows, cats=cats, error="")


@router.post("")
async def create(
    request: Request, db: DB, user: Manager, name: Annotated[str, Form()], category: Annotated[uuid.UUID, Form()]
) -> Response:
    slug = slugify(name)
    if not slug or await db.get(Category, category) is None:
        raise HTTPException(400)
    if await db.scalar(select(Product.id).where(Product.slug == slug)):
        slug = f"{slug}-{uuid.uuid4().hex[:4]}"
    p = Product(slug=slug, category_id=category, status="draft")
    p.texts = [ProductTranslation(locale="id", name=name.strip()[:120])]
    db.add(p)
    await db.flush()
    record(db, user, client_ip(request), "product.create", "product", slug)
    await db.commit()
    return go(f"/admin/products/{p.id}")


async def _edit(request: Request, db: DB, user: Admin, product_id: uuid.UUID, error: str = "") -> Response:
    p = await _product(db, product_id)
    moves = await db.execute(
        select(StockMovement, Variant)
        .join(Variant, Variant.id == StockMovement.variant_id)
        .where(Variant.product_id == p.id)
        .order_by(StockMovement.created_at.desc())
        .limit(20)
    )
    linked = set(await db.scalars(select(ProductLink.related_id).where(ProductLink.product_id == p.id)))
    others = list(await db.scalars(select(Product).where(Product.id != p.id).order_by(Product.position)))
    return await render(
        request, db, "admin/product.html", http_status=422 if error else 200, user=user,
        product=p, cats=await catalog.categories(db), error=error, moves=list(moves), linked=linked, others=others,
        saved="saved" in request.query_params,
    )  # fmt: skip


@router.get("/{product_id}", response_class=HTMLResponse)
async def edit(request: Request, db: DB, user: Admin, product_id: uuid.UUID) -> Response:
    return await _edit(request, db, user, product_id)


@router.post("/{product_id}")
async def save(request: Request, db: DB, user: Manager, product_id: uuid.UUID) -> Response:
    p = await _product(db, product_id)
    form = await request.form()
    try:
        status = str(form.get("status"))
        if status not in ("draft", "active", "archived"):
            raise ShopError("Status tidak dikenal.")
        if status == "active" and not p.variants:
            raise ShopError("Tambahkan minimal satu varian sebelum produk ditayangkan.")
        category = await db.get(Category, uuid.UUID(str(form.get("category"))))
        if category is None:
            raise ShopError("Pilih kategori.")
        before = {"status": p.status, "name": p.text("name", "id")}
        p.status, p.category = status, category
        p.featured = "featured" in form
        for locale in ("id", "en"):
            t = next((t for t in p.texts if t.locale == locale), None)
            values = {f: str(form.get(f"{f}_{locale}", "")).strip()[:4000] for f in TEXT_FIELDS}
            if locale == "id" and not values["name"]:
                raise ShopError("Nama produk wajib diisi.")
            if t is None and any(values.values()):
                p.texts.append(t := ProductTranslation(locale=locale, name=""))
            if t:
                for field, text in values.items():
                    setattr(t, field, text)
        for v in p.variants:
            k = str(v.id)
            if f"price_{k}" not in form:
                continue
            v.price = number(form.get(f"price_{k}"), f"Harga {v.sku}", 1)
            if v.sale_price is not None and v.sale_price >= v.price:
                v.sale_price = v.sale_starts_at = v.sale_ends_at = None  # the promo no longer lowers anything
            compare = form.get(f"compare_{k}")
            v.compare_at_price = number(compare, f"Harga coret {v.sku}", v.price + 1) if compare else None
            v.weight_gram = number(form.get(f"weight_{k}"), f"Berat {v.sku}", 1, 50_000)
            v.measurements = {
                **v.measurements,
                "width": number(form.get(f"width_{k}"), f"Lebar {v.sku}", 0, 300),
                "length": number(form.get(f"length_{k}"), f"Panjang {v.sku}", 0, 300),
            }
        after = {"status": p.status, "name": p.text("name", "id")}
        record(db, user, client_ip(request), "product.update", "product", p.slug, before, after)
        await db.commit()
    except (ShopError, ValueError) as e:
        return await _failed(request, db, user, product_id, e)
    return go(f"/admin/products/{product_id}?saved")


async def _failed(request: Request, db: DB, user: Admin, product_id: uuid.UUID, e: Exception) -> Response:
    message = e.message if isinstance(e, ShopError) else "Isian belum lengkap."
    return await _edit(request, db, await undo(db, user), product_id, message)


@router.post("/{product_id}/variants")
async def add_variant(request: Request, db: DB, user: Manager, product_id: uuid.UUID) -> Response:
    p = await _product(db, product_id)
    form = await request.form()
    try:
        color, size = str(form.get("color_id", "")).strip()[:40], str(form.get("size", "")).strip()[:20]
        hexa = str(form.get("hex", ""))
        if not color or not size or not HEX.match(hexa):
            raise ShopError("Isi warna dan ukuran varian.")
        stock = number(form.get("stock"), "Stok", 0, 100_000)
        v = Variant(
            product_id=p.id, position=len(p.variants), size=size, color_key=slugify(color), color_hex=hexa,
            color_name={"id": color, "en": str(form.get("color_en", "")).strip()[:40] or color},
            sku=f"{p.slug}-{slugify(color)}-{slugify(size)}".upper()[:80],
            price=number(form.get("price"), "Harga", 1), weight_gram=number(form.get("weight"), "Berat", 1, 50_000),
            stock_on_hand=stock, measurements={"width": 0, "length": 0, "label": "chest"},
        )  # fmt: skip
        db.add(v)
        await db.flush()
        if stock:
            db.add(StockMovement(variant_id=v.id, delta=stock, reason="Stok awal", actor_id=user.id))
        record(db, user, client_ip(request), "variant.create", "variant", v.sku)
        await db.commit()
    except IntegrityError:
        return await _failed(request, db, user, product_id, ShopError("Varian warna dan ukuran itu sudah ada."))
    except ShopError as e:
        return await _failed(request, db, user, product_id, e)
    return go(f"/admin/products/{product_id}?saved")


@router.post("/{product_id}/stock")
async def adjust_stock(request: Request, db: DB, user: Admin, product_id: uuid.UUID) -> Response:
    """The form sends the count it was shown and the new one. Only the difference is applied,
    so a sale in between is not undone."""
    form = await request.form()
    q = select(Variant).where(Variant.product_id == product_id).order_by(Variant.id).with_for_update()
    variants = list(await db.scalars(q))
    if not variants:
        raise HTTPException(404)
    changed = 0
    try:
        reason = str(form.get("reason", "")).strip()[:120]
        if not reason:
            raise ShopError("Pilih alasan perubahan stok.")
        for v in variants:
            if f"stock_{v.id}" not in form:
                continue
            new = number(form.get(f"stock_{v.id}"), f"Stok {v.sku}", 0, 100_000)
            delta = new - number(form.get(f"was_{v.id}"), f"Stok {v.sku}", 0, 100_000)
            if not delta:
                continue
            if v.stock_on_hand + delta < v.stock_reserved:
                raise ShopError(
                    f"Stok {v.color('id')} {v.size} tidak bisa di bawah {v.stock_reserved}, sudah dipesan pembeli."
                )
            v.stock_on_hand += delta
            db.add(StockMovement(variant_id=v.id, delta=delta, reason=reason, actor_id=user.id))
            after = {"delta": delta, "reason": reason}
            record(db, user, client_ip(request), "stock.adjust", "variant", v.sku, None, after)
            changed += 1
        await db.commit()
    except ShopError as e:
        if in_place(request):
            await db.rollback()
            return trigger(Response(status_code=204), toast=e.message)
        return await _failed(request, db, user, product_id, e)
    if in_place(request):
        return trigger(
            Response(status_code=204), **{"stock-changed": True, "toast": f"Stok {changed} varian diperbarui"}
        )
    return go(f"/admin/products/{product_id}?saved")


@router.post("/{product_id}/promo")
async def promo(
    request: Request,
    db: DB,
    user: Manager,
    product_id: uuid.UUID,
    percent: Annotated[str, Form()] = "",
    starts_at: Annotated[str, Form()] = "",
    ends_at: Annotated[str, Form()] = "",
) -> Response:
    """One percentage for every variant, rounded down to a hundred rupiah. Empty turns the promo off."""
    p = await _product(db, product_id)
    try:
        cut = number(percent, "Potongan", 1, 90) if percent.strip() else 0
        starts, ends = moment(starts_at), moment(ends_at)
        if cut and ends and (ends <= now() or (starts and ends <= starts)):
            raise ShopError("Waktu berakhir promo harus sesudah waktu mulai dan belum lewat.")
        for v in p.variants:
            sale = v.price * (100 - cut) // 100 // 100 * 100 if cut else 0
            if cut and not 0 < sale < v.price:
                raise ShopError(f"Harga {v.sku} terlalu kecil untuk promo ini.")
            v.sale_price, v.sale_starts_at, v.sale_ends_at = (sale, starts, ends) if cut else (None, None, None)
        record(db, user, client_ip(request), "product.promo", "product", p.slug, None, {"percent": cut})
        await db.commit()
    except (ShopError, ValueError) as e:
        return await _failed(request, db, user, product_id, e)
    return go(f"/admin/products/{product_id}?saved")


@router.post("/{product_id}/related")
async def set_related(request: Request, db: DB, user: Manager, product_id: uuid.UUID) -> Response:
    p = await _product(db, product_id)
    picked = [str(x) for x in (await request.form()).getlist("related")][:4]
    known = {str(i): i for i in await db.scalars(select(Product.id).where(Product.id != p.id))}
    await db.execute(delete(ProductLink).where(ProductLink.product_id == p.id))
    links = [ProductLink(product_id=p.id, related_id=known[x], position=n) for n, x in enumerate(picked) if x in known]
    db.add_all(links)
    record(db, user, client_ip(request), "product.related", "product", p.slug, None, {"count": len(links)})
    await db.commit()
    return go(f"/admin/products/{product_id}?saved")


@router.post("/{product_id}/status")
async def set_status(
    request: Request, db: DB, user: Manager, product_id: uuid.UUID, live: Annotated[bool, Form()] = False
) -> Response:
    p = await _product(db, product_id)
    if live and not p.variants:
        return trigger(Response(status_code=204), toast="Tambahkan varian dulu sebelum produk ditayangkan.")
    before, p.status = p.status, "active" if live else "draft"
    record(db, user, client_ip(request), "product.update", "product", p.slug, {"status": before}, {"status": p.status})
    await db.commit()
    name = p.text("name", "id")
    return trigger(Response(status_code=204), toast=f"{name} {'tayang di toko' if live else 'disembunyikan'}")


@router.post("/{product_id}/media/order")
async def order_media(
    request: Request, db: DB, user: Manager, product_id: uuid.UUID, ids: Annotated[str, Form()] = ""
) -> Response:
    p = await _product(db, product_id)
    wanted = {key: i for i, key in enumerate(ids.split(","))}
    for m in p.media:
        if str(m.id) in wanted:
            m.position = wanted[str(m.id)]
    record(db, user, client_ip(request), "media.order", "product", p.slug)
    await db.commit()
    return trigger(Response(status_code=204), toast="Urutan foto tersimpan")


@router.post("/{product_id}/media")
async def upload(
    request: Request,
    db: DB,
    user: Manager,
    product_id: uuid.UUID,
    file: UploadFile,
    kind: Annotated[str, Form()],
    color: Annotated[str, Form()] = "",
    position: Annotated[int | None, Form(ge=0, le=999)] = None,
) -> Response:
    """One file per request, so a dropped connection only costs that file."""
    p = await _product(db, product_id)
    data = await file.read(media.MAX_IMAGE + 1)
    try:
        if kind == "image":
            path, w, h = media.save_image(data)
        elif kind == "spin_frame":
            path, w, h = media.save_frame(data)
        elif kind == "model_glb":
            path, w, h = media.save_model(data), 0, 0
        else:
            raise HTTPException(400)
    except ShopError as e:
        return Response(e.message, 422, media_type="text/plain")
    key = color if any(v.color_key == color for v in p.variants) else None
    last = await db.scalar(select(func.max(Media.position)).where(Media.product_id == p.id, Media.kind == kind))
    db.add(
        Media(
            product_id=p.id, color_key=key, kind=kind, path=path, width=w, height=h,
            position=position if position is not None else (last if last is not None else -1) + 1,
        )
    )  # fmt: skip
    record(db, user, client_ip(request), "media.upload", "product", p.slug, None, {"kind": kind})
    await db.commit()
    return Response(status_code=204)


@router.post("/{product_id}/media/{media_id}/delete")
async def delete_media(request: Request, db: DB, user: Manager, product_id: uuid.UUID, media_id: uuid.UUID) -> Response:
    m = await db.get(Media, media_id)
    if m is None or m.product_id != product_id:
        raise HTTPException(404)
    path = m.path
    await db.delete(m)
    record(db, user, client_ip(request), "media.delete", "product", product_id, {"path": path})
    await db.commit()
    if not await db.scalar(select(Media.id).where(Media.path == path).limit(1)):
        media.remove(path)
    return go(f"/admin/products/{product_id}?saved")

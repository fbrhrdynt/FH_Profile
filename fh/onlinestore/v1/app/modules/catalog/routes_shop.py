import json
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse

from app.core.i18n import Gettext, translator
from app.core.money import rupiah
from app.db import DB
from app.modules.catalog import service as catalog
from app.modules.catalog.models import Product
from app.modules.settings.schemas import PAGES, Pages, Payments, Shipping
from app.modules.settings.service import load
from app.modules.shipping.service import PROVINCES
from app.web import WIDTHS, Locale, render, templates, url

router = APIRouter()
PAGE_TITLES = {
    "pengiriman": "Pengiriman",
    "retur": "Retur & refund",
    "syarat": "Syarat & ketentuan",
    "privasi": "Privasi",
}
ZONE_NAMES = {
    "jawa": "Jawa",
    "sumatera": "Sumatera",
    "bali-nusra": "Bali & Nusa Tenggara",
    "kalimantan": "Kalimantan",
    "sulawesi": "Sulawesi",
    "maluku-papua": "Maluku & Papua",
}
templates.globals.update(PAGE_TITLES=PAGE_TITLES, ZONE_NAMES=ZONE_NAMES)


def product_data(p: Product, locale: str, _: Gettext) -> dict[str, Any]:
    """Everything the variant picker and the viewer need, per colour."""
    colors: dict[str, Any] = {}
    for c in catalog.colors(p, locale):
        model = catalog.model(p, c.key)
        colors[c.key] = {
            "name": c.name,
            "backdrop": templates.globals["backdrop"](c.hex),  # type: ignore[operator]
            "photos": [
                {
                    "src": url(f"/{m.path}-800.webp"),
                    "srcset": ", ".join(f"{url(f'/{m.path}-{w}.webp')} {w}w" for w in WIDTHS),
                    "thumb": url(f"/{m.path}-400.webp"),
                    "alt": m.alt.get(locale) or m.alt.get("id") or p.text("name", locale),
                }
                for m in catalog.photos(p, c.key)
            ],
            "frames": [url(f"/{m.path}") for m in catalog.frames(p, c.key)],
            "model": {"src": url(f"/{model.path}"), "look": model.look or {}} if model else None,
            "sizes": {
                v.size: {
                    "id": str(v.id),
                    "price": rupiah(v.price),
                    "compare": rupiah(v.compare_at_price) if v.compare_at_price else "",
                    "left": v.available,
                    "width": v.measurements.get("width"),
                    "length": v.measurements.get("length"),
                }
                for v in p.variants
                if v.color_key == c.key
            },
        }
    return {"colors": colors, "soldOut": _("Habis"), "add": _("Tambah ke keranjang")}


@router.get("/{locale}/", response_class=HTMLResponse)
async def home(request: Request, db: DB, locale: Locale) -> HTMLResponse:
    hero = await catalog.featured(db)
    products = await catalog.search(db)
    hero = hero if hero and catalog.cover(hero) else None  # a product without a photo cannot lead the page
    data = product_data(hero, locale, translator(locale)) if hero else None
    return await render(request, db, "shop/home.html", locale, hero=hero, products=products, data=data)


@router.get("/{locale}/c/{slug}", response_class=HTMLResponse)
@router.get("/{locale}/search", response_class=HTMLResponse)
async def listing(
    request: Request,
    db: DB,
    locale: Locale,
    slug: str = "",
    q: str = "",
    ukuran: str = "",
    maks: str = "",
    urut: str = "baru",
) -> HTMLResponse:
    category = next((c for c in await catalog.categories(db) if c.slug == slug), None)
    if slug and category is None:
        raise HTTPException(404)
    limit = int(maks) if maks.isdigit() and len(maks) < 10 else 0
    urut = urut if urut in catalog.SORTS else "baru"
    found = await catalog.search(db, slug, q[:80], ukuran, limit, urut)
    return await render(
        request, db, "shop/listing.html", locale,
        category=category, products=found, sizes=await catalog.sizes(db),
        q=q[:80], ukuran=ukuran, maks=limit, urut=urut,
    )  # fmt: skip


@router.get("/{locale}/p/{slug}", response_class=HTMLResponse)
async def product(request: Request, db: DB, locale: Locale, slug: str, warna: str = "") -> HTMLResponse:
    p = await catalog.by_slug(db, slug)
    if p is None or not p.variants:
        raise HTTPException(404)
    data = product_data(p, locale, translator(locale))
    color = warna if warna in data["colors"] else p.variants[0].color_key
    others = [x for x in await catalog.search(db) if x.id != p.id][:4]
    ld = {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": p.text("name", locale),
        "description": p.text("description", locale),
        "offers": {
            "@type": "AggregateOffer",
            "priceCurrency": "IDR",
            "lowPrice": catalog.price_from(p),
            "highPrice": max(v.price for v in p.variants),
            "availability": f"https://schema.org/{'InStock' if any(v.available for v in p.variants) else 'OutOfStock'}",
        },
    }
    return await render(
        request, db, "shop/product.html", locale,
        product=p, data=data, color=color, others=others, shipping=await load(db, Shipping), provinces=PROVINCES,
        payments=await load(db, Payments), ld=json.dumps(ld).replace("<", "\\u003c"),
    )  # fmt: skip


@router.get("/{locale}/pages/{slug}", response_class=HTMLResponse)
async def page(request: Request, db: DB, locale: Locale, slug: str) -> HTMLResponse:
    if slug not in PAGES:
        raise HTTPException(404)
    content = getattr(await load(db, Pages), slug)
    body = getattr(content, locale) or content.id
    return await render(request, db, "shop/page.html", locale, slug=slug, body=body)

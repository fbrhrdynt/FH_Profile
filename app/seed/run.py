"""The sample catalog: stock photographs of real clothes (see PHOTOS.md)."""

import json
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog.models import (
    Category,
    CategoryTranslation,
    Media,
    Product,
    ProductLink,
    ProductTranslation,
    Variant,
)
from app.modules.catalog.routes_admin import slugify
from app.modules.media.service import save_image
from app.modules.payments.models import BankAccount
from app.modules.settings.schemas import Pages
from app.modules.settings.service import save
from app.modules.vouchers.models import Voucher

HERE = Path(__file__).parent
SHOTS = {"main": {"id": "", "en": ""}, "detail": {"id": ", dari dekat", "en": ", close up"}}


async def seed(db: AsyncSession) -> str:
    if await db.scalar(select(Product.id).limit(1)):
        return "Katalog sudah berisi produk, tidak ada yang diubah."
    data = json.loads((HERE / "catalog.json").read_text())
    cats = {}
    for i, c in enumerate(data["categories"]):
        names = [CategoryTranslation(locale=lang, name=c[lang]) for lang in ("id", "en")]
        cats[c["slug"]] = Category(slug=c["slug"], position=i, names=names)
    db.add_all(cats.values())
    await db.flush()
    made: dict[str, uuid.UUID] = {}
    for i, d in enumerate(data["products"]):
        c = d["color"]
        p = Product(
            slug=d["slug"], status="active", category_id=cats[d["category"]].id, position=i,
            featured=d.get("featured", False),
            texts=[ProductTranslation(locale=lang, **d[lang]) for lang in ("id", "en")], variants=[], media=[],
        )  # fmt: skip
        for n, (size, (width, length)) in enumerate(d["sizes"].items()):
            p.variants.append(
                Variant(
                    position=n, sku=f"{d['slug']}-{size}".upper().replace(" ", "-"), size=size,
                    color_key=slugify(c["id"]), color_name={"id": c["id"], "en": c["en"]}, color_hex=c["hex"],
                    price=d["price"],
                    weight_gram=d["weight"], stock_on_hand=0 if (i * 3 + n) % 11 == 5 else 5 + (i + n) * 4 % 13,
                    measurements={"width": width, "length": length, "label": d["width_label"]},
                )
            )  # fmt: skip
        key = slugify(c["id"])
        for k, (shot, note) in enumerate(SHOTS.items()):
            path, w, h = save_image((HERE / "photos" / f"{d['photo']}--{shot}.webp").read_bytes())
            alt = {lang: d[lang]["name"] + note[lang] for lang in ("id", "en")}
            p.media.append(Media(color_key=key, kind="image", position=k, path=path, width=w, height=h, alt=alt))
        if "model" in d:
            name, look = d["model"]
            p.media.append(Media(color_key=key, kind="model_glb", path=f"static/models/{name}.glb", look=look))
        db.add(p)
        await db.flush()
        made[d["photo"]] = p.id
    for d in data["products"]:
        for k, other in enumerate(d["related"]):
            db.add(ProductLink(product_id=made[d["photo"]], related_id=made[other], position=k))
    db.add(BankAccount(bank_name="Bank Contoh", account_number="0000000000", holder_name="LABEL 01"))
    db.add_all(
        [
            Voucher(code="SELAMATDATANG", kind="percent", value=10, max_discount=50000, first_order_only=True),
            Voucher(code="ATASAN15", kind="percent", value=15, category_id=cats["atasan"].id),
            Voucher(code="ONGKIR20", kind="shipping", value=20000, min_spend=250000),
        ]
    )  # fmt: skip
    await save(db, Pages.model_validate(data["pages"]))
    await db.commit()
    return f"{len(data['products'])} produk contoh dibuat."

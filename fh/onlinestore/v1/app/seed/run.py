"""The sample catalog: six garments photographed from their 3D models."""

import json
import struct
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog.models import Category, CategoryTranslation, Media, Product, ProductTranslation, Variant
from app.modules.media.service import save_cutout, save_image
from app.modules.payments.models import BankAccount
from app.modules.settings.schemas import Pages
from app.modules.settings.service import save
from app.modules.vouchers.models import Voucher

HERE = Path(__file__).parent
SHOTS = {
    "front": {"id": "tampak depan", "en": "front"},
    "back": {"id": "tampak belakang", "en": "back"},
    "detail": {"id": "detail", "en": "detail"},
}


def model_height(name: str) -> int:
    data = (HERE.parent / "static/models" / f"{name}.glb").read_bytes()
    doc = json.loads(data[20 : 20 + struct.unpack("<I", data[12:16])[0]])
    a, node = doc["accessors"][0], doc["nodes"][0]
    return round((a["max"][1] - a["min"][1]) / 32767 * node["scale"][1])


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
    for i, d in enumerate(data["products"]):
        p = Product(
            slug=d["slug"], status="active", category_id=cats[d["category"]].id, position=i,
            featured=d.get("featured", False),
            texts=[ProductTranslation(locale=lang, **d[lang]) for lang in ("id", "en")], variants=[], media=[],
        )  # fmt: skip
        for c in d["colors"]:
            name = {"id": c["id"], "en": c["en"]}
            for size, (width, length) in d["sizes"].items():
                n = len(p.variants)
                p.variants.append(
                    Variant(
                        position=n, sku=f"{d['slug']}-{c['key']}-{size}".upper().replace(" ", "-"), size=size,
                        color_key=c["key"], color_name=name, price=d["price"],
                        color_hex=c.get("stripe", {}).get("color", c["hex"]),
                        weight_gram=d["weight"], stock_on_hand=0 if n % 7 == 3 else 6 + n * 5 % 11,
                        measurements={"width": width, "length": length, "label": d.get("width_label", "chest")},
                    )
                )  # fmt: skip
            for k, (shot, label) in enumerate(SHOTS.items()):
                photo = (HERE / "photos" / f"{d['slug']}--{c['key']}--{shot}.webp").read_bytes()
                path, w, h = save_image(photo)
                height = None
                if shot == "front":
                    save_cutout(path, photo)
                    height = model_height(d["model"])
                alt = {lang: f"{d[lang]['name']}, {name[lang].lower()}, {label[lang]}" for lang in ("id", "en")}
                p.media.append(
                    Media(
                        color_key=c["key"],
                        kind="image",
                        position=k,
                        path=path,
                        width=w,
                        height=h,
                        alt=alt,
                        cutout_cm=height,
                    )  # fmt: skip
                )
            look = {"color": c["hex"], "fabric": d["fabric"], **{k: c[k] for k in ("stripe", "button") if k in c}}
            path = f"static/models/{d['model']}.glb"
            p.media.append(Media(color_key=c["key"], kind="model_glb", path=path, look=look))
        db.add(p)
    db.add(BankAccount(bank_name="Bank Contoh", account_number="0000000000", holder_name="Toko Contoh"))
    db.add(Voucher(code="COBA10", kind="percent", value=10, max_discount=30000, min_spend=100000, used_count=0))
    await save(db, Pages.model_validate(data["pages"]))
    await db.commit()
    return f"{len(data['products'])} produk contoh dibuat."

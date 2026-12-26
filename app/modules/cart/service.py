import uuid
from dataclasses import dataclass, field
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ShopError
from app.core.security import new_token, token_hash
from app.db import now
from app.modules.cart.models import Cart, CartItem
from app.modules.catalog.models import Product, Variant

LIFETIME = timedelta(days=30)
MAX_QTY = 10


@dataclass
class Line:
    item: CartItem
    variant: Variant
    product: Product
    qty: int
    notice: str = ""
    params: dict[str, object] = field(default_factory=dict)

    @property
    def total(self) -> int:
        return self.variant.selling_price * self.qty


@dataclass
class View:
    lines: list[Line]

    @property
    def subtotal(self) -> int:
        return sum(x.total for x in self.lines)

    @property
    def by_category(self) -> list[tuple[uuid.UUID, int]]:
        return [(x.product.category_id, x.total) for x in self.lines]

    @property
    def count(self) -> int:
        return sum(x.qty for x in self.lines)

    @property
    def grams(self) -> int:
        return sum(x.variant.weight_gram * x.qty for x in self.lines)


async def get(db: AsyncSession, token: str | None) -> Cart | None:
    if not token:
        return None
    return await db.scalar(select(Cart).where(Cart.token_hash == token_hash(token), Cart.expires_at > now()))


async def view(db: AsyncSession, cart: Cart | None) -> View:
    """Current prices and stock. A line that no longer fits says so and counts what is available."""
    if cart is None or not cart.items:
        return View([])
    ids = {i.variant.product_id for i in cart.items}
    products = {p.id: p for p in await db.scalars(select(Product).where(Product.id.in_(ids)))}
    lines = []
    for item in cart.items:
        v, p = item.variant, products[item.variant.product_id]
        line = Line(item, v, p, item.qty)
        available = v.available if p.status == "active" else 0
        if available <= 0:
            line.qty, line.notice = 0, "Stoknya habis. Hapus untuk melanjutkan."
        elif available < item.qty:
            line.qty, line.notice, line.params = (
                available,
                "Stok tinggal %(count)s, jumlahnya disesuaikan.",
                {"count": available},
            )
        elif v.selling_price != item.price_seen:
            line.notice = "Harganya berubah sejak kamu memasukkannya."
        lines.append(line)
    return View(lines)


async def add(db: AsyncSession, token: str | None, variant_id: uuid.UUID, qty: int) -> str:
    """Returns the cart token, which is new when the visitor had no cart yet."""
    v = await db.get(Variant, variant_id)
    p = await db.get(Product, v.product_id) if v else None
    if v is None or p is None or p.status != "active":
        raise ShopError("Produk ini sudah tidak dijual.")
    cart = await get(db, token)
    if cart is None or token is None:
        token = new_token()
        cart = Cart(token_hash=token_hash(token), expires_at=now() + LIFETIME, items=[])
        db.add(cart)
        await db.flush()
    item = next((i for i in cart.items if i.variant_id == v.id), None)
    wanted = (item.qty if item else 0) + max(1, qty)
    if wanted > min(v.available, MAX_QTY):
        if v.available <= 0:
            raise ShopError("Ukuran %(size)s habis. Pilih ukuran lain.", size=v.size)
        raise ShopError("Paling banyak %(count)s untuk ukuran ini.", count=min(v.available, MAX_QTY))
    if item:
        item.qty, item.price_seen = wanted, v.selling_price
    else:
        cart.items.append(CartItem(variant_id=v.id, qty=wanted, price_seen=v.selling_price, variant=v))
    cart.expires_at = now() + LIFETIME
    await db.commit()
    return token


async def set_qty(db: AsyncSession, cart: Cart, item_id: uuid.UUID, qty: int) -> None:
    item = next((i for i in cart.items if i.id == item_id), None)
    if item is None:
        return
    if qty <= 0:
        cart.items.remove(item)
    else:
        item.qty = min(qty, MAX_QTY, max(1, item.variant.available))
        item.price_seen = item.variant.selling_price
    await db.commit()


async def clear(db: AsyncSession, cart: Cart) -> None:
    await db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))


async def add_again(db: AsyncSession, token: str | None, wanted: list[tuple[uuid.UUID, int]]) -> tuple[str | None, int]:
    """Puts a past order back in the cart. Lines that no longer fit are skipped and counted."""
    skipped = 0
    for variant_id, qty in wanted:
        try:
            token = await add(db, token, variant_id, qty)
        except ShopError:
            await db.rollback()
            skipped += 1
    return token, skipped

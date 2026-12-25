import re
import secrets
from dataclasses import dataclass, field
from datetime import timedelta

from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ShopError
from app.core.security import encrypt, new_token, token_hash
from app.db import now
from app.modules.cart import service as cart_service
from app.modules.cart.models import Cart
from app.modules.catalog.service import cover
from app.modules.orders.models import Order, OrderItem, Shipment, order_number
from app.modules.orders.service import lock_variants
from app.modules.payments.models import BankAccount, Payment
from app.modules.settings.schemas import Payments, Shipping, Store
from app.modules.settings.service import load
from app.modules.shipping.service import ZONE_OF, Rate, automatic_subsidy, quote
from app.modules.vouchers import service as vouchers
from app.modules.vouchers.models import Voucher, VoucherRedemption


class CheckoutForm(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: str = Field(max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    phone: str
    street: str = Field(min_length=8, max_length=300)
    district: str = Field(min_length=2, max_length=80)
    city: str = Field(min_length=2, max_length=80)
    province: str
    postal_code: str = Field(pattern=r"^\d{5}$")
    note: str = Field("", max_length=200)

    @field_validator("phone")
    @classmethod
    def normal_phone(cls, v: str) -> str:
        digits = re.sub(r"\D", "", v)
        if digits.startswith("0"):
            digits = "62" + digits[1:]
        if not re.fullmatch(r"628\d{7,11}", digits):
            raise ValueError("phone")
        return digits

    @field_validator("province")
    @classmethod
    def known_province(cls, v: str) -> str:
        if v not in ZONE_OF:
            raise ValueError("province")
        return v


FIELD_ERRORS = {
    "name": "Isi nama penerima.",
    "email": "Alamat email belum benar. Contoh: nama@email.com",
    "phone": "Nomor HP belum benar. Contoh: 0812 3456 7890",
    "street": "Isi nama jalan dan nomor rumah.",
    "district": "Isi kecamatan.",
    "city": "Isi kota atau kabupaten.",
    "province": "Pilih provinsi.",
    "postal_code": "Kode pos terdiri dari 5 angka.",
    "note": "Catatan paling panjang 200 huruf.",
}


def parse(data: dict[str, str]) -> tuple[CheckoutForm | None, dict[str, str]]:
    try:
        return CheckoutForm.model_validate({k: v.strip() for k, v in data.items()}), {}
    except ValidationError as e:
        return None, {str(x["loc"][0]): FIELD_ERRORS[str(x["loc"][0])] for x in e.errors()}


@dataclass
class Quote:
    subtotal: int = 0
    product_discount: int = 0
    shipping_cost: int = 0
    shipping_discount: int = 0
    rate: Rate | None = None
    vouchers: list[Voucher] = field(default_factory=list)

    @property
    def total(self) -> int:
        return self.subtotal - self.product_discount + self.shipping_cost - self.shipping_discount


async def price(
    db: AsyncSession, subtotal: int, grams: int, province: str, codes: list[str], email: str = "", lock: bool = False
) -> Quote:
    """One voucher for goods and one for shipping at most. Raises when a code does not apply."""
    shipping = await load(db, Shipping)
    q = Quote(subtotal=subtotal, rate=quote(shipping, province, grams))
    q.shipping_cost = q.rate.cost if q.rate else 0
    q.shipping_discount = automatic_subsidy(shipping, subtotal, q.shipping_cost)
    kinds = set()
    for code in sorted({c.strip().upper() for c in codes if c.strip()}):
        v = await vouchers.find(db, code, subtotal, email, lock)
        kind = "shipping" if v.kind == "shipping" else "goods"
        if kind in kinds:
            raise ShopError("Hanya satu voucher belanja dan satu voucher ongkir per pesanan.", "voucher")
        kinds.add(kind)
        q.vouchers.append(v)
        amount = vouchers.discount(v, subtotal, q.shipping_cost)
        if kind == "shipping":
            q.shipping_discount = max(q.shipping_discount, amount)
        else:
            q.product_discount = amount
    return q


async def place(
    db: AsyncSession,
    cart: Cart,
    form: CheckoutForm,
    codes: list[str],
    key: str,
    locale: str,
    utm: dict[str, dict[str, str]],
) -> tuple[Order, str]:
    """Creates the order and holds its stock in one transaction. The same key returns the same order."""
    token = new_token()
    settings, store = await load(db, Payments), await load(db, Store)
    if store.closed:
        raise ShopError("Toko sedang tutup sementara. Keranjangmu tetap tersimpan.")
    if not settings.transfer_enabled or not await db.scalar(select(BankAccount.id).where(BankAccount.is_active)):
        raise ShopError("Belum ada metode pembayaran yang aktif. Hubungi toko untuk memesan.")
    view = await cart_service.view(db, cart)
    if not view.lines:
        raise ShopError("Keranjang masih kosong.")
    stock = await lock_variants(db, [x.variant.id for x in view.lines])
    if await existing(db, key):
        raise DuplicateOrder  # a second click that waited for the lock above
    for x in view.lines:
        v = stock.get(x.variant.id)
        if v is None or x.product.status != "active" or v.available < x.item.qty:
            raise ShopError(
                "Stok %(name)s baru saja berubah. Periksa keranjangmu.", name=x.product.text("name", locale)
            )
    subtotal = sum(stock[x.variant.id].price * x.item.qty for x in view.lines)
    grams = sum(stock[x.variant.id].weight_gram * x.item.qty for x in view.lines)
    q = await price(db, subtotal, grams, form.province, codes, form.email, lock=True)
    if q.rate is None or q.total <= 0:
        raise ShopError("Ongkir ke alamat ini belum tersedia.", "province")
    fee = secrets.randbelow(999) + 1 if settings.unique_code else 0
    expires = now() + timedelta(hours=settings.transfer_hours)
    number = f"TO-{await db.scalar(order_number.next_value())}"
    order = Order(
        number=number,
        public_token_hash=token_hash(token),
        public_token_enc=encrypt(token),
        idempotency_key=key,
        locale=locale,
        contact={"name": form.name, "email": form.email.lower(), "phone": form.phone},
        address=form.model_dump(include={"street", "district", "city", "province", "postal_code", "note"}),
        subtotal=q.subtotal,
        product_discount=q.product_discount,
        shipping_cost=q.shipping_cost,
        shipping_discount=q.shipping_discount,
        fee_total=fee,
        grand_total=q.total + fee,
        utm=utm,
        expires_at=expires,
        payments=[],
    )
    db.add(order)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise DuplicateOrder from None
    for x in view.lines:
        v = stock[x.variant.id]
        v.stock_reserved += x.item.qty
        photo = cover(x.product, v.color_key)
        db.add(
            OrderItem(
                order_id=order.id,
                variant_id=v.id,
                name=x.product.text("name", locale),
                sku=v.sku,
                color=v.color(locale),
                size=v.size,
                image=photo.path if photo else "",
                price=v.price,
                qty=x.item.qty,
            )
        )
    for voucher in q.vouchers:
        voucher.used_count += 1
        db.add(
            VoucherRedemption(voucher_id=voucher.id, order_id=order.id, customer_key=vouchers.customer_key(form.email))
        )
    db.add(Shipment(order_id=order.id, courier="", service=q.rate.service, cost=q.shipping_cost))
    db.add(
        Payment(
            order_id=order.id,
            provider="manual",
            method="bank_transfer",
            provider_order_ref=f"{number}-1",
            amount=order.grand_total,
            expires_at=expires,
        )
    )
    await cart_service.clear(db, cart)
    await db.commit()
    return order, token


class DuplicateOrder(Exception):
    """The same checkout form was sent twice."""


async def existing(db: AsyncSession, key: str) -> Order | None:
    return await db.scalar(select(Order).where(Order.idempotency_key == key))

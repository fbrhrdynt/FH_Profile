"""Imports every model so relationships resolve and Alembic sees all tables."""

from app.core.ratelimit import RateLimit
from app.db import Base
from app.modules.audit.models import AuditLog
from app.modules.auth.models import AdminSession, AdminUser, AuthChallenge, Passkey, RecoveryCode
from app.modules.cart.models import Cart, CartItem
from app.modules.catalog.models import Category, CategoryTranslation, Media, Product, ProductTranslation, StockMovement
from app.modules.catalog.models import Variant as Variant
from app.modules.orders.models import Order, OrderItem, Shipment
from app.modules.payments.models import BankAccount, ManualProof, Payment
from app.modules.settings.models import Setting
from app.modules.vouchers.models import Voucher, VoucherRedemption

__all__ = [
    "AdminSession", "AdminUser", "AuditLog", "AuthChallenge", "Passkey", "BankAccount", "Base", "Cart",
    "CartItem", "Category",
    "CategoryTranslation", "ManualProof", "Media", "Order", "OrderItem", "Payment", "Product",
    "ProductTranslation", "RateLimit", "RecoveryCode", "Setting", "Shipment", "StockMovement", "Variant",
    "Voucher", "VoucherRedemption",
]  # fmt: skip

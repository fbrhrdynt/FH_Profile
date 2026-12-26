"""Request models for checkout (used by FastAPI from M3).

Unknown fields are refused, so a client cannot smuggle in prices or totals.
"""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

Trimmed = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class Strict(BaseModel):
    # Not ``strict=True``: FastAPI validates parsed JSON in Python mode, where
    # strict mode would refuse UUID strings.
    model_config = ConfigDict(extra="forbid")


class Address(Strict):
    recipient: Trimmed
    phone: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\+?[0-9]{8,15}$")]
    line1: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=200)]
    district: Trimmed
    city: Trimmed
    province: Trimmed
    postal_code: Annotated[str, StringConstraints(pattern=r"^[0-9]{5}$")]
    country: Literal["ID"] = "ID"


class CheckoutRequest(Strict):
    cart_id: UUID  # public cart id
    email: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            to_lower=True,
            max_length=254,
            pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$",
        ),
    ]
    shipping_address: Address
    shipping_method: Trimmed
    payment_method: Literal["qris", "bank_va", "ewallet", "card", "retail"]
    coupon_code: Annotated[str, StringConstraints(max_length=40)] | None = None
    locale: Literal["id", "en"] = "id"

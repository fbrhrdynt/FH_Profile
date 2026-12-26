from datetime import datetime
from typing import Any

from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Place(Base):
    """A destination the courier API returned. Orders copy the address from here, not from the browser."""

    __tablename__ = "places"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    label: Mapped[str]
    province: Mapped[str]
    city: Mapped[str]
    district: Mapped[str]
    subdistrict: Mapped[str]
    zip_code: Mapped[str]


class CourierCache(Base):
    __tablename__ = "courier_cache"

    key: Mapped[str] = mapped_column(primary_key=True)
    payload: Mapped[Any] = mapped_column(JSONB)
    expires_at: Mapped[datetime] = mapped_column(index=True)

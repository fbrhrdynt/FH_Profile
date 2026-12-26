from typing import Any

from sqlalchemy import UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Row


class Setting(Row):
    __tablename__ = "settings"
    __table_args__ = (UniqueConstraint("group", "key"),)

    group: Mapped[str]
    key: Mapped[str]
    value: Mapped[Any] = mapped_column(JSONB)

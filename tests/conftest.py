import os
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parents[1]


def _test_database() -> str:
    """TEST_DATABASE_URL, or the shop's own server with its separate *_test database."""
    if url := os.environ.get("TEST_DATABASE_URL"):
        return url
    line = next(x for x in (ROOT / ".env").read_text().splitlines() if x.startswith("DATABASE_URL="))
    return line.split("=", 1)[1] + "_test"


os.environ |= {
    "APP_ENV": "test",
    "BASE_URL": "http://test",
    "BASE_PATH": "",
    "PASSKEY_DOMAIN": "",
    "APP_SECRET_KEY": "test-secret",
    "APP_ENCRYPTION_KEY": Fernet.generate_key().decode(),
    "DATABASE_URL": _test_database(),
    "MEDIA_ROOT": "/tmp/onlinestore-v2-test",  # noqa: S108
}

import httpx  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import BankAccount, Base, Category, CategoryTranslation, Product, ProductTranslation, Variant  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
async def schema() -> AsyncIterator[None]:
    assert engine.url.database and engine.url.database.endswith("_test")
    async with engine.begin() as c:
        await c.run_sync(Base.metadata.drop_all)
        await c.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


@pytest.fixture(autouse=True)
async def clean(schema: None) -> None:
    async with engine.begin() as c:
        names = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
        await c.execute(text(f"truncate {names} cascade"))


@pytest.fixture
async def variant() -> Variant:
    async with SessionLocal() as db:
        cat = Category(slug="atasan", names=[CategoryTranslation(locale="id", name="Atasan")])
        db.add(cat)
        await db.flush()
        p = Product(slug="kemeja", status="active", category_id=cat.id, media=[])
        p.texts = [ProductTranslation(locale="id", name="Kemeja"), ProductTranslation(locale="en", name="Shirt")]
        v = Variant(
            sku="K-M", size="M", color_key="nila", color_name={"id": "Nila"}, color_hex="#34497F",
            price=100_000, weight_gram=1200, stock_on_hand=5, measurements={"width": 54, "length": 72},
        )  # fmt: skip
        p.variants = [v]
        db.add_all([p, BankAccount(bank_name="Bank Uji", account_number="12345678", holder_name="Uji")])
        await db.commit()
        return v


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c

"""RajaOngkir against a stand-in that answers in the documented shapes."""

import json
from collections.abc import Callable, Iterator
from urllib.parse import parse_qs

import httpx
import pytest

from app.core.errors import ShopError
from app.core.security import decrypt, encrypt, new_token
from app.db import SessionLocal
from app.models import Variant
from app.modules.cart import service as cart
from app.modules.checkout import service as checkout
from app.modules.orders.models import Order
from app.modules.settings.schemas import Courier
from app.modules.settings.service import load, save
from app.modules.shipping import rajaongkir
from app.modules.shipping import service as shipping
from tests.test_shop import ADDRESS, sign_in, token_in

KEY = "kunci-rahasia-1234"
PLACE = {
    "id": 4871, "label": "DAGO, COBLONG, BANDUNG, JAWA BARAT, 40135", "province_name": "JAWA BARAT",
    "city_name": "BANDUNG", "district_name": "COBLONG", "subdistrict_name": "DAGO", "zip_code": "40135",
}  # fmt: skip


def service(code: str, name: str, cost: int, etd: str = "2-3 day") -> dict[str, object]:
    return {"name": code.upper(), "code": code, "service": name, "description": name, "cost": cost, "etd": etd}


def event(text: str, date: str, city: str) -> dict[str, str]:
    return {"manifest_description": text, "manifest_date": date, "manifest_time": "09:00", "city_name": city}


class Api:
    def __init__(self) -> None:
        self.calls: list[httpx.Request] = []
        self.status = 200
        self.costs = [service("jne", "REG", 18000), service("jnt", "EZ", 16000, "3 day"), service("sicepat", "HALU", 0)]
        self.fail: Callable[[], None] | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        if self.fail:
            self.fail()
        if self.status != 200:
            meta = {"message": "error", "code": self.status, "status": "error"}
            return httpx.Response(self.status, json={"meta": meta, "data": None})
        data: object = [PLACE]
        if request.url.path.endswith("domestic-cost"):
            data = self.costs
        if request.url.path.endswith("waybill"):
            data = {
                "delivered": False,
                "summary": {"status": "ON PROCESS", "receiver_name": "SARI", "shipper_name": "TOKO"},
                "details": {"receiver_address1": "Jl. Rahasia 1"},
                "delivery_status": {"status": "ON PROCESS"},
                "manifest": [event("Diterima", "2026-12-26", "JAKARTA"), event("Transit", "2026-12-27", "BANDUNG")],
            }
        return httpx.Response(200, json={"meta": {"code": 200, "status": "success"}, "data": data})


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> Iterator[Api]:
    fake = Api()

    def client(key: str) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=rajaongkir.BASE, headers={"key": key}, transport=httpx.MockTransport(fake))

    monkeypatch.setattr(rajaongkir, "client", client)
    yield fake


async def connect() -> None:
    async with SessionLocal() as db:
        on = Courier(enabled=True, api_key_enc=encrypt(KEY), api_key_hint="1234", origin_id=1391, origin_label="TEBET")
        await save(db, on)
        await db.commit()


async def order(v: Variant, rate: str = "") -> Order:
    form, errors = checkout.parse(ADDRESS)
    assert form, errors
    async with SessionLocal() as db:
        c = await cart.get(db, await cart.add(db, None, v.id, 1))
        assert c
        placed, _ = await checkout.place(db, c, form, PLACE["id"], rate, [], new_token(), "id", {})  # type: ignore[arg-type]
        return placed


async def test_prices_come_from_the_couriers(api: Api, variant: Variant) -> None:
    await connect()
    async with SessionLocal() as db:
        rates = await shipping.options(db, "Jawa Barat", 4871, 1150)
        assert [(r.key, r.cost, r.days) for r in rates] == [("jnt:EZ", 16000, "3"), ("jne:REG", 18000, "2-3")]
        await shipping.options(db, "Jawa Barat", 4871, 1101)
    assert len(api.calls) == 1, "the same route and weight step is answered from the cache"
    sent = parse_qs(api.calls[0].content.decode())
    assert sent["origin"] == ["1391"] and sent["destination"] == ["4871"]
    assert sent["weight"] == ["1200"] and sent["courier"] == ["jne:jnt:sicepat"]
    assert api.calls[0].headers["key"] == KEY


async def test_the_chosen_service_is_charged(api: Api, variant: Variant) -> None:
    await connect()
    o = await order(variant, "jne:REG")
    async with SessionLocal() as db:
        fresh = await db.get_one(Order, o.id)
        assert fresh.shipping_cost == 18000
        assert (fresh.shipment.courier_code, fresh.shipment.service) == ("jne", "REG")


async def test_a_made_up_service_is_refused(api: Api, variant: Variant) -> None:
    await connect()
    with pytest.raises(ShopError):
        await order(variant, "jne:GRATIS")


def _timeout() -> None:
    raise httpx.ConnectTimeout("slow")


@pytest.mark.parametrize("trouble", [401, 429, 400, 500, "timeout"])
async def test_flat_rates_take_over_when_the_api_fails(api: Api, variant: Variant, trouble: int | str) -> None:
    await connect()
    if isinstance(trouble, int):
        api.status = trouble
    else:
        api.fail = _timeout
    o = await order(variant)
    assert o.shipping_cost == 30_000  # 1.2 kg in Java from the shop's own table


async def test_unknown_key_is_recognised(api: Api, monkeypatch: pytest.MonkeyPatch) -> None:
    """The live API's own answer to a wrong key, recorded on 2026-12-26."""
    recorded = {"meta": {"message": "Invalid Api key, key not found", "code": 400, "status": "failed"}, "data": None}
    transport = httpx.MockTransport(lambda _: httpx.Response(400, json=recorded))
    monkeypatch.setattr(
        rajaongkir, "client", lambda key: httpx.AsyncClient(base_url=rajaongkir.BASE, transport=transport)
    )
    with pytest.raises(rajaongkir.CourierError) as e:
        await rajaongkir.search("salah", "jakarta")
    assert e.value.reason == "key"


async def test_province_spelling() -> None:
    assert shipping.province_name("NUSA TENGGARA BARAT (NTB)") == "Nusa Tenggara Barat"
    assert shipping.province_name("NANGGROE ACEH DARUSSALAM (NAD)") == "Aceh"
    assert shipping.province_name("DKI JAKARTA") == "DKI Jakarta"
    assert shipping.province_name("ATLANTIS") == ""


async def test_address_is_taken_from_the_courier_not_the_browser(
    api: Api, client: httpx.AsyncClient, variant: Variant
) -> None:
    await connect()
    csrf = token_in((await client.get("/id/p/kemeja")).text)
    await client.post("/id/cart/add", data={"_csrf": csrf, "variant": str(variant.id)})
    assert 'data-place="4871"' in (await client.get("/id/places?cari=coblong")).text
    data = {"_csrf": csrf, "place": "4871", "rate": "jne:REG", **ADDRESS, "province": "Papua", "city": "Palsu"}
    quoted = await client.post("/id/checkout/quote", data=data, headers={"hx-request": "true"})
    assert "jne:REG" in quoted.text and "Rp18.000" in quoted.text
    r = await client.post("/id/checkout", data={**data, "idempotency_key": new_token(), "shipping_cost": "1"})
    assert r.status_code == 303, r.text
    page = (await client.get(r.headers["location"].replace("/pay/", "/order/"))).text
    assert "Bandung" in page and "40135" in page and "Palsu" not in page


async def test_tracking_hides_names_and_addresses(api: Api) -> None:
    await connect()
    async with SessionLocal() as db:
        found = await shipping.tracking(db, "jne", "JX1", "6281234567890")
        await shipping.tracking(db, "jne", "JX1", "6281234567890")
        assert await shipping.tracking(db, "sicepat", "S1", "628") is None, "this courier has no tracking"
    assert found and [e["text"] for e in found["events"]] == ["Transit", "Diterima"]
    assert "Rahasia" not in json.dumps(found) and "SARI" not in json.dumps(found)
    assert len(api.calls) == 1 and dict(api.calls[0].url.params)["last_phone_number"] == "67890"


async def test_key_is_checked_encrypted_and_never_shown(api: Api, client: httpx.AsyncClient) -> None:
    await sign_in(client, "owner")
    csrf = token_in((await client.get("/admin/shipping")).text)
    api.status = 401
    bad = await client.post("/admin/courier", data={"_csrf": csrf, "api_key": "salah"})
    assert bad.status_code == 422 and "menolak API key" in bad.text
    api.status = 200
    assert (await client.post("/admin/courier", data={"_csrf": csrf, "api_key": KEY})).status_code == 303
    await client.get("/admin/courier/places?cari=coblong")
    data = {"_csrf": csrf, "enabled": "true", "origin_id": "4871", "couriers": ["jne", "pos", "ngawur"]}
    assert (await client.post("/admin/courier", data=data)).status_code == 303
    async with SessionLocal() as db:
        kept = await load(db, Courier)
    assert kept.ready and kept.couriers == ["jne", "pos"] and decrypt(kept.api_key_enc) == KEY
    for path in ("/admin/shipping", "/admin/audit"):
        text = (await client.get(path)).text
        assert KEY not in text and kept.api_key_enc not in text
    assert "berakhiran 1234" in (await client.get("/admin/shipping")).text

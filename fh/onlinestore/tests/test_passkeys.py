"""Passkeys against a software authenticator that signs like a real one, or cheats on request."""

import hashlib
import json
import secrets
import struct
from typing import Any

import cbor2
import httpx
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from webauthn.helpers import bytes_to_base64url as b64

from app.db import SessionLocal
from app.modules.auth import service as auth
from tests.test_shop import make_admin, sign_in, token_in

ORIGIN = "http://test"


class Authenticator:
    def __init__(self) -> None:
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.id = secrets.token_bytes(32)
        self.count = 0

    def _data(self, verified: bool, attested: bytes = b"") -> bytes:
        self.count += 1
        flags = 0x01 | (0x04 if verified else 0) | (0x40 if attested else 0)
        return hashlib.sha256(b"test").digest() + struct.pack(">BI", flags, self.count) + attested

    def _client(self, kind: str, challenge: str, origin: str) -> bytes:
        return json.dumps({"type": kind, "challenge": challenge, "origin": origin, "crossOrigin": False}).encode()

    def create(self, asked: dict[str, Any]) -> dict[str, Any]:
        n = self.key.public_key().public_numbers()
        cose = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: n.x.to_bytes(32, "big"), -3: n.y.to_bytes(32, "big")})
        attested = b"\0" * 16 + struct.pack(">H", 32) + self.id + cose
        att = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": self._data(True, attested)})
        client = self._client("webauthn.create", asked["options"]["challenge"], ORIGIN)
        response = {"clientDataJSON": b64(client), "attestationObject": b64(att)}
        return self._wrap(asked, response)

    def get(self, asked: dict[str, Any], origin: str = ORIGIN, verified: bool = True) -> dict[str, Any]:
        data = self._data(verified)
        client = self._client("webauthn.get", asked["options"]["challenge"], origin)
        signature = self.key.sign(data + hashlib.sha256(client).digest(), ec.ECDSA(hashes.SHA256()))
        response = {"clientDataJSON": b64(client), "authenticatorData": b64(data), "signature": b64(signature)}
        return self._wrap(asked, response)

    def _wrap(self, asked: dict[str, Any], response: dict[str, str]) -> dict[str, Any]:
        credential = {"id": b64(self.id), "rawId": b64(self.id), "type": "public-key", "response": response}
        return {"ceremony": asked["ceremony"], "credential": credential}


async def add_passkey(client: httpx.AsyncClient) -> tuple[Authenticator, dict[str, str]]:
    await sign_in(client, "owner")
    headers = {"x-csrf-token": token_in((await client.get("/admin/security")).text)}
    device = Authenticator()
    asked = (await client.post("/admin/passkey/options", headers=headers)).json()
    assert (await client.post("/admin/passkey", json=device.create(asked), headers=headers)).json() == {"ok": True}
    return device, headers


async def test_sign_in_with_only_a_passkey(client: httpx.AsyncClient) -> None:
    device, headers = await add_passkey(client)
    await client.post("/admin/logout", headers=headers)
    assert (await client.get("/admin/")).status_code == 303
    answer = device.get((await client.post("/admin/passkey/login/options", headers=headers)).json())
    assert (await client.post("/admin/passkey/login", json=answer, headers=headers)).status_code == 200
    assert (await client.get("/admin/")).status_code == 200
    replay = await client.post("/admin/passkey/login", json=answer, headers=headers)
    assert replay.status_code == 422, "an answer works once"


@pytest.mark.parametrize("cheat", ["origin", "unverified", "stranger", "wrong_key", "ceremony", "garbage"])
async def test_forged_answers_are_refused(client: httpx.AsyncClient, cheat: str) -> None:
    device, headers = await add_passkey(client)
    await client.post("/admin/logout", headers=headers)
    asked = (await client.post("/admin/passkey/login/options", headers=headers)).json()
    if cheat == "origin":
        answer = device.get(asked, origin="https://evil.example")
    elif cheat == "unverified":
        answer = device.get(asked, verified=False)
    elif cheat == "stranger":
        answer = Authenticator().get(asked)
    elif cheat == "wrong_key":
        other = Authenticator()
        other.id = device.id
        answer = other.get(asked)
    elif cheat == "ceremony":
        answer = {**device.get(asked), "ceremony": "00000000-0000-0000-0000-000000000000"}
    else:
        answer = {"ceremony": asked["ceremony"], "credential": {"rawId": 5, "response": "x"}}
    r = await client.post("/admin/passkey/login", json=answer, headers=headers)
    assert r.status_code == 422, r.text
    assert (await client.get("/admin/")).status_code == 303


async def test_passkey_confirms_sensitive_changes(client: httpx.AsyncClient) -> None:
    device, headers = await add_passkey(client)
    bank = {"bank_name": "BCA", "account_number": "99887766", "holder_name": "Pemilik"}
    assert (await client.post("/admin/payments/banks", data=bank, headers=headers)).status_code == 403
    login = (await client.post("/admin/passkey/login/options", headers=headers)).json()
    mixed = await client.post("/admin/confirm/passkey", json=device.get(login), headers=headers)
    assert mixed.status_code == 422, "a login challenge must not confirm a change"
    asked = (await client.post("/admin/confirm/options", headers=headers)).json()
    assert (await client.post("/admin/confirm/passkey", json=device.get(asked), headers=headers)).status_code == 200
    assert (await client.post("/admin/payments/banks", data=bank, headers=headers)).status_code == 303
    assert "99887766" in (await client.get("/admin/payments")).text


async def test_deleted_or_disabled_owner_cannot_sign_in(client: httpx.AsyncClient) -> None:
    device, headers = await add_passkey(client)
    user = await make_admin()
    async with SessionLocal() as db:
        (await db.get_one(type(user), user.id)).is_active = False
        await db.commit()
    asked = (await client.post("/admin/passkey/login/options", headers=headers)).json()
    r = await client.post("/admin/passkey/login", json=device.get(asked), headers=headers)
    assert r.status_code == 422


async def test_adding_a_passkey_later_needs_identity(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    await sign_in(client, "owner")
    headers = {"x-csrf-token": token_in((await client.get("/admin/security")).text)}
    monkeypatch.setattr(auth, "LOGIN_WINDOW", auth.LOGIN_WINDOW * 0)
    r = await client.post("/admin/passkey/options", headers=headers)
    assert r.status_code == 403 and r.headers["x-confirm"] == "1"

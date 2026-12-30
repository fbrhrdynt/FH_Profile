"""The Klype logo, the text fallback for a renamed shop, and passkeys that survive a move to a subdomain."""

import httpx
import pytest

from app.config import env
from app.models import Variant
from app.modules.auth import passkeys
from app.web import templates

LOGO = 'class="logo"'


async def test_logo_is_on_every_kind_of_page(client: httpx.AsyncClient, variant: Variant) -> None:
    for path in ("/id/", "/id/p/kemeja", "/admin/login"):
        page = await client.get(path)
        assert page.status_code == 200, path
        assert LOGO in page.text, path
        assert "LABEL 01" not in page.text, path


async def test_a_renamed_shop_shows_its_own_name() -> None:
    logo = templates.get_template("partials/macros.html").module.logo  # type: ignore[attr-defined]
    assert LOGO in logo("Klype") and LOGO in logo(" klype ")
    assert str(logo("Toko <b>")) == "Toko &lt;b&gt;"


@pytest.mark.parametrize(("domain", "expected"), [("", "opsdev.febro.id"), ("febro.id", "febro.id")])
def test_passkey_domain(monkeypatch: pytest.MonkeyPatch, domain: str, expected: str) -> None:
    monkeypatch.setattr(env(), "base_url", "https://opsdev.febro.id")
    monkeypatch.setattr(env(), "passkey_domain", domain)
    assert passkeys.rp_id() == expected
    assert passkeys.origin() == "https://opsdev.febro.id"

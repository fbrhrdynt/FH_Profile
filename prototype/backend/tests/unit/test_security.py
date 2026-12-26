import hashlib
import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from app.core.redaction import REDACTED, redact
from app.core.secretbox import DecryptionFailed, SecretBox, mask
from app.integrations.payments import midtrans, xendit
from app.integrations.payments.base import WebhookRejected
from app.integrations.payments.sandbox import SandboxProvider
from app.modules.checkout.schemas import CheckoutRequest
from app.modules.identity.permissions import (
    ROLE_PERMISSIONS,
    Decision,
    Permission,
    authorize,
    permissions_for,
)
from app.modules.payments.states import PaymentStatus
from pydantic import ValidationError

from app.core import passwords, tokens, totp
from app.modules.settings import theme

NOW = datetime(2026, 12, 26, 3, 0, tzinfo=UTC)
FAST = passwords.Argon2Params(memory_kib=64, iterations=1, lanes=1)


# --- passwords, tokens, second factor ---------------------------------------


def test_default_hash_uses_argon2id_and_verifies():
    encoded = passwords.hash_password("kebun teh pagi hari")
    assert encoded.startswith("$argon2id$v=19$m=65536,t=3,p=4$")
    assert passwords.verify_password("kebun teh pagi hari", encoded)
    assert not passwords.verify_password("kebun teh pagi harI", encoded)
    assert not passwords.needs_rehash(encoded)
    assert passwords.needs_rehash(passwords.hash_password("x" * 20, FAST))


def test_login_for_an_unknown_account_is_refused():
    assert passwords.verify_login("whatever-password", None, FAST) is False


@pytest.mark.parametrize(
    "password,email,code",
    [
        ("short", None, "too_short"),
        ("x" * 129, None, "too_long"),
        ("password123", None, "too_common"),
        ("aaaaaaaaaaaa", None, "too_common"),
        ("putrilestari2026", "putrilestari@example.com", "contains_email"),
    ],
)
def test_password_policy(password, email, code):
    with pytest.raises(passwords.WeakPassword) as error:
        passwords.check_policy(password, email)
    assert error.value.code == code


def test_tokens_are_stored_hashed_and_csrf_is_bound_to_a_session():
    token, stored = tokens.new_token()
    assert token not in stored and tokens.token_matches(token, stored)
    assert not tokens.token_matches(token + "x", stored)
    key = b"k" * 32
    issued = tokens.csrf_token(key, "session-a")
    assert tokens.csrf_valid(key, "session-a", issued)
    assert not tokens.csrf_valid(key, "session-b", issued)
    assert not tokens.csrf_valid(key, "session-a", None)
    with pytest.raises(ValueError):
        tokens.csrf_token(b"short", "s")


def test_reset_tokens_are_single_use_and_expire():
    later = NOW + timedelta(minutes=15)
    assert tokens.token_is_usable(later, None, NOW)
    assert not tokens.token_is_usable(later, NOW, NOW)
    assert not tokens.token_is_usable(NOW, None, NOW)


RFC6238 = b"12345678901234567890"


@pytest.mark.parametrize(
    "at,code",
    [
        (59, "287082"),
        (1111111109, "081804"),
        (1234567890, "005924"),
        (2000000000, "279037"),
    ],
)
def test_totp_matches_rfc_6238_vectors(at, code):
    assert totp.code_at(RFC6238, at) == code


def test_totp_allows_drift_but_not_replay():
    step = totp.verify(RFC6238, totp.code_at(RFC6238, 1000), 1000 + 30)
    assert step == 1000 // 30
    assert totp.verify(RFC6238, totp.code_at(RFC6238, 1000), 1000, last_used_step=step) is None
    assert totp.verify(RFC6238, totp.code_at(RFC6238, 1000), 1000 + 90) is None
    assert totp.verify(RFC6238, "１２３４５６", 1000) is None
    assert totp.provisioning_uri(RFC6238, "a@b.co", "Store").startswith("otpauth://totp/")


def test_recovery_codes_are_unique_and_only_hashes_are_kept():
    codes, hashes = totp.new_recovery_codes()
    assert len(set(codes)) == 10 and not set(codes) & set(hashes)


# --- secrets and logs -------------------------------------------------------


def test_credentials_are_bound_to_their_row():
    box = SecretBox({1: b"a" * 32}, 1)
    sealed = box.seal("SB-Mid-server-abc", "midtrans:sandbox:server_key")
    assert b"SB-Mid" not in sealed
    assert box.open(sealed, "midtrans:sandbox:server_key") == "SB-Mid-server-abc"
    with pytest.raises(DecryptionFailed):
        box.open(sealed, "midtrans:live:server_key")
    with pytest.raises(DecryptionFailed):
        box.open(sealed[:-1] + bytes([sealed[-1] ^ 1]), "midtrans:sandbox:server_key")


def test_key_rotation_keeps_old_ciphertexts_readable():
    old = SecretBox({1: b"a" * 32}, 1).seal("s", "c")
    rotated = SecretBox({1: b"a" * 32, 2: b"b" * 32}, 2)
    assert rotated.open(old, "c") == "s" and rotated.seal("s", "c")[1] == 2
    assert mask("SB-Mid-server-abc123") == "••••c123" and mask("abc") == "••••"


def test_redaction_of_secrets_and_personal_data():
    original = {
        "password": "p",
        "server_key": "k",
        "Authorization": "Bearer x",
        "customer": {"email": "budi@example.com", "phone": "+6281234567890"},
        "note": "card 4111 1111 1111 1111 from siti@example.co.id",
        "items": [{"card_number": "4111111111111111", "quantity": 2}],
    }
    clean = redact(original)
    assert clean["password"] == clean["server_key"] == clean["Authorization"] == REDACTED
    assert clean["customer"] == {"email": "b***@example.com", "phone": REDACTED}
    assert "4111" not in json.dumps(clean) and "siti@" not in clean["note"]
    assert clean["items"][0] == {"card_number": REDACTED, "quantity": 2}
    assert original["password"] == "p"  # input untouched


# --- access control ---------------------------------------------------------


def decide(roles, permission, *, mfa=True, reauth=None):
    return authorize(roles, permission, mfa_passed=mfa, reauthenticated_at=reauth, now=NOW)


def test_deny_by_default():
    assert permissions_for([]) == permissions_for(["intern"]) == frozenset()
    assert decide(["support"], Permission.ORDERS_REFUND) is Decision.DENY
    assert decide(["support"], Permission.CUSTOMERS_PII) is Decision.DENY
    assert decide(["analyst"], Permission.ORDERS_READ) is Decision.DENY


def test_only_the_owner_touches_payment_secrets_and_roles():
    for role in ROLE_PERMISSIONS:
        for permission in (Permission.PAYMENTS_CONFIGURE, Permission.ROLES_MANAGE):
            assert (permission in permissions_for([role])) == (role == "owner")


def test_second_factor_and_reauthentication():
    assert decide(["owner"], Permission.CATALOG_WRITE, mfa=False) is Decision.MFA
    assert decide(["owner"], Permission.ORDERS_REFUND) is Decision.REAUTH
    stale = NOW - timedelta(minutes=11)
    assert decide(["owner"], Permission.ORDERS_REFUND, reauth=stale) is Decision.REAUTH
    assert decide(["owner"], Permission.ORDERS_REFUND, reauth=NOW) is Decision.ALLOW


# --- webhooks ---------------------------------------------------------------

KEY = "SB-Mid-server-test"


def midtrans_body(**changes):
    data = {
        "order_id": "pay_1",
        "status_code": "200",
        "gross_amount": "250000.00",
        "transaction_id": "t1",
        "transaction_status": "settlement",
    } | changes
    data["signature_key"] = hashlib.sha512(
        (data["order_id"] + data["status_code"] + data["gross_amount"] + KEY).encode()
    ).hexdigest()
    return data


def test_midtrans_accepts_a_correct_signature():
    body = json.dumps(midtrans_body()).encode()
    note = midtrans.verify_notification(body, KEY)
    assert note.reference == "pay_1"
    assert midtrans.verify_notification(body, KEY).event_id == note.event_id  # duplicate


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.update(gross_amount="1.00"),
        lambda d: d.update(order_id="pay_2"),
        lambda d: d.update(signature_key="0" * 128),
        lambda d: d.pop("signature_key"),
        lambda d: d.update(status_code=200),
    ],
)
def test_midtrans_rejects_tampering(mutate):
    data = midtrans_body()
    mutate(data)
    with pytest.raises(WebhookRejected):
        midtrans.verify_notification(json.dumps(data).encode(), KEY)


@pytest.mark.parametrize(
    "body,key",
    [
        (b"not json", KEY),
        (b"[]", KEY),
        (b"x" * 70_000, KEY),
        (json.dumps(midtrans_body()).encode(), ""),
        (json.dumps(midtrans_body()).encode(), "another-key"),
    ],
)
def test_midtrans_fails_closed(body, key):
    with pytest.raises(WebhookRejected):
        midtrans.verify_notification(body, key)


def test_midtrans_signature_does_not_cover_status():
    """Why processing.py takes a *confirmed* status from the provider."""
    data = midtrans_body(transaction_status="pending")
    data["transaction_status"] = "settlement"
    midtrans.verify_notification(json.dumps(data).encode(), KEY)  # still passes


def test_midtrans_event_ids_and_status_mapping():
    first = midtrans.verify_notification(
        json.dumps(midtrans_body(transaction_status="partial_refund", refund_amount="1000.00")).encode(), KEY
    )
    second = midtrans.verify_notification(
        json.dumps(midtrans_body(transaction_status="partial_refund", refund_amount="2000.00")).encode(), KEY
    )
    assert first.event_id != second.event_id
    assert midtrans.map_status("capture", "challenge") is PaymentStatus.PENDING
    assert midtrans.map_status("capture", "accept") is PaymentStatus.PAID
    with pytest.raises(WebhookRejected):
        midtrans.map_status("mystery", None)


def test_xendit_token_check_fails_closed():
    with pytest.raises(WebhookRejected):
        xendit.authenticate(b"{}", {"x-callback-token": ""}, "")
    with pytest.raises(WebhookRejected):
        xendit.authenticate(b"{}", {"x-callback-token": "wrong"}, "right")
    with pytest.raises(WebhookRejected):
        xendit.authenticate(b"{}", {}, "right")
    assert xendit.authenticate(b"{}", {"X-Callback-Token": "right", "webhook-id": "w1"}, "right") == "w1"


def test_sandbox_rejects_forgery_and_replay():
    provider = SandboxProvider(b"s" * 32)
    provider.create_payment("pay_1", 250_000, "IDR", "key-1")
    body, headers = provider.build_webhook("pay_1", now=1_000)
    assert provider.verify_webhook(body, headers, now=1_010).reference == "pay_1"
    with pytest.raises(WebhookRejected):
        provider.verify_webhook(body + b" ", headers, now=1_010)
    with pytest.raises(WebhookRejected):
        provider.verify_webhook(body, headers, now=1_000 + 301)


def test_sandbox_payment_creation_is_idempotent():
    provider = SandboxProvider(b"s" * 32)
    assert provider.create_payment("pay_1", 100, "IDR", "k") == "pay_1"
    assert provider.create_payment("pay_1", 100, "IDR", "k") == "pay_1"
    with pytest.raises(ValueError):
        provider.create_payment("pay_1", 999, "IDR", "k")


# --- theme and request validation -------------------------------------------


def test_default_theme_meets_wcag_aa():
    assert theme.contrast_warnings(theme.DEFAULT_TOKENS) == []
    assert round(theme.contrast_ratio("#000000", "#FFFFFF"), 1) == 21.0


@pytest.mark.parametrize(
    "overrides",
    [
        {"background": "red"},
        {"background": "#fff"},
        {"background": "#FFFFFF;} body{display:none"},
        {"custom-css": "#FFFFFF"},
    ],
)
def test_theme_refuses_anything_but_known_hex_tokens(overrides):
    with pytest.raises(theme.InvalidTheme):
        theme.merge(overrides)


def test_low_contrast_theme_warns():
    warnings = theme.contrast_warnings(theme.merge({"foreground": "#CCCCCC"}))
    assert any(w.foreground == "foreground" for w in warnings)


def checkout_payload(**extra):
    return {
        "cart_id": str(uuid4()),
        "email": "Budi@Example.com",
        "shipping_address": {
            "recipient": "Budi",
            "phone": "+6281234567890",
            "line1": "Jalan Melati 12",
            "district": "Coblong",
            "city": "Bandung",
            "province": "Jawa Barat",
            "postal_code": "40132",
        },
        "shipping_method": "regular",
        "payment_method": "qris",
    } | extra


def test_checkout_request_accepts_references_not_money():
    assert CheckoutRequest.model_validate(checkout_payload()).email == "budi@example.com"
    for smuggled in ({"total_minor": 1}, {"price": 1}, {"status": "paid"}):
        with pytest.raises(ValidationError):
            CheckoutRequest.model_validate(checkout_payload(**smuggled))

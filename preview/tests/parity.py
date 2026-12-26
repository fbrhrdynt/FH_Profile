"""The preview must price exactly like the server code it stands in for.

Runs the same random carts through backend/app (Python) and preview/src/domain.ts
and compares every figure, plus order transitions, roles and theme contrast.

    NODE_PATH=... python3 preview/tests/parity.py
"""

from __future__ import annotations

import json
import os
import random
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

PREVIEW = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PREVIEW.parent / "backend"))

from app.modules.identity.permissions import ROLE_PERMISSIONS, Permission  # noqa: E402
from app.modules.orders.states import TRANSITIONS  # noqa: E402
from app.modules.pricing.engine import Line, ScheduledPrice, ShippingCharge, TaxPolicy, quote  # noqa: E402
from app.modules.promotions.coupons import Coupon, CouponKind, CustomerContext, Scope, normalize_code  # noqa: E402
from app.modules.settings.theme import DEFAULT_TOKENS, contrast_ratio  # noqa: E402

NOW_MS = 1_798_000_000_000
RUNNER = """
import * as d from "./domain.mjs";
const input = JSON.parse(require_stdin());
const out = {
  quotes: input.cases.map((c) => d.quote(c.lines, c.options)),
  codes: input.codes.map((c) => d.normalizeCode(c)),
  contrast: input.colors.map(([a, b]) => d.contrastRatio(a, b)),
  transitions: d.TRANSITIONS, roles: d.ROLE_PERMISSIONS, permissions: d.ALL_PERMISSIONS, tokens: d.DEFAULT_TOKENS,
};
process.stdout.write(JSON.stringify(out));
"""


def when(ms: int | None) -> datetime | None:
    return None if ms is None else datetime.fromtimestamp(ms / 1000, tz=UTC)


def window(rng: random.Random) -> tuple[int | None, int | None]:
    # Includes the exact boundaries: a window that starts now, or ends now.
    start = rng.choice([None, None, NOW_MS - 1000, NOW_MS, NOW_MS + 1000])
    end = rng.choice([None, None, NOW_MS - 1, NOW_MS, NOW_MS + 1, NOW_MS + 10_000])
    return start, end


def money(rng: random.Random) -> int:
    return rng.choice([1, 3, 999, 1001, 99_999, 149_000, 429_000, rng.randint(1, 3_000_000)])


def scope(rng: random.Random) -> dict:
    return {
        "products": rng.sample(range(1, 7), rng.choice([0, 0, 0, 1, 2])),
        "categories": rng.sample(range(1, 4), rng.choice([0, 0, 0, 1])),
    }


def case(rng: random.Random) -> dict:
    lines = []
    for variant in range(1, rng.randint(1, 5) + 1):
        base = money(rng)
        scheduled = None
        if rng.random() < 0.3:
            start, end = rng.choice([(NOW_MS - 5, NOW_MS + 5), (NOW_MS, NOW_MS + 5), (NOW_MS - 5, NOW_MS), (NOW_MS + 5, NOW_MS + 9)])
            scheduled = {"amount": money(rng), "startsAt": start, "endsAt": end}
        lines.append({
            "variantId": variant, "productId": rng.randint(1, 6), "quantity": rng.choice([1, 1, 2, 3, 99]),
            "base": base, "compareAt": rng.choice([None, None, base, base + 1000, max(0, base - 1)]),
            "scheduled": scheduled, "categoryIds": rng.sample(range(1, 4), rng.randint(0, 2)),
        })
    coupon = None
    if rng.random() < 0.75:
        kind = rng.choice(["percent", "percent", "fixed", "free_shipping"])
        start, end = window(rng)
        limit = rng.choice([None, None, 1, 5])
        coupon = {
            "code": "KODE", "kind": kind,
            "value": rng.randint(1, 10_000) if kind == "percent" else (money(rng) if kind == "fixed" else 0),
            "active": rng.random() > 0.05, "startsAt": start, "endsAt": end,
            "minSpend": rng.choice([0, 0, money(rng)]), "maxDiscount": rng.choice([None, None, 1, 25_000, money(rng)]),
            "limitTotal": limit, "limitPerCustomer": rng.choice([None, None, 1, 2]),
            "timesUsed": rng.randint(0, 5), "firstOrderOnly": rng.random() < 0.15,
            "include": scope(rng), "exclude": scope(rng),
        }
    shipping = None
    if rng.random() < 0.8:
        shipping = {"price": rng.choice([0, 20_000, 35_000]), "freeFrom": rng.choice([None, None, 750_000, money(rng)])}
    return {
        "lines": lines,
        "options": {
            "now": NOW_MS, "tax": {"rate": rng.choice([0, 750, 1100, 1200, 10_000]), "inclusive": rng.random() < 0.6},
            "shipping": shipping, "coupon": coupon,
            "customer": {"usesOfCoupon": rng.randint(0, 2), "priorPaidOrders": rng.choice([0, 0, 1])},
        },
    }


def python_quote(c: dict) -> dict:
    options = c["options"]
    lines = [
        Line(
            variant_id=x["variantId"], product_id=x["productId"], quantity=x["quantity"], base_minor=x["base"],
            compare_at_minor=x["compareAt"],
            scheduled=None if x["scheduled"] is None else ScheduledPrice(
                x["scheduled"]["amount"], when(x["scheduled"]["startsAt"]), when(x["scheduled"]["endsAt"])),
            category_ids=frozenset(x["categoryIds"]),
        )
        for x in c["lines"]
    ]
    k = options["coupon"]
    coupon = None if k is None else Coupon(
        code=k["code"], kind=CouponKind(k["kind"]), value=k["value"], currency="IDR", active=k["active"],
        starts_at=when(k["startsAt"]), ends_at=when(k["endsAt"]), min_spend_minor=k["minSpend"],
        max_discount_minor=k["maxDiscount"], usage_limit_total=k["limitTotal"],
        usage_limit_per_customer=k["limitPerCustomer"], times_used=k["timesUsed"], first_order_only=k["firstOrderOnly"],
        include=Scope(frozenset(k["include"]["products"]), frozenset(k["include"]["categories"])),
        exclude=Scope(frozenset(k["exclude"]["products"]), frozenset(k["exclude"]["categories"])),
    )
    s = options["shipping"]
    q = quote(
        lines, currency="IDR", now=when(options["now"]),
        tax=TaxPolicy(options["tax"]["rate"], options["tax"]["inclusive"]),
        shipping=None if s is None else ShippingCharge(s["price"], s["freeFrom"]),
        coupon=coupon,
        customer=CustomerContext(options["customer"]["usesOfCoupon"], options["customer"]["priorPaidOrders"]),
    )
    return {
        "lines": [
            {"variantId": p.variant_id, "quantity": p.quantity, "unit": p.unit_minor, "compareAt": p.compare_at_minor,
             "subtotal": p.subtotal_minor, "discount": p.discount_minor, "total": p.total_minor}
            for p in q.lines
        ],
        "subtotal": q.subtotal_minor, "discount": q.discount_minor, "shipping": q.shipping_minor,
        "shippingDiscount": q.shipping_discount_minor, "tax": q.tax_minor, "taxInclusive": q.tax_inclusive,
        "total": q.total_minor, "couponCode": q.coupon_code,
        "couponRejection": None if q.coupon_rejection is None else q.coupon_rejection.value,
        "couponShortfall": q.coupon_shortfall_minor,
    }


def run_typescript(payload: dict) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        build = (
            "const p=(process.env.NODE_PATH||'').split(':').filter(Boolean);"
            "require(require.resolve('esbuild',{paths:[process.argv[1],...p]}))"
            ".buildSync({entryPoints:[process.argv[1]+'/src/domain.ts'],bundle:true,format:'esm',"
            "outfile:process.argv[2]+'/domain.mjs',logLevel:'warning'})"
        )
        subprocess.run(["node", "-e", build, str(PREVIEW), tmp], check=True, env=os.environ)
        runner = Path(tmp) / "run.mjs"
        runner.write_text("import { readFileSync } from 'node:fs';\nconst require_stdin = () => readFileSync(0, 'utf8');\n" + RUNNER)
        done = subprocess.run(["node", str(runner)], input=json.dumps(payload), capture_output=True, text=True, check=True)
        return json.loads(done.stdout)


def main() -> int:
    rng = random.Random(20261226)
    cases = [case(rng) for _ in range(5000)]
    codes = ["hemat50", " Selamat Datang ", "ａｂｃ", "ab", "kode-_9", "bad!code", "x" * 33, "ss\u00df", "\u00ff123", ""]
    colors = [[f"#{rng.randrange(1 << 24):06X}", f"#{rng.randrange(1 << 24):06X}"] for _ in range(300)]
    ts = run_typescript({"cases": cases, "codes": codes, "colors": colors})

    differences: list[str] = []
    reasons: dict[str, int] = {}
    applied = 0
    for i, (c, got) in enumerate(zip(cases, ts["quotes"], strict=True)):
        want = python_quote(c)
        applied += want["couponCode"] is not None
        if want["couponRejection"]:
            reasons[want["couponRejection"]] = reasons.get(want["couponRejection"], 0) + 1
        for key, value in want.items():
            if got.get(key) != value:
                differences.append(f"case {i} {key}: server {value!r}, preview {got.get(key)!r}")
    for raw, got in zip(codes, ts["codes"], strict=True):
        if normalize_code(raw) != got:
            differences.append(f"code {raw!r}: server {normalize_code(raw)!r}, preview {got!r}")
    for (a, b), got in zip(colors, ts["contrast"], strict=True):
        if abs(contrast_ratio(a, b) - got) > 1e-9:
            differences.append(f"contrast {a}/{b}: server {contrast_ratio(a, b)}, preview {got}")
    server_moves = {k.value: sorted(v.value for v in targets) for k, targets in TRANSITIONS.items()}
    if server_moves != {k: sorted(v) for k, v in ts["transitions"].items()}:
        differences.append("order transitions differ")
    if {r: sorted(p.value for p in ps) for r, ps in ROLE_PERMISSIONS.items()} != {r: sorted(ps) for r, ps in ts["roles"].items()}:
        differences.append("role permissions differ")
    if sorted(p.value for p in Permission) != sorted(ts["permissions"]):
        differences.append("permission lists differ")
    if DEFAULT_TOKENS != ts["tokens"]:
        differences.append("default theme differs")

    print(f"{len(cases)} carts ({applied} with a voucher applied; rejections seen: {dict(sorted(reasons.items()))})")
    print(f"{len(codes)} voucher codes, {len(colors)} colour pairs, transitions, roles, theme")
    for line in differences[:20]:
        print("  " + line)
    print(f"{len(differences)} differences")
    return 1 if differences else 0


if __name__ == "__main__":
    raise SystemExit(main())

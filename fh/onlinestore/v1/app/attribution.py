"""Remembers which campaign brought a visitor: the first touch and the latest one."""

import base64
import json

from fastapi import Request, Response

from app.db import now
from app.web import PREFIX, set_cookie

COOKIE = PREFIX + "toko1_utm"
VOUCHER = PREFIX + "toko1_voucher"
KEYS = ("utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term", "fbclid", "ttclid")


def read(request: Request) -> dict[str, dict[str, str]]:
    try:
        data = json.loads(base64.urlsafe_b64decode(request.cookies.get(COOKIE, "")))
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def remember(request: Request, response: Response) -> None:
    q = request.query_params
    if code := q.get("voucher"):
        if code.isalnum() and len(code) <= 30:
            set_cookie(response, VOUCHER, code.upper(), 7)
    touch = {k: q[k][:120] for k in KEYS if k in q}
    if not touch or request.method != "GET":
        return
    touch |= {"landing": request.url.path[:200], "at": now().isoformat(timespec="seconds")}
    data = {"first": read(request).get("first", touch), "last": touch}
    set_cookie(response, COOKIE, base64.urlsafe_b64encode(json.dumps(data).encode()).decode(), 30)

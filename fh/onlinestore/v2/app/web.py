"""What every page needs: templates, locale, CSRF, visitor and admin identity."""

import json
import secrets
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from app.config import env
from app.core.i18n import LOCALES, ago_text, date_text, translator
from app.core.money import rupiah, short_rupiah
from app.core.security import same, sign
from app.db import DB
from app.modules.auth import service as auth
from app.modules.auth.models import AdminUser
from app.modules.cart import service as cart
from app.modules.catalog import service as catalog
from app.modules.media.service import WIDTHS
from app.modules.settings.schemas import Store, Theme
from app.modules.settings.service import load, theme_version

ROOT = Path(__file__).parent
PREFIX = "__Secure-" if env().secure else ""
VISITOR, CART, ADMIN, LANG, ORDERS = (
    PREFIX + n for n in ("toko2_v", "toko2_cart", "toko2_admin", "toko2_lang", "toko2_orders")
)


def url(path: str) -> str:
    return env().base_path + path


def public(path: str) -> str:
    return env().public_url + path


def _asset_version() -> str:
    files = [f for f in (ROOT / "static").rglob("*") if f.is_file()]
    return format(int(max(f.stat().st_mtime for f in files)), "x")


def _mix(color: str, amount: float) -> str:
    """The studio backdrop: a little of the cloth colour in a light grey."""
    base = (238, 237, 247)
    rgb = [int(color[i : i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(b + (c - b) * amount):02x}" for c, b in zip(rgb, base, strict=True))


_VERSION: str = _asset_version()

templates = Environment(
    loader=FileSystemLoader(ROOT / "templates"),
    autoescape=select_autoescape(default=True, default_for_string=True),
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)
templates.filters["rupiah"] = rupiah
templates.filters["short"] = short_rupiah
templates.globals.update(
    url=url,
    asset=lambda p: url(f"/static/{p}?v={_VERSION}"),
    backdrop=lambda c: _mix(c, 0.2),
    catalog=catalog,
    WIDTHS=WIDTHS,
    public_url=env().public_url,
    ago=ago_text,
    device_name=lambda agent: device_name(agent),
)


def set_cookie(response: Response, name: str, value: str, days: float) -> None:
    response.set_cookie(
        name,
        value,
        max_age=int(days * 86400),
        path=env().base_path or "/",
        secure=env().secure,
        httponly=True,
        samesite="lax",
    )


def drop_cookie(response: Response, name: str) -> None:
    response.delete_cookie(name, path=env().base_path or "/", secure=env().secure, httponly=True, samesite="lax")


def remembered_orders(request: Request) -> list[str]:
    return [t for t in request.cookies.get(ORDERS, "").split(".") if t][:10]


def remember_order(request: Request, response: Response, token: str) -> None:
    """Order links kept in this browser, so a guest finds them again. The tokens are the only key to an order."""
    kept = [token, *(t for t in remembered_orders(request) if t != token)][:10]
    set_cookie(response, ORDERS, ".".join(kept), 180)


def csrf_token(request: Request) -> str:
    return sign(request.state.visitor, "csrf")


async def check_csrf(request: Request) -> None:
    if request.method in ("GET", "HEAD"):
        return
    sent = request.headers.get("x-csrf-token") or str((await request.form()).get("_csrf", ""))
    if not same(sent, csrf_token(request)):
        raise HTTPException(403)


def locale_of(locale: str) -> str:
    if locale not in LOCALES:
        raise HTTPException(404)
    return locale


Locale = Annotated[str, Depends(locale_of)]


async def render(
    request: Request, db: DB, template: str, locale: str = "id", http_status: int = 200, **ctx: Any
) -> HTMLResponse:
    theme = await load(db, Theme)
    ctx.setdefault("store", await load(db, Store))
    if template.startswith("shop/"):
        ctx.setdefault("cart_count", (await cart.view(db, await cart.get(db, request.cookies.get(CART)))).count)
        ctx.setdefault("categories", await catalog.categories(db))
    path = request.url.path
    html = templates.get_template(template).render(
        request=request,
        _=translator(locale),
        locale=locale,
        when=lambda d: date_text(d, locale),
        csrf=csrf_token(request),
        nonce=request.state.nonce,
        theme=theme,
        theme_url=url(f"/theme.css?v={theme_version(theme)}"),
        path=path,
        other_locale_url=lambda code: url(f"/{code}{path[3:]}" if path[1:3] in LOCALES else f"/{code}/"),
        **ctx,
    )
    return HTMLResponse(html, http_status)


def go(path: str, request: Request | None = None) -> Response:
    """Redirect after a POST. HTMX needs its own header to change page."""
    if request is not None and request.headers.get("hx-request"):
        return Response(status_code=204, headers={"HX-Redirect": url(path)})
    return RedirectResponse(url(path), 303)


def in_place(request: Request) -> bool:
    return bool(request.headers.get("hx-request"))


def trigger(response: Response, **events: object) -> Response:
    response.headers["HX-Trigger"] = json.dumps(events)
    return response


async def admin_user(request: Request, db: DB) -> AdminUser:
    user = await auth.current(db, request.cookies.get(ADMIN))
    if user is None:
        raise LoginRequired
    request.state.admin = user
    return user


class LoginRequired(Exception):
    pass


class ConfirmRequired(Exception):
    """The admin must prove who they are again before this change."""


async def need_confirmation(request: Request, db: DB, after_login: bool = False) -> None:
    if not await auth.confirmed(db, request.cookies.get(ADMIN), after_login):
        raise ConfirmRequired


def device_name(agent: str) -> str:
    systems = ("iPhone", "iPad", "Android", "Windows", "Mac OS X", "CrOS", "Linux")
    browsers = (("Edg", "Edge"), ("OPR", "Opera"), ("Firefox", "Firefox"), ("Chrome", "Chrome"), ("Safari", "Safari"))
    system = (
        next((s for s in systems if s in agent), "Perangkat").replace("Mac OS X", "Mac").replace("CrOS", "ChromeOS")
    )
    browser = next((name for key, name in browsers if key in agent), "")
    return f"{system}, {browser}" if browser else system


Admin = Annotated[AdminUser, Depends(admin_user)]


async def undo(db: DB, user: AdminUser) -> AdminUser:
    """Roll back a refused change. A rollback expires loaded rows, so the admin is read again."""
    await db.rollback()
    db.expire_all()
    await db.refresh(user)
    return user


def role(*allowed: str) -> Any:
    async def check(user: Admin) -> AdminUser:
        if user.role not in allowed:
            raise HTTPException(403)
        return user

    return Depends(check)


Manager = Annotated[AdminUser, role("owner", "manager")]
Owner = Annotated[AdminUser, role("owner")]


def new_nonce() -> str:
    return secrets.token_urlsafe(16)

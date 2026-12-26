import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app import attribution, models, worker
from app.config import env
from app.core.i18n import LOCALES, pick_locale
from app.core.security import new_token
from app.db import DB, SessionLocal
from app.modules.auth.routes_admin import router as auth_admin
from app.modules.auth.routes_security import router as security_admin
from app.modules.auth.routes_users import router as users_admin
from app.modules.cart.routes_shop import router as cart_shop
from app.modules.catalog.routes_admin import router as catalog_admin
from app.modules.catalog.routes_categories import router as categories_admin
from app.modules.catalog.routes_shop import router as catalog_shop
from app.modules.checkout.routes_shop import router as checkout_shop
from app.modules.desk.routes_admin import router as desk_admin
from app.modules.media.service import media_dir
from app.modules.orders.routes_admin import router as orders_admin
from app.modules.orders.routes_shop import router as orders_shop
from app.modules.payments.routes_admin import router as payments_admin
from app.modules.settings.routes_admin import router as settings_admin
from app.modules.settings.schemas import Theme
from app.modules.settings.service import load, theme_css
from app.modules.vouchers.routes_admin import router as vouchers_admin
from app.web import LANG, ROOT, VISITOR, ConfirmRequired, LoginRequired, new_nonce, render, set_cookie, url

log = logging.getLogger("onlinestore")
__all__ = ["app", "models"]


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    task = asyncio.create_task(worker.run()) if env().app_env != "test" else None
    yield
    if task:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=ROOT / "static"))
app.mount("/media", StaticFiles(directory=media_dir()))
ADMIN = (
    auth_admin, security_admin, users_admin, desk_admin, catalog_admin, categories_admin, orders_admin, payments_admin,
    settings_admin, vouchers_admin,
)  # fmt: skip
for r in ADMIN:
    app.include_router(r)


@app.middleware("http")
async def visitor(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    path = request.url.path
    if path.startswith(("/static/", "/media/")):
        response = await call_next(request)
        if "v" in request.query_params or path.startswith("/media/"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response
    known = request.cookies.get(VISITOR, "")
    request.state.visitor = known or new_token()
    request.state.nonce = new_nonce()
    response = await call_next(request)
    if not known:
        set_cookie(response, VISITOR, request.state.visitor, 365)
    code = path[1:3]
    if path[3:4] == "/" and code in LOCALES and request.cookies.get(LANG) != code:
        set_cookie(response, LANG, code, 365)
    attribution.remember(request, response)
    n = request.state.nonce
    response.headers["Content-Security-Policy"] = (
        f"default-src 'none'; script-src 'self' 'nonce-{n}'; style-src 'self' 'nonce-{n}'; "
        "img-src 'self' data: blob:; font-src 'self'; connect-src 'self' blob:; form-action 'self'; "
        f"base-uri 'none'; frame-ancestors {"'self'" if path[3:] == '/' else "'none'"}; frame-src 'self'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if env().secure:
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    if response.headers.get("content-type", "").startswith("text/html"):
        response.headers["Cache-Control"] = "private, no-store"
    return response


@app.exception_handler(LoginRequired)
async def to_login(request: Request, _: LoginRequired) -> Response:
    if request.headers.get("hx-request"):
        return Response(status_code=204, headers={"HX-Redirect": url("/admin/login")})
    return RedirectResponse(url("/admin/login"), 303)


@app.exception_handler(ConfirmRequired)
async def to_confirm(request: Request, _: ConfirmRequired) -> Response:
    """The admin script opens the identity check and sends the request again."""
    return JSONResponse({"error": "Pastikan ini kamu dulu, lalu ulangi."}, 403, {"X-Confirm": "1"})


async def error_page(request: Request, code: int) -> Response:
    locale = request.url.path[1:3] if request.url.path[1:3] in LOCALES else "id"
    async with SessionLocal() as db:
        return await render(request, db, "shop/error.html", locale, code, code=code)


@app.exception_handler(HTTPException)
@app.exception_handler(404)
@app.exception_handler(405)
async def http_error(request: Request, exc: HTTPException) -> Response:
    if not hasattr(request.state, "nonce"):
        return PlainTextResponse(str(exc.status_code), exc.status_code)
    return await error_page(request, exc.status_code)


@app.exception_handler(RequestValidationError)
async def bad_request(request: Request, _: RequestValidationError) -> Response:
    return await error_page(request, 404 if request.method == "GET" else 400)


@app.get("/healthz")
async def healthz() -> PlainTextResponse:
    return PlainTextResponse("ok")


@app.get("/readyz")
async def readyz(db: DB) -> JSONResponse:
    await db.execute(text("select 1"))
    return JSONResponse({"database": "ok"})


@app.get("/theme.css")
async def theme(db: DB) -> Response:
    css = theme_css(await load(db, Theme))
    return Response(css, media_type="text/css", headers={"Cache-Control": "public, max-age=31536000, immutable"})


@app.get("/robots.txt")
async def robots() -> PlainTextResponse:
    return PlainTextResponse("User-agent: *\nDisallow: /admin/\n")


@app.get("/")
async def root(request: Request) -> Response:
    code = pick_locale(request.cookies.get(LANG), request.headers.get("accept-language", ""))
    query = f"?{request.url.query}" if request.url.query else ""
    return RedirectResponse(url(f"/{code}/") + quote(query, safe="?=&%+-_.~"), 302)


@app.get("/{locale}", response_class=HTMLResponse)
async def add_slash(locale: str) -> Response:
    if locale == "admin":
        return RedirectResponse(url("/admin/"), 302)
    if locale not in LOCALES:
        raise HTTPException(404)
    return RedirectResponse(url(f"/{locale}/"), 302)


for r in (catalog_shop, cart_shop, checkout_shop, orders_shop):
    app.include_router(r)

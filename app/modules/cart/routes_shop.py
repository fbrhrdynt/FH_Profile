import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, Response

from app.core.errors import ShopError
from app.core.i18n import translator
from app.core.ratelimit import client_ip, hit
from app.db import DB
from app.modules.cart import service as cart
from app.modules.settings.schemas import Shipping
from app.modules.settings.service import load
from app.web import CART, Locale, check_csrf, go, render, set_cookie, trigger

router = APIRouter(dependencies=[Depends(check_csrf)])


@router.get("/{locale}/cart", response_class=HTMLResponse)
async def page(request: Request, db: DB, locale: Locale) -> Response:
    view = await cart.view(db, await cart.get(db, request.cookies.get(CART)))
    fragment = request.headers.get("hx-request")
    return await render(
        request,
        db,
        "partials/cart.html" if fragment else "shop/cart.html",
        locale,
        cart=view,
        shipping=await load(db, Shipping),
    )


@router.post("/{locale}/cart/add")
async def add(
    request: Request,
    db: DB,
    locale: Locale,
    variant: Annotated[uuid.UUID, Form()],
    then: Annotated[str, Form()] = "",
) -> Response:
    await hit(f"cart:{client_ip(request)}", 60, 60)
    wants_fragment = bool(request.headers.get("hx-request"))
    error = ""
    token = request.cookies.get(CART)
    try:
        token = await cart.add(db, token, variant, 1)
    except ShopError as e:
        error = translator(locale)(e.message, **e.params)
    if then == "checkout" and not error:
        response: Response = go(f"/{locale}/checkout", request)
    elif wants_fragment:
        view = await cart.view(db, await cart.get(db, token))
        response = await render(
            request,
            db,
            "partials/cart.html",
            locale,
            cart=view,
            error=error,
            added=not error,
            shipping=await load(db, Shipping),
        )
        trigger(response, **{"cart-open": True, "cart-count": view.count})
    else:
        response = go(f"/{locale}/cart")
    if token and not error:
        set_cookie(response, CART, token, 30)
    return response


@router.post("/{locale}/cart/item/{item_id}")
async def change(request: Request, db: DB, locale: Locale, item_id: uuid.UUID, qty: Annotated[int, Form()]) -> Response:
    c = await cart.get(db, request.cookies.get(CART))
    if c:
        await cart.set_qty(db, c, item_id, qty)
    if not request.headers.get("hx-request"):
        return go(f"/{locale}/cart")
    view = await cart.view(db, c)
    response = await render(request, db, "partials/cart.html", locale, cart=view, shipping=await load(db, Shipping))
    return trigger(response, **{"cart-count": view.count})

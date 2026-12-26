"""Every interface text a shopper can see, collected from templates and code."""

import ast
import re
from pathlib import Path

from app.modules.catalog.routes_shop import BAND_NAMES, PAGE_TITLES, ZONE_NAMES
from app.modules.checkout.service import FIELD_ERRORS
from app.modules.orders.routes_admin import STATUS_TEXT

APP = Path(__file__).resolve().parents[1] / "app"
CALL = re.compile(r"""\b_\(\s*(?:'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)")""")
ADMIN_ONLY = ("routes_admin.py", "auth/service.py", "auth/passkeys.py", "settings/schemas.py", "media/service.py")


def shop_messages() -> set[str]:
    found = {
        *PAGE_TITLES.values(),
        *ZONE_NAMES.values(),
        *BAND_NAMES.values(),
        *FIELD_ERRORS.values(),
        *STATUS_TEXT.values(),
        "Satu ukuran",
    }
    for f in [*(APP / "templates/shop").glob("*.html"), *(APP / "templates/partials").glob("*.html")]:
        found |= {a or b for a, b in CALL.findall(f.read_text())}
    for f in (APP / "modules").rglob("*.py"):
        if str(f).endswith(ADMIN_ONLY):
            continue
        for node in ast.walk(ast.parse(f.read_text())):
            if isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant):
                name = getattr(node.func, "id", "")
                if name in ("ShopError", "_") or ast.unparse(node.func) == "translator(locale)":
                    found.add(str(node.args[0].value))
            if isinstance(node, ast.Assign) and "notice" in ast.unparse(node.targets[0]):
                found |= {
                    c.value
                    for c in ast.walk(node.value)
                    if isinstance(c, ast.Constant) and isinstance(c.value, str) and " " in c.value
                }
    media = (APP / "modules/media/service.py").read_text()
    found |= {m for m in re.findall(r'ShopError\("([^"]+)"\)', media) if "foto" in m.lower()}
    return {m for m in found if m}

"""Role-based access control. Deny by default.

Roles follow 11_ADMIN_SETTINGS.md. Services call ``authorize`` for every admin
action; hiding a button in the UI is not access control.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta
from enum import Enum, StrEnum
from typing import Final


class Permission(StrEnum):
    CATALOG_READ = "catalog:read"
    CATALOG_WRITE = "catalog:write"
    INVENTORY_READ = "inventory:read"
    INVENTORY_ADJUST = "inventory:adjust"
    ORDERS_READ = "orders:read"
    ORDERS_NOTE = "orders:note"
    ORDERS_FULFIL = "orders:fulfil"
    ORDERS_CANCEL = "orders:cancel"
    ORDERS_REFUND = "orders:refund"
    RETURNS_REVIEW = "returns:review"
    CUSTOMERS_READ = "customers:read"  # masked
    CUSTOMERS_PII = "customers:read_pii"
    PROMOTIONS_WRITE = "promotions:write"
    CONTENT_WRITE = "content:write"
    THEME_PUBLISH = "theme:publish"
    MARKETING_CONFIGURE = "marketing:configure"  # public ids only
    SHIPPING_WRITE = "shipping:write"
    SETTINGS_WRITE = "settings:write"
    PAYMENTS_CONFIGURE = "payments:configure"
    STORE_MAINTENANCE = "store:maintenance"
    USERS_MANAGE = "users:manage"
    ROLES_MANAGE = "roles:manage"
    AUDIT_READ = "audit:read"
    REPORTS_READ = "reports:read"
    EXPORTS_RUN = "exports:run"


P = Permission

_OWNER_ONLY: Final = frozenset(
    {P.PAYMENTS_CONFIGURE, P.STORE_MAINTENANCE, P.USERS_MANAGE, P.ROLES_MANAGE}
)

ROLE_PERMISSIONS: Final[dict[str, frozenset[Permission]]] = {
    "owner": frozenset(Permission),
    "store_admin": frozenset(Permission) - _OWNER_ONLY,
    "catalog_manager": frozenset(
        {P.CATALOG_READ, P.CATALOG_WRITE, P.INVENTORY_READ, P.INVENTORY_ADJUST}
    ),
    "marketing_manager": frozenset(
        {P.CATALOG_READ, P.CONTENT_WRITE, P.PROMOTIONS_WRITE, P.MARKETING_CONFIGURE, P.REPORTS_READ}
    ),
    "fulfillment": frozenset({P.ORDERS_READ, P.ORDERS_FULFIL, P.ORDERS_NOTE, P.INVENTORY_READ}),
    "support": frozenset({P.ORDERS_READ, P.ORDERS_NOTE, P.CUSTOMERS_READ, P.RETURNS_REVIEW}),
    "analyst": frozenset({P.REPORTS_READ}),
}

# Actions that need the password or second factor again, even mid-session.
REAUTH_REQUIRED: Final = frozenset(
    {P.PAYMENTS_CONFIGURE, P.ORDERS_REFUND, P.USERS_MANAGE, P.ROLES_MANAGE, P.EXPORTS_RUN}
)
REAUTH_WINDOW: Final = timedelta(minutes=10)


class Decision(Enum):
    ALLOW = "allow"
    DENY = "deny"
    REAUTH = "reauth_required"
    MFA = "mfa_required"


def permissions_for(roles: Iterable[str]) -> frozenset[Permission]:
    """Union over roles. An unknown role grants nothing."""
    granted: set[Permission] = set()
    for role in roles:
        granted |= ROLE_PERMISSIONS.get(role, frozenset())
    return frozenset(granted)


def authorize(
    roles: Iterable[str],
    permission: Permission,
    *,
    mfa_passed: bool,
    reauthenticated_at: datetime | None,
    now: datetime,
) -> Decision:
    if permission not in permissions_for(roles):
        return Decision.DENY
    if not mfa_passed:  # every staff role must use a second factor
        return Decision.MFA
    if permission in REAUTH_REQUIRED and (
        reauthenticated_at is None or now - reauthenticated_at > REAUTH_WINDOW
    ):
        return Decision.REAUTH
    return Decision.ALLOW

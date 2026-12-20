"""
What each employee may change, as the Ilusia service decides it
(ilusia_sales_manager/server/permissions.mjs) and the sign-in API keeps it in the user. The Ilusia
service checks each save before passing it on; this API checks it again, so a save that reaches it
some other way is refused too.

Each section has levels, from least to most: `none`, `view` and `edit`. An administrator may do
everything, and so may a user without permissions saved, as every one before they existed. Saved
permissions that are not valid give nothing at all: a mistake never opens every section.

Each employee receives only the collections of the data that the sections they may see use. Who
may sell, but not change the inventory, may only change how many of each product are in stock;
and no one deletes a sale or an order: they are canceled instead.
"""

import math
from typing import Any

# The sections and their levels, from least to most.
SECTIONS: dict[str, tuple[str, ...]] = {
    "sales": ("none", "view", "edit"),
    "orders": ("none", "view", "edit"),
    "inventory": ("none", "view", "edit"),
    "customers": ("none", "view", "edit"),
    "discounts": ("none", "view", "edit"),
    "cash": ("none", "view", "edit"),
    "reports": ("none", "view"),
    "history": ("none", "view"),
    "backups": ("none", "view", "edit"),
}

# The sections whose work changes each collection: a sale also takes the products it sells out of
# the stock, and an order makes its sale when delivered. The history grows with any of them.
WRITERS: dict[str, tuple[str, ...]] = {
    "products": ("inventory", "sales", "orders"),
    "categories": ("inventory",),
    "images": ("inventory",),
    "purchases": ("inventory",),
    "sales": ("sales", "orders"),
    "orders": ("orders",),
    "customers": ("customers",),
    "discounts": ("discounts",),
    "expenses": ("cash",),
    "cashCuts": ("cash",),
}

# The sections that show each collection of the data, or need it for their work: a user receives a
# collection only if they may see one of them. The inventory and the discounts use the history to
# never repeat a product's or a discount's code, and the inventory shows the products set aside by
# the orders.
READERS: dict[str, tuple[str, ...]] = {
    "products": ("inventory", "sales", "orders", "discounts", "reports", "history"),
    "categories": ("inventory", "sales", "orders", "discounts"),
    "sales": ("sales", "orders", "customers", "cash", "reports", "history"),
    "customers": ("customers", "sales", "orders"),
    "discounts": ("discounts", "sales", "orders"),
    "history": ("history", "inventory", "discounts"),
    "images": ("inventory", "sales", "orders"),
    "expenses": ("cash", "reports"),
    "cashCuts": ("cash", "reports"),
    "purchases": ("inventory", "cash", "reports"),
    "orders": ("orders", "sales", "customers", "inventory", "cash", "reports", "history"),
}

# The collections that are never deleted from: they are canceled instead.
KEPT = ("sales", "orders")

# The fields of a product that a sale changes: how many are in stock, and when it changed.
STOCK_FIELDS = ("stock", "updatedAt")

DATA_SECTIONS = tuple(dict.fromkeys(s for sections in WRITERS.values() for s in sections))


def all_permissions() -> dict[str, str]:
    """Every section at its highest level."""
    return {section: levels[-1] for section, levels in SECTIONS.items()}


def no_permissions() -> dict[str, str]:
    """Every section at its lowest level, `none`."""
    return {section: levels[0] for section, levels in SECTIONS.items()}


def checked_permissions(value: object) -> dict[str, str] | None:
    """Saved permissions over the highest levels; `None` if not valid."""
    if not isinstance(value, dict):
        return None
    result = all_permissions()
    for section, level in value.items():
        if section not in SECTIONS or not isinstance(level, str) or level not in SECTIONS[section]:
            return None
        result[section] = level
    return result


def permissions_of(user: dict[str, Any]) -> dict[str, str]:
    """
    What a user may do: everything for an administrator, or for an employee without permissions
    saved; for any other employee, what was saved, or nothing if it is not valid.
    """
    if user.get("role") == "admin":
        return all_permissions()
    saved = user.get("permissions")
    if saved is None:
        return all_permissions()
    return checked_permissions(saved) or no_permissions()


def can(permissions: dict[str, str], section: str, level: str) -> bool:
    """Whether the permissions reach `level` in `section`."""
    levels = SECTIONS.get(section)
    if levels is None or level not in levels or permissions.get(section) not in levels:
        return False
    return levels.index(permissions[section]) >= levels.index(level)


def readable(permissions: dict[str, str]) -> list[str]:
    """The collections of the data the user receives, in the order of READERS."""
    return [
        name
        for name, sections in READERS.items()
        if any(can(permissions, section, "view") for section in sections)
    ]


def readable_data(permissions: dict[str, str], data: dict[str, Any]) -> dict[str, Any]:
    """Only the collections of `data` the user receives."""
    names = readable(permissions)
    return {name: value for name, value in data.items() if name in names}


def can_save(permissions: dict[str, str], changes: object) -> bool:
    """
    Whether a save changes only collections of sections the user may change, deletes no sale or
    order, and deletes or reorders products only if the user may change the inventory. Changes
    that are not valid are left to the save's own checks.
    """
    if not isinstance(changes, dict):
        return True
    for name, change in changes.items():
        if name == "history":
            allowed = any(can(permissions, s, "edit") for s in DATA_SECTIONS)
        elif name not in WRITERS:
            allowed = True
        else:
            remove = change.get("remove") if isinstance(change, dict) else None
            removes = isinstance(remove, list) and len(remove) > 0
            if removes and name in KEPT:
                return False
            # Only the inventory deletes products, or changes the order in which they are shown.
            reorders = isinstance(change, dict) and "orders" in change
            inventory = can(permissions, "inventory", "edit")
            if name == "products" and (removes or reorders) and not inventory:
                return False
            allowed = any(can(permissions, s, "edit") for s in WRITERS[name])
        if not allowed:
            return False
    return True


def can_change_products(permissions: dict[str, str], saved: object, current: object) -> bool:
    """
    Whether the products a save keeps, `saved`, may be changed: by who may change the inventory,
    any way; by anyone else, as a sale does, only how many are in stock, in products that exist
    in `current`, as they are stored. Products that are not valid are left to the save's own
    checks.
    """
    if can(permissions, "inventory", "edit") or not isinstance(saved, list):
        return True
    stored = [d for d in current if isinstance(d, dict)] if isinstance(current, list) else []

    def rest(document: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in document.items() if k not in STOCK_FIELDS}

    for document in saved:
        if not isinstance(document, dict):
            continue
        before = next((d for d in stored if d.get("id") == document.get("id")), None)
        if (
            before is None
            or not _valid_stock(document.get("stock"))
            or not _same(rest(document), rest(before))
        ):
            return False
    return True


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _valid_stock(value: object) -> bool:
    """A whole number from 0, as JavaScript's `Number.isSafeInteger` takes it: `4.0` is `4`."""
    if not _is_number(value) or (isinstance(value, float) and not value.is_integer()):
        return False
    return 0 <= value <= 2**53 - 1


def _same(a: object, b: object) -> bool:
    """Equal as `isDeepStrictEqual` compares JSON values: `1` is `1.0`, but not `True` nor `-0`."""
    if _is_number(a) and _is_number(b):
        # JavaScript tells `0` and `-0` apart when comparing; Python does not.
        return a == b and (a != 0 or math.copysign(1, a) == math.copysign(1, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b, strict=True))
    return type(a) is type(b) and a == b

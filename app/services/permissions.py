"""
What each employee may change, as the Ilusia service decides it
(ilusia_sales_manager/server/permissions.mjs) and the sign-in API keeps it in the user. The Ilusia
service checks each save before passing it on; this API checks it again, so a save that reaches it
some other way is refused too.

Each section has levels, from least to most: `none`, `view` and `edit`. An administrator may do
everything, and so may a user without permissions saved, as every one before they existed. Saved
permissions that are not valid give nothing at all: a mistake never opens every section.
"""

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


def can_save(permissions: dict[str, str], changes: object) -> bool:
    """
    Whether a save changes only collections of sections the user may change. Changes that are
    not valid are left to the save's own checks.
    """
    if not isinstance(changes, dict):
        return True
    for name in changes:
        if name == "history":
            allowed = any(can(permissions, s, "edit") for s in DATA_SECTIONS)
        elif name not in WRITERS:
            allowed = True
        else:
            allowed = any(can(permissions, s, "edit") for s in WRITERS[name])
        if not allowed:
            return False
    return True

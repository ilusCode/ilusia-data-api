"""
JSON read and written as the Node service does, so the documents this API saves are the ones the
Node service would save from the same request.

- `JSON.parse` puts the keys that are array indexes ("0", "1", ...) first, in ascending order; the
  others keep the order they came in.
- `JSON.parse` does not take `NaN` or `Infinity`; numbers too large become `Infinity`.
- MongoDB's library for Node saves whole numbers within 32 bits as `int32` and every other number,
  `-0` included, as `double`; and a lone surrogate in a string as U+FFFD.
- `JSON.stringify` writes `null` for numbers that are not finite.
"""

import json
import math
from datetime import UTC, datetime
from typing import Any

INT32_MIN = -(2**31)
INT32_MAX = 2**31 - 1
# Array indexes in JavaScript go up to 2^32 - 2.
MAX_INDEX = 2**32 - 2
MAX_SAFE_INTEGER = 2**53 - 1


def _is_index(key: str) -> bool:
    return (
        key.isascii() and key.isdigit() and (key == "0" or key[0] != "0") and int(key) <= MAX_INDEX
    )


def _string(value: str) -> str:
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return value.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    return value


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    # As in JavaScript, a repeated key keeps its first place and its last value.
    found = {_string(key): value for key, value in pairs}
    indexes = sorted((key for key in found if _is_index(key)), key=int)
    if not indexes:
        return found
    return {key: found[key] for key in indexes} | {
        key: value for key, value in found.items() if not _is_index(key)
    }


def number(value: int | float) -> int | float:
    """A number as Node's MongoDB library saves it: `int32` if whole and within 32 bits."""
    if isinstance(value, int):
        if INT32_MIN <= value <= INT32_MAX:
            return value
        try:
            return float(value)
        except OverflowError:
            return math.inf if value > 0 else -math.inf
    if value.is_integer() and INT32_MIN <= value <= INT32_MAX and math.copysign(1, value) > 0:
        return int(value)
    return value


def _stored(value: Any) -> Any:
    """The value with its numbers and strings as Node's MongoDB library saves them."""
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, str):
        return _string(value)
    if isinstance(value, int | float):
        return number(value)
    if isinstance(value, dict):
        return {key: _stored(item) for key, item in value.items()}
    return [_stored(item) for item in value]


def _no_constant(name: str) -> Any:
    raise ValueError(f"{name} is not JSON.")


def parse(data: bytes) -> Any:
    """The value of a JSON text, as the Node service would save it. `ValueError` if not JSON."""
    try:
        value = json.loads(
            data,
            object_pairs_hook=_object,
            parse_constant=_no_constant,
            # `-0` is a number of its own in JavaScript, saved as a `double`.
            parse_int=lambda text: -0.0 if text == "-0" else int(text),
            # Numbers too large for a double are infinite, as `JSON.parse` makes them.
            parse_float=float,
        )
        return _stored(value)
    except RecursionError:
        raise ValueError("Nested too deep.") from None


def at(values: Any, index: int) -> Any:
    """
    `values?.[index]`: an item of a list, a key of an object or a character (a UTF-16 unit) of a
    string; nothing for anything else.
    """
    if isinstance(values, list):
        return values[index] if index < len(values) else None
    if isinstance(values, dict):
        return values.get(str(index))
    if isinstance(values, str):
        units = values.encode("utf-16-le", "surrogatepass")
        if index >= len(units) // 2:
            return None
        return _string(units[2 * index : 2 * index + 2].decode("utf-16-le", "surrogatepass"))
    return None


def truthy(value: Any) -> bool:
    """Whether JavaScript takes the value as true: empty lists and objects are."""
    if isinstance(value, list | dict):
        return True
    if isinstance(value, float) and math.isnan(value):
        return False
    return bool(value)


def _plain(value: Any) -> Any:
    if isinstance(value, float):
        if not math.isfinite(value):
            return None
        if value.is_integer() and abs(value) <= MAX_SAFE_INTEGER:
            return int(value)
        return value
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_plain(item) for item in value]
    if isinstance(value, datetime):
        # As `Date.prototype.toJSON`, should a date ever be stored.
        moment = value.astimezone(UTC) if value.tzinfo else value
        return moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{moment.microsecond // 1000:03d}Z"
    return value


def dumps(value: Any) -> bytes:
    """Compact JSON, as `JSON.stringify` writes it."""
    return json.dumps(
        _plain(value), ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")

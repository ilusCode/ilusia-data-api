import math
from datetime import UTC, datetime

import pytest

from app.core import js


def test_puts_index_keys_first_as_json_parse_does() -> None:
    value = js.parse(b'{"b":1,"2":2,"a":3,"1":4,"01":5,"4294967295":6,"4294967294":7}')
    # The order Node's `Object.keys(JSON.parse(...))` gives.
    assert list(value) == ["1", "2", "4294967294", "b", "a", "01", "4294967295"]


def test_a_repeated_key_keeps_its_place_and_its_last_value() -> None:
    assert list(js.parse(b'{"x":1,"y":0,"x":2}').items()) == [("x", 2), ("y", 0)]


@pytest.mark.parametrize("text", [b"", b"NaN", b'{"a":Infinity}', b"-Infinity", b"{", b"[1,]"])
def test_refuses_what_json_parse_refuses(text: bytes) -> None:
    with pytest.raises(ValueError):
        js.parse(text)


def test_refuses_json_nested_too_deep() -> None:
    with pytest.raises(ValueError):
        js.parse(b"[" * 100_000 + b"]" * 100_000)


def test_keeps_numbers_as_node_saves_them() -> None:
    value = js.parse(b"[5, 5.0, -0, -0.0, 2147483647, 2147483648, -2147483649, 1.5, 1e400, 1e999]")
    assert value[:2] == [5, 5]
    assert all(isinstance(n, int) for n in value[:2])
    assert math.copysign(1, value[2]) < 0 and isinstance(value[2], float)
    assert math.copysign(1, value[3]) < 0 and isinstance(value[3], float)
    assert value[4] == 2147483647 and isinstance(value[4], int)
    assert value[5] == 2147483648.0 and isinstance(value[5], float)
    assert value[6] == -2147483649.0 and isinstance(value[6], float)
    assert value[7] == 1.5
    assert value[8] == value[9] == math.inf


def test_turns_numbers_too_large_for_a_double_into_infinity() -> None:
    assert js.parse(b"1" + b"0" * 400) == math.inf
    assert js.parse(b"-1" + b"0" * 400) == -math.inf


def test_turns_lone_surrogates_into_the_replacement_character() -> None:
    value = js.parse(b'{"\\ud800k":"a\\udc00b\\ud83d\\ude00"}')
    assert value == {"�k": "a�b\U0001f600"}


def test_at_reads_like_optional_indexing() -> None:
    assert js.at([1, None], 0) == 1
    assert js.at([1], 3) is None
    assert js.at({"0": 5}, 0) == 5
    assert js.at("ab", 1) == "b"
    assert js.at("\U0001f600", 0) == "�"
    assert js.at(5, 0) is None
    assert js.at(None, 0) is None


def test_truthy_follows_javascript() -> None:
    assert js.truthy([]) and js.truthy({}) and js.truthy("0") and js.truthy(-1)
    for value in (None, False, 0, 0.0, "", math.nan):
        assert not js.truthy(value)


def test_dumps_writes_as_json_stringify() -> None:
    value = {"a": 5.0, "b": -0.0, "c": math.inf, "d": [1.5, math.nan], "e": "ñ"}
    assert js.dumps(value) == '{"a":5,"b":0,"c":null,"d":[1.5,null],"e":"ñ"}'.encode()
    moment = datetime(2026, 12, 14, 8, 30, 1, 123456, tzinfo=UTC)
    assert js.dumps(moment) == b'"2026-12-14T08:30:01.123Z"'

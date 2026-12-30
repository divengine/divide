"""PHP's ``serialize()`` format, read and written in Python (UI-independent).

Divengine Nodes stores each node as ``serialize($node)``. divide reads that without running PHP, and
writes back what can be written exactly:

- ``N;``, ``b:``, ``i:``, ``d:``, ``s:`` (lengths in bytes, UTF-8) become None, bool, int, float, str;
- an array whose keys are 0, 1, 2... in order becomes a list, any other array a dict with string keys
  (PHP turns a key like ``"7"`` into the integer 7 by itself, so writing it back gives the same array);
- an object ``O:`` becomes a :class:`PhpObject` (class name and properties, a private or protected
  property keeping PHP's ``\\0Class\\0name`` / ``\\0*\\0name`` key), shown but never rewritten;
- ``C:`` (Serializable), ``E:`` (enums), ``R:`` / ``r:`` (references) become :class:`PhpOpaque`.

:func:`writable` says whether a value can be written back as it is: only None, bools, numbers, strings,
lists and dicts. A node with an object stays read-only in divide.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field


class PhpSerializeError(ValueError):
    pass


@dataclass
class PhpObject:
    class_name: str
    properties: dict = field(default_factory=dict)


@dataclass
class PhpOpaque:
    kind: str  # "C", "E", "R", "r"
    text: str  # as serialized


def loads(data: bytes | str) -> object:
    raw = data.encode("utf-8") if isinstance(data, str) else data
    value, end = _read(raw, 0)
    if end != len(raw):
        raise PhpSerializeError(f"unexpected data at byte {end}")
    return value


def _expect(raw: bytes, pos: int, char: bytes) -> int:
    if raw[pos:pos + 1] != char:
        raise PhpSerializeError(f"expected {char.decode()!r} at byte {pos}")
    return pos + 1


def _until(raw: bytes, pos: int, char: bytes) -> tuple[str, int]:
    end = raw.find(char, pos)
    if end < 0:
        raise PhpSerializeError(f"no {char.decode()!r} after byte {pos}")
    return raw[pos:end].decode("ascii", "replace"), end + 1


def _string(raw: bytes, pos: int) -> tuple[str, int]:
    """``N:"..."`` after the type letter and its colon."""
    length, pos = _until(raw, pos, b":")
    n = int(length)
    pos = _expect(raw, pos, b'"')
    text = raw[pos:pos + n]
    if len(text) != n:
        raise PhpSerializeError("a string is cut short")
    pos = _expect(raw, pos + n, b'"')
    return text.decode("utf-8", "surrogateescape"), pos


def _read(raw: bytes, pos: int) -> tuple[object, int]:
    kind = raw[pos:pos + 1]
    if kind == b"N":
        return None, _expect(raw, pos + 1, b";")
    pos = _expect(raw, pos + 1, b":")
    if kind == b"b":
        text, pos = _until(raw, pos, b";")
        return text == "1", pos
    if kind == b"i":
        text, pos = _until(raw, pos, b";")
        return int(text), pos
    if kind == b"d":
        text, pos = _until(raw, pos, b";")
        return {"INF": math.inf, "-INF": -math.inf, "NAN": math.nan}.get(text) or float(text), pos
    if kind == b"s":
        text, pos = _string(raw, pos)
        return text, _expect(raw, pos, b";")
    if kind == b"a":
        items, pos = _items(raw, pos)
        if all(isinstance(k, int) for k, _v in items) and [k for k, _v in items] == list(range(len(items))):
            return [v for _k, v in items], pos
        return {str(k): v for k, v in items}, pos
    if kind == b"O":
        name, pos = _string(raw, pos)
        pos = _expect(raw, pos, b":")
        items, pos = _items(raw, pos)
        return PhpObject(name, {str(k): v for k, v in items}), pos
    if kind in (b"R", b"r"):
        start = pos - 2
        _text, pos = _until(raw, pos, b";")
        return PhpOpaque(kind.decode(), raw[start:pos].decode("utf-8", "replace")), pos
    if kind == b"E":
        start = pos - 2
        _value, pos = _string(raw, pos)
        pos = _expect(raw, pos, b";")
        return PhpOpaque("E", raw[start:pos].decode("utf-8", "replace")), pos
    if kind == b"C":
        start = pos - 2
        _name, pos = _string(raw, pos)
        pos = _expect(raw, pos, b":")
        length, pos = _until(raw, pos, b":")
        pos = _expect(raw, pos, b"{") + int(length)
        pos = _expect(raw, pos, b"}")
        return PhpOpaque("C", raw[start:pos].decode("utf-8", "replace")), pos
    raise PhpSerializeError(f"unknown type {kind!r} at byte {pos - 2}")


def _items(raw: bytes, pos: int) -> tuple[list[tuple[object, object]], int]:
    count, pos = _until(raw, pos, b":")
    pos = _expect(raw, pos, b"{")
    items = []
    for _ in range(int(count)):
        key, pos = _read(raw, pos)
        value, pos = _read(raw, pos)
        items.append((key, value))
    return items, _expect(raw, pos, b"}")


def writable(value: object) -> bool:
    if value is None or isinstance(value, (bool, int, float, str)):
        return not (isinstance(value, float) and (math.isnan(value) or math.isinf(value)))
    if isinstance(value, list):
        return all(writable(v) for v in value)
    if isinstance(value, dict):
        return all(isinstance(k, str) and writable(v) for k, v in value.items())
    return False


def _key(key: str) -> bytes:
    """A dict key as PHP stores it: a canonical decimal integer string is an int key."""
    if key == "0" or (key[:1] in "-123456789" and key.lstrip("-").isdigit() and not key.lstrip("-").startswith("0")
                      and key != "-" and -(2 ** 63) <= int(key) < 2 ** 63):
        return f"i:{int(key)};".encode()
    return _str(key)


def _str(text: str) -> bytes:
    data = text.encode("utf-8", "surrogateescape")
    return b's:%d:"' % len(data) + data + b'";'


def dumps(value: object) -> bytes:
    """``serialize($value)`` for what :func:`writable` accepts; ValueError for anything else."""
    if value is None:
        return b"N;"
    if isinstance(value, bool):
        return b"b:1;" if value else b"b:0;"
    if isinstance(value, int):
        return f"i:{value};".encode()
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            raise ValueError("NaN and infinity are not written")
        text = repr(value)
        if text.endswith(".0"):
            text = text[:-2]
        return f"d:{text};".encode()
    if isinstance(value, str):
        return _str(value)
    if isinstance(value, list):
        return b"a:%d:{" % len(value) + b"".join(f"i:{i};".encode() + dumps(v) for i, v in enumerate(value)) + b"}"
    if isinstance(value, dict):
        if not all(isinstance(k, str) for k in value):
            raise ValueError("keys must be strings")
        return b"a:%d:{" % len(value) + b"".join(_key(k) + dumps(v) for k, v in value.items()) + b"}"
    raise ValueError(f"{type(value).__name__} is not written back")


def to_json_value(value: object) -> object:
    """A value for display as JSON: objects as ``{"@class": ..., ...properties}``, the rest as it is."""
    if isinstance(value, PhpObject):
        out: dict = {"@class": value.class_name}
        for key, item in value.properties.items():
            out[key.replace("\0*\0", "#").replace("\0", "-", 1).replace("\0", "-") if "\0" in key else key] = to_json_value(item)
        return out
    if isinstance(value, PhpOpaque):
        return {"@php": value.text}
    if isinstance(value, list):
        return [to_json_value(v) for v in value]
    if isinstance(value, dict):
        return {k: to_json_value(v) for k, v in value.items()}
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return str(value)
    return value

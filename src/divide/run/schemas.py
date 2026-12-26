"""A JSON file checked against its JSON Schema (H6a), with the place of each problem (UI-independent).

A generator's model (``model/package_info.json``) is JSON its own PHP validates when the Flow runs: a type
that does not exist is found only then. A JSON Schema says the same in a standard, and divide checks the
file against it as it is edited. Which schema a file has:

- the file's own ``"$schema"``, when it names a file (a path relative to the JSON file, not a URL);
- else the first pattern of ``.div/schemas.json`` that matches the file's path in the project::

    {"schemas": {"model/*.json": "schemas/model.schema.json"}}

  Patterns are relative to the project, with ``/``: ``*`` and ``?`` stay inside a folder, ``**/`` crosses
  any number of them. Schema paths are relative to the project too.

The schema is validated with the ``jsonschema`` library, in the draft its own ``"$schema"`` names (2020-12
by default); ``format`` is not checked. A ``$ref`` to another file is read when that file is in the
project; a ``$ref`` to a URL is never fetched: it is said not to resolve. Only files of the project are
read (a schema outside it, through a link too, is refused), each up to :data:`MAX_SCHEMA` bytes, and
nothing is written. A file outside the project, or with no schema, is not checked.

The generator's own validation is not replaced: the schema is what divide checks while editing.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote, urlparse
from urllib.request import url2pathname

from divide.i18n import _

FILE = Path(".div") / "schemas.json"
MAX_SCHEMA = 1024 * 1024
MAX_PROBLEMS = 100
_WS = re.compile(r"[ \t\n\r]*")
_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")


@dataclass(frozen=True)
class Problem:
    """A problem of the file, at [start, end) in its text."""

    start: int
    end: int
    text: str


@dataclass
class Checked:
    """A file checked against a schema (``schema`` None: the problems are the file's own, before any)."""

    schema: Path | None
    source: str  # "$schema", ".div/schemas.json", or "" (.div/schemas.json itself)
    problems: list[Problem] = field(default_factory=list)


class _Refused(Exception):
    """A file divide does not read: outside the project, too large, not JSON."""


# ------------------------------------------------------------ places in the text
def spans(text: str) -> dict[tuple, tuple[int, int]]:
    """Where each value of a valid JSON text is: its path (keys and indexes) -> [start, end)."""
    out: dict[tuple, tuple[int, int]] = {}
    decoder = json.JSONDecoder()

    def ws(i: int) -> int:
        return _WS.match(text, i).end()  # type: ignore[union-attr]

    def value(i: int, path: tuple) -> int:
        i = ws(i)
        start = i
        if text.startswith("{", i):
            i = ws(i + 1)
            if text.startswith("}", i):
                i += 1
            else:
                while True:
                    key, i = json.decoder.scanstring(text, ws(i) + 1)  # type: ignore[attr-defined]
                    i = value(ws(i) + 1, (*path, key))  # past the ':'
                    i = ws(i)
                    i += 1  # ',' or '}'
                    if text[i - 1] == "}":
                        break
        elif text.startswith("[", i):
            i = ws(i + 1)
            if text.startswith("]", i):
                i += 1
            else:
                index = 0
                while True:
                    i = ws(value(i, (*path, index))) + 1
                    index += 1
                    if text[i - 1] == "]":
                        break
        else:
            _, i = decoder.raw_decode(text, i)
        out[path] = (start, i)
        return i

    value(0, ())
    return out


def where(path: tuple) -> str:
    """A value's path as it reads: ``fields[3].type``; the root is ``(root)``."""
    out = ""
    for part in path:
        out += f"[{part}]" if isinstance(part, int) else (f".{part}" if out else str(part))
    return out or _('(root)')


def _first_line(text: str, start: int, end: int) -> Problem:
    eol = text.find("\n", start)
    stop = min(end, eol if eol >= 0 else len(text))
    return Problem(start, max(stop, start + 1), "")


def _syntax(text: str, exc: json.JSONDecodeError) -> Problem:
    end = _first_line(text, exc.pos, len(text)).end
    return Problem(exc.pos, max(end, exc.pos + 1), _('Not valid JSON: {error}').format(error=exc.msg))


def _at(text: str, places: dict, path: tuple, message: str) -> Problem:
    start, end = places.get(tuple(path), (0, len(text)))
    p = _first_line(text, start, end)
    return Problem(p.start, p.end, message)


# ------------------------------------------------------------------ which schema
def _glob(pattern: str) -> re.Pattern[str]:
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pattern[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif pattern[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.compile(out + r"\Z")


def _pattern_problem(pattern: str) -> str | None:
    if not pattern.strip():
        return _('An empty pattern matches no file')
    if pattern.startswith("/") or "\\" in pattern or re.match(r"^[A-Za-z]:", pattern):
        return _('The pattern {pattern} must be relative to the project, with /').format(pattern=pattern)
    if ".." in pattern.split("/"):
        return _('The pattern {pattern} cannot go out of the project (..)').format(pattern=pattern)
    return None


def _inside(root: Path, path: Path) -> Path:
    """``path`` resolved, when it is a file of the project (links followed)."""
    project = root.resolve()
    real = path.resolve()
    if not real.is_relative_to(project):
        raise _Refused(_('{path} is outside the project: divide reads only its files').format(path=path))
    return real


def _read_json(root: Path, path: Path) -> object:
    real = _inside(root, path)
    try:
        if not real.is_file():
            raise _Refused(_('{path} does not exist').format(path=_rel(root, path)))
        if real.stat().st_size > MAX_SCHEMA:
            raise _Refused(_('{path} is larger than {size} KiB').format(path=_rel(root, path), size=MAX_SCHEMA // 1024))
        return json.loads(real.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as exc:
        raise _Refused(_('{path} cannot be read: {error}').format(path=_rel(root, path),
                                                                    error=getattr(exc, "strerror", None) or exc))
    except ValueError as exc:
        raise _Refused(_('{path} is not valid JSON: {error}').format(path=_rel(root, path), error=exc))


def _rel(root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except (OSError, ValueError):
        return str(path)


def project_schemas(root: Path) -> list[tuple[str, str]]:
    """The patterns of ``.div/schemas.json`` and their schemas, as written there, in order; the ones that
    cannot be used are left out (the file's own check says why). None: an empty list."""
    path = root / FILE
    try:
        if path.is_symlink() or not path.is_file():
            return []
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return []
    table = data.get("schemas") if isinstance(data, dict) else None
    if not isinstance(table, dict):
        return []
    return [(p, s) for p, s in table.items() if isinstance(s, str) and s.strip() and _pattern_problem(p) is None]


def schema_for(root: Path, file: Path, data: object) -> tuple[Path | None, str]:
    """The schema of ``file`` (its content parsed: ``data``) and where it was named: the file's own
    ``"$schema"``, else ``.div/schemas.json``. (None, ""): none."""
    own = data.get("$schema") if isinstance(data, dict) else None
    if isinstance(own, str) and own.strip() and not _SCHEME.match(own):
        return (file.parent / own).resolve() if not Path(own).is_absolute() else Path(own), "$schema"
    try:
        rel = file.resolve().relative_to(root.resolve()).as_posix()
    except (OSError, ValueError):
        return None, ""
    for pattern, schema in project_schemas(root):
        if _glob(pattern).match(rel):
            return root / schema, ".div/schemas.json"
    return None, ""


# ---------------------------------------------------------------------- checking
def _prepare(root: Path, schema_path: Path, schema: object) -> tuple:
    """The validator class of ``schema`` (read from ``schema_path``), a registry that reads only the
    project's files, and the schema's URI in it. Raises _Refused when it is not a valid JSON Schema."""
    from jsonschema import Draft202012Validator, exceptions as js_exceptions
    from jsonschema.validators import validator_for
    from referencing import Registry, Resource
    from referencing.exceptions import NoSuchResource
    from referencing.jsonschema import DRAFT202012

    if not isinstance(schema, (dict, bool)):
        raise _Refused(_('{path} is not a JSON Schema (an object)').format(path=_rel(root, schema_path)))
    cls = validator_for(schema, default=Draft202012Validator)
    try:
        cls.check_schema(schema)
    except js_exceptions.SchemaError as exc:
        raise _Refused(_('{path} is not a valid JSON Schema: {error}').format(path=_rel(root, schema_path),
                                                                               error=exc.message)) from None

    def retrieve(uri: str) -> Resource:
        parsed = urlparse(uri)
        if parsed.scheme != "file":
            raise NoSuchResource(ref=uri)
        try:
            contents = _read_json(root, Path(url2pathname(unquote(parsed.path))))
        except _Refused:
            raise NoSuchResource(ref=uri) from None
        return Resource.from_contents(contents, default_specification=DRAFT202012)

    uri = schema_path.resolve().as_uri()
    registry = Registry(retrieve=retrieve).with_resource(  # type: ignore[call-arg]
        uri, Resource.from_contents(schema, default_specification=DRAFT202012))
    return cls, registry, uri


def check(root: Path, file: Path, text: str) -> Checked | None:
    """The problems of the JSON ``file`` (its text as edited) against its schema; ``.div/schemas.json``
    itself is checked as divide's file. None: it has no schema, or it is not a file of the project."""
    try:
        file.resolve().relative_to(root.resolve())
    except (OSError, ValueError):
        return None
    if file.resolve() == (root / FILE).resolve():
        return Checked(None, "", check_project_file(root, text))
    if not text.strip():
        return None
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        schema_path, source = schema_for(root, file, None)  # a mapped file still says it is not JSON
        return Checked(schema_path, source, [_syntax(text, exc)]) if schema_path is not None else None
    schema_path, source = schema_for(root, file, data)
    if schema_path is None:
        return None
    found = Checked(schema_path, source)
    places = spans(text)
    own_place = ("$schema",) if source == "$schema" else None

    def refused(message: str) -> Checked:
        found.problems.append(_at(text, places, own_place, message) if own_place else
                              _at(text, places, (), _('Schema of .div/schemas.json: {message}').format(message=message)))
        return found

    try:
        schema = _read_json(root, schema_path)
    except _Refused as exc:
        return refused(str(exc))
    from referencing.exceptions import Unresolvable

    try:
        cls, registry, uri = _prepare(root, schema_path, schema)
    except _Refused as exc:
        return refused(str(exc))
    validator = cls({"$ref": uri}, registry=registry)
    try:
        errors = sorted(validator.iter_errors(data), key=lambda e: [str(p) for p in e.absolute_path])
    except Unresolvable as exc:
        ref = getattr(exc, "ref", "") or getattr(getattr(exc, "_wrapped", None), "ref", "") or str(exc)
        return refused(_('the $ref {ref} does not resolve: divide reads only files of the project, never a URL')
                       .format(ref=ref))
    for error in errors[:MAX_PROBLEMS]:
        path = tuple(error.absolute_path)
        found.problems.append(_at(text, places, path, f"{where(path)}: {error.message}"))
    if len(errors) > MAX_PROBLEMS:
        found.problems.append(Problem(0, _first_line(text, 0, len(text)).end,
                                      _('{count} more problem(s) not listed').format(count=len(errors) - MAX_PROBLEMS)))
    return found


def check_project_file(root: Path, text: str) -> list[Problem]:
    """The problems of ``.div/schemas.json`` as it is edited: its shape, its patterns, its schemas."""
    if not text.strip():
        return []
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        return [_syntax(text, exc)]
    places = spans(text)
    table = data.get("schemas") if isinstance(data, dict) else None
    if not isinstance(table, dict):
        return [_at(text, places, ("schemas",) if isinstance(data, dict) and "schemas" in data else (),
                    _('"schemas" must be an object: a pattern of files -> the schema they follow'))]
    problems = []
    for pattern, schema in table.items():
        if (why := _pattern_problem(pattern)) is not None:
            problems.append(_at(text, places, ("schemas", pattern), why))
        elif not isinstance(schema, str) or not schema.strip():
            problems.append(_at(text, places, ("schemas", pattern), _('The schema of {pattern} must be a path')
                                .format(pattern=pattern)))
        else:
            try:
                _read_json(root, root / schema)
            except _Refused as exc:
                problems.append(_at(text, places, ("schemas", pattern), str(exc)))
    return problems


# -------------------------------------------------------------------- completion
# H6b: what the schema allows where the cursor is. The text is usually not valid JSON while it is typed, so
# the place is found by a scan that forgives (``_place``); the schema is walked by hand along that place
# (``_at_path``): properties, patternProperties, additionalProperties, items and prefixItems, through $ref,
# allOf, anyOf, oneOf, then and else. Only the project's files are read, as for the check.

_TOKEN = re.compile(r'[ \t\r\n]+|"((?:[^"\\\n]|\\.)*)("?)|[{}\[\]:,]|[^\s,:\[\]{}"]+|.', re.S)
_OWN_SCHEMA = re.compile(r'"\$schema"\s*:\s*"((?:[^"\\\n]|\\.)*)"')
MAX_DEPTH = 32  # $ref and combinators followed, at most, from one schema
MAX_TYPED = 64 * 1024  # a larger file is completed only when asked (Ctrl+Space): the scan runs at each key
MAX_ASKED = MAX_SCHEMA  # and none past this


@dataclass
class _Frame:
    kind: str  # "{" or "["
    at: object  # its key or index in the container holding it (None: the root)
    expect: str  # "{": key, colon, value, comma; "[": value, comma
    key: str | None = None
    index: int = 0
    keys: list = field(default_factory=list)


@dataclass
class Place:
    """Where the cursor is: a ``role`` ("key" or "value") at ``path``, with the text typed from ``start``
    (``prefix``), inside a string (``quoted``) or not; ``keys``: the object's keys already written."""

    path: tuple
    role: str
    start: int
    prefix: str
    quoted: bool
    keys: frozenset = frozenset()


def _string_end(text: str, i: int, stop: int) -> int:
    """The index of the quote closing the string whose content starts at ``i`` (a newline ends a broken
    one); ``stop`` or more: it does not close before ``stop``."""
    while i < stop and text[i] not in '"\n':
        i += 2 if text[i] == "\\" else 1
    return i


def _unescape(raw: str) -> str:
    try:
        return json.loads(f'"{raw}"')
    except ValueError:
        return raw


def _later_keys(text: str, i: int) -> set[str]:
    """The keys written after ``i`` in the object around it (until it closes)."""
    out: set[str] = set()
    depth = 0
    while i < len(text):
        c = text[i]
        if c == '"':
            end = _string_end(text, i + 1, len(text))
            raw = text[i + 1:end]
            i = end + 1
            if depth == 0 and text.startswith(":", _WS.match(text, i).end()):  # type: ignore[union-attr]
                out.add(_unescape(raw))
            continue
        if c in "{[":
            depth += 1
        elif c in "}]":
            if depth == 0:
                break
            depth -= 1
        i += 1
    return out


def _place(text: str, offset: int) -> Place | None:
    """The key or value the cursor at ``offset`` is in (or where one would go); None: neither (after a
    value, before its comma)."""
    stack: list[_Frame] = []
    root = "value"
    i = 0

    def expect() -> str:
        return stack[-1].expect if stack else root

    def consumed() -> None:
        nonlocal root
        if stack:
            stack[-1].expect = "comma"
        else:
            root = "done"

    def here(role: str, start: int, quoted: bool, after: int) -> Place:
        path = tuple(f.at for f in stack[1:])
        if role == "value" and stack:
            top = stack[-1]
            path = (*path, top.key if top.kind == "{" else top.index)
        keys = frozenset()
        if role == "key":
            keys = frozenset(set(stack[-1].keys) | _later_keys(text, after))
        return Place(path, role, start, text[start:offset], quoted, keys)

    def key_expected() -> bool:
        return bool(stack) and stack[-1].kind == "{" and stack[-1].expect == "key"

    while i < offset:
        m = _TOKEN.match(text, i)
        assert m is not None  # every character starts a token
        c, end = text[i], m.end()
        if c in " \t\r\n":
            pass
        elif c == '"':
            closed = m.group(2) == '"'
            if end > offset or (not closed and end == offset):  # the cursor is inside this string
                rest = _string_end(text, offset, len(text))
                if key_expected():
                    return here("key", i + 1, True, rest + 1)
                return here("value", i + 1, True, rest + 1) if expect() == "value" else None
            if key_expected():
                raw = m.group(1)
                value = _unescape(raw) if "\\" in raw else raw
                stack[-1].key = value
                stack[-1].keys.append(value)
                stack[-1].expect = "colon"
            elif expect() == "value":
                consumed()
        elif c in "{[":
            at = None
            if stack:
                top = stack[-1]
                at = top.key if top.kind == "{" else top.index
            stack.append(_Frame(c, at, "key" if c == "{" else "value"))
        elif c in "}]":
            if stack:
                stack.pop()
            consumed()
        elif c == ":":
            if stack and stack[-1].kind == "{":
                stack[-1].expect = "value"
        elif c == ",":
            if stack:
                top = stack[-1]
                if top.kind == "{":
                    top.key, top.expect = None, "key"
                else:
                    top.index, top.expect = top.index + 1, "value"
        else:
            if end >= offset:  # the cursor is in a word: true, a number, a key without its quotes
                if key_expected():
                    return here("key", i, False, offset)
                return here("value", i, False, offset) if expect() == "value" else None
            if expect() == "value":
                consumed()
        i = end
    if key_expected():
        return here("key", offset, False, offset)
    return here("value", offset, False, offset) if expect() == "value" else None


def _expand(node: object, resolver, depth: int = 0) -> list[tuple[dict, object]]:
    """``node`` and the schemas it stands for: its $ref, and the branches of allOf, anyOf, oneOf, then and
    else, each with the resolver of its own document."""
    if depth > MAX_DEPTH or not isinstance(node, dict):
        return []
    if "$id" in node and depth:
        try:
            from referencing.jsonschema import DRAFT202012
            resolver = resolver.in_subresource(DRAFT202012.create_resource(node))
        except Exception:  # noqa: BLE001 - an $id it cannot use: the same document
            pass
    out = [(node, resolver)]
    ref = node.get("$ref")
    if isinstance(ref, str):
        try:
            found = resolver.lookup(ref)
        except Exception:  # noqa: BLE001 - a $ref that does not resolve (the check says so) offers nothing
            found = None
        if found is not None:
            out += _expand(found.contents, found.resolver, depth + 1)
    for word in ("allOf", "anyOf", "oneOf"):
        branches = node.get(word)
        if isinstance(branches, list):
            for branch in branches:
                out += _expand(branch, resolver, depth + 1)
    for word in ("then", "else"):
        out += _expand(node.get(word), resolver, depth + 1)
    return out


def _child(nodes: list[tuple[dict, object]], part: object) -> list[tuple[dict, object]]:
    """The schemas of a member (a key) or an item (an index) of what ``nodes`` describe."""
    out: list[tuple[dict, object]] = []
    for node, resolver in nodes:
        if isinstance(part, str):
            props = node.get("properties")
            if isinstance(props, dict) and part in props:
                out += _expand(props[part], resolver)
                continue
            matched = False
            patterns = node.get("patternProperties")
            if isinstance(patterns, dict):
                for pattern, sub in patterns.items():
                    try:
                        if re.search(pattern, part):
                            out += _expand(sub, resolver)
                            matched = True
                    except re.error:
                        pass
            if not matched:
                out += _expand(node.get("additionalProperties"), resolver)
        else:
            prefix, items = node.get("prefixItems"), node.get("items")
            if isinstance(prefix, list) and part < len(prefix):
                out += _expand(prefix[part], resolver)
            elif isinstance(items, list):  # drafts before 2020-12
                out += _expand(items[part] if part < len(items) else node.get("additionalItems"), resolver)
            else:
                out += _expand(items, resolver)
    return out


def _kind(nodes: list[tuple[dict, object]]) -> str:
    """What a schema asks for, in a word or two: its type(s), else enum or const."""
    for node, _resolver in nodes:
        kind = node.get("type")
        if isinstance(kind, str):
            return kind
        if isinstance(kind, list) and all(isinstance(k, str) for k in kind):
            return "|".join(kind)
    for node, _resolver in nodes:
        if "enum" in node:
            return "enum"
        if "const" in node:
            return "const"
    return ""


def _keys(nodes: list[tuple[dict, object]]) -> list[tuple[str, str]]:
    """The properties the schemas name, in their order, each with what it asks for (and "required")."""
    required: set[str] = set()
    for node, _resolver in nodes:
        if isinstance(node.get("required"), list):
            required |= {r for r in node["required"] if isinstance(r, str)}
    out: dict[str, str] = {}
    for node, resolver in nodes:
        props = node.get("properties")
        if not isinstance(props, dict):
            continue
        for name, sub in props.items():
            if name not in out:
                kind = _kind(_expand(sub, resolver))
                out[name] = ", ".join(x for x in (kind, _('required') if name in required else "") if x)
    return list(out.items())


def _values(nodes: list[tuple[dict, object]]) -> list[tuple[object, str]]:
    """The values the schemas allow by name: enum and const, true and false, null."""
    out: list[tuple[object, str]] = []
    seen: set[str] = set()

    def add(value: object, detail: str) -> None:
        key = json.dumps(value, sort_keys=True)
        if key not in seen:
            seen.add(key)
            out.append((value, detail))

    for node, _resolver in nodes:
        if isinstance(node.get("enum"), list):
            for value in node["enum"]:
                add(value, "enum")
        if "const" in node:
            add(node["const"], "const")
    for node, _resolver in nodes:
        kinds = node.get("type")
        kinds = [kinds] if isinstance(kinds, str) else kinds if isinstance(kinds, list) else []
        if "boolean" in kinds:
            add(True, "boolean")
            add(False, "boolean")
        if "null" in kinds:
            add(None, "null")
    return out


def _filter(items: list, prefix: str) -> list:
    """Those whose label starts with ``prefix`` (case ignored), then those that hold it."""
    low = prefix.lower()
    first = [it for it in items if it.label.lower().startswith(low)]
    return first + [it for it in items if low in it.label.lower() and it not in first]


_LOADED: dict[Path, tuple[tuple, object]] = {}  # a schema file -> (its mtime and size, its content)


def _load_for_completion(root: Path, schema_path: Path) -> object:
    real = _inside(root, schema_path)
    try:
        st = real.stat()
    except OSError:
        raise _Refused(str(schema_path)) from None
    stamp = (st.st_mtime_ns, st.st_size)
    cached = _LOADED.get(real)
    if cached is not None and cached[0] == stamp:
        return cached[1]
    schema = _read_json(root, schema_path)
    _LOADED[real] = (stamp, schema)
    return schema


def complete(root: Path, file: Path, text: str, offset: int, explicit: bool = False):
    """What the JSON Schema of ``file`` allows at ``offset`` of its text (as edited): the object's
    properties where a key goes, the values an enum, a const or a boolean allows where a value goes.
    None: the file has no schema divide can use (or is not a file of the project, or is
    ``.div/schemas.json``). As typed (``explicit`` False), only inside a key's or a value's string, or in
    a word where a value goes."""
    from turboframe.ui.completion import Completion, CompletionResult

    try:
        file.resolve().relative_to(root.resolve())
    except (OSError, ValueError):
        return None
    if file.resolve() == (root / FILE).resolve():
        return None
    if len(text) > (MAX_ASKED if explicit else MAX_TYPED):
        return None
    m = _OWN_SCHEMA.search(text)  # its own "$schema", found without parsing (the text may be broken)
    data = {"$schema": _unescape(m.group(1))} if m else None
    schema_path, _source = schema_for(root, file, data)
    if schema_path is None:
        return None
    try:
        schema = _load_for_completion(root, schema_path)
        _cls, registry, uri = _prepare(root, schema_path, schema)
    except _Refused:
        return None
    place = _place(text, offset)
    if place is None or (not explicit and not place.quoted and (place.role == "key" or not place.prefix)):
        return CompletionResult(offset, "", [], "schema") if explicit else None
    resolver = registry.resolver(base_uri=uri)
    nodes = _expand(schema, resolver)
    path = place.path if place.role == "key" else place.path[:-1]
    for part in path:
        nodes = _child(nodes, part)
    closed = text.startswith('"', offset)
    items: list = []
    if place.role == "key":
        tail = "" if closed else '": '
        for name, detail in _keys(nodes):
            if name in place.keys and name != _unescape(place.prefix):
                continue
            raw = json.dumps(name, ensure_ascii=False)[1:-1]
            items.append(Completion(name, raw + tail if place.quoted else f'"{raw}": ', detail))
    else:
        nodes = _child(nodes, place.path[-1]) if place.path else nodes
        for value, detail in _values(nodes):
            if place.quoted:
                if isinstance(value, str):
                    items.append(Completion(value, json.dumps(value, ensure_ascii=False)[1:-1] + ("" if closed else '"'),
                                            detail))
            else:
                written = json.dumps(value, ensure_ascii=False)
                items.append(Completion(written, written, detail))
    items = _filter(items, _unescape(place.prefix) if place.quoted else place.prefix)
    if not items and not explicit:
        return None
    return CompletionResult(place.start, place.prefix, items, "schema")

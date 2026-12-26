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
    from jsonschema import Draft202012Validator, exceptions as js_exceptions
    from jsonschema.validators import validator_for
    from referencing import Registry, Resource
    from referencing.exceptions import NoSuchResource, Unresolvable
    from referencing.jsonschema import DRAFT202012

    if not isinstance(schema, (dict, bool)):
        return refused(_('{path} is not a JSON Schema (an object)').format(path=_rel(root, schema_path)))
    cls = validator_for(schema, default=Draft202012Validator)
    try:
        cls.check_schema(schema)
    except js_exceptions.SchemaError as exc:
        return refused(_('{path} is not a valid JSON Schema: {error}').format(path=_rel(root, schema_path),
                                                                               error=exc.message))

    def retrieve(uri: str) -> Resource:
        parsed = urlparse(uri)
        if parsed.scheme != "file":
            raise NoSuchResource(ref=uri)
        try:
            contents = _read_json(root, Path(url2pathname(unquote(parsed.path))))
        except _Refused:
            raise NoSuchResource(ref=uri) from None
        return Resource.from_contents(contents, default_specification=DRAFT202012)

    real = schema_path.resolve()
    uri = real.as_uri()
    registry = Registry(retrieve=retrieve).with_resource(  # type: ignore[call-arg]
        uri, Resource.from_contents(schema, default_specification=DRAFT202012))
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

"""The relations of a Divengine Nodes database, drawn in ASCII (UI-independent).

Each reference (``addReference``, kept in the schemas' ``.references``) is drawn as two boxes: the
schema whose nodes point, with its fields and the property marked, and the schema pointed to, with
an arrow from the property to the id. Along the arrow: what a rename of the node pointed to does
(``update_cascade``) and what its deletion does (``delete_cascade``). The schemas in no reference are
listed after.

The fields are those of the stored nodes (a sample), so a schema with no nodes shows none.
"""

from __future__ import annotations

import textwrap
from dataclasses import dataclass
from pathlib import Path

from divide.i18n import _
from divide.run import nodesdb

MAX_FIELDS = 12
MIN_INNER = 14


@dataclass
class Box:
    title: str  # the schema and its count
    rows: list[str]  # inside the box
    mark: int = -1  # the row the arrow leaves from, or arrives at


def _schema_paths(schema: nodesdb.Schema) -> dict[str, int]:
    found: dict[str, int] = {}

    def walk(s: nodesdb.Schema) -> None:
        if s.path:
            found[s.path] = len(s.nodes)
        for child in s.children:
            walk(child)

    walk(schema)
    return found


def _count(counts: dict[str, int], schema: str) -> str:
    if schema not in counts:
        return _('not found')
    n = counts[schema]
    return _('1 node') if n == 1 else _('{count} nodes').format(count=n)


def _fields(database: Path, counts: dict[str, int], schema: str, cache: dict[str, list[str]]) -> list[str]:
    if schema not in cache:
        cache[schema] = nodesdb.fields(database, schema) if schema in counts else []
    return cache[schema]


def _shorten(names: list[str], keep: str | None) -> list[str]:
    """At most MAX_FIELDS rows, the marked one always kept."""
    if len(names) <= MAX_FIELDS:
        return names
    shown = names[:MAX_FIELDS - 1]
    if keep is not None and keep not in shown:
        shown[-1] = keep
    return shown + [_('... {count} more').format(count=len(names) - len(shown))]


def _source(database, counts, ref: nodesdb.Reference, cache) -> Box:
    names = list(_fields(database, counts, ref.schema, cache))
    if ref.property not in names:
        names.append(ref.property)  # no stored node has it yet: the reference still names it
    rows = _shorten(names, ref.property)
    return Box(f"{ref.schema}  ({_count(counts, ref.schema)})", rows, rows.index(ref.property))


def _target(database, counts, ref: nodesdb.Reference, cache) -> Box:
    rows = ["(id)"] + _shorten([n for n in _fields(database, counts, ref.foreign_schema, cache)], None)
    return Box(f"{ref.foreign_schema}  ({_count(counts, ref.foreign_schema)})", rows, 0)


def _labels(ref: nodesdb.Reference) -> tuple[str, str]:
    rename = _('rename: follows') if ref.update_cascade else _('rename: not followed')
    delete = _('delete: cascade') if ref.delete_cascade else _('delete: set null')
    return rename, delete


def _draw(left: Box, right: Box, above: str, below: str) -> list[str]:
    inner_l = max(MIN_INNER, max(len(r) for r in left.rows) + 2, len(left.title) - 4)
    inner_r = max(MIN_INNER, max(len(r) for r in right.rows), len(right.title) - 4)
    gap = max(len(above), len(below)) + 4
    # the right box starts so that its marked row is on the left box's marked row
    shift = left.mark - right.mark
    top_l, top_r = max(0, -shift), max(0, shift)
    height = max(top_l + len(left.rows), top_r + len(right.rows)) + 2
    width_l = inner_l + 4
    width = width_l + gap + inner_r + 4
    canvas = [[" "] * width for _ in range(height + 1)]

    def put(row: int, col: int, text: str) -> None:
        for i, ch in enumerate(text):
            if 0 <= col + i < width:
                canvas[row][col + i] = ch

    def box(top: int, col: int, inner: int, b: Box, arrow_out: bool) -> None:
        put(top, col, b.title)
        put(top + 1, col, "+" + "-" * (inner + 2) + "+")
        for i, text in enumerate(b.rows):
            line = "| " + text.ljust(inner) + " |"
            if arrow_out and i == b.mark:
                line = "| " + (text + " *").ljust(inner, "-") + "-+"
            put(top + 2 + i, col, line)
        put(top + 2 + len(b.rows), col, "+" + "-" * (inner + 2) + "+")

    box(top_l, 0, inner_l, left, True)
    box(top_r, width_l + gap, inner_r, right, False)
    row = top_l + 2 + left.mark
    put(row, width_l, "-" * (gap - 1) + ">")
    put(row - 1, width_l + 2, above)
    put(row + 1, width_l + 2, below)
    return ["".join(line).rstrip() for line in canvas]


def render(database: Path, name: str | None = None) -> str:
    """The relations of ``database`` as text; ``name`` is how the database is called (its folder)."""
    database = Path(database)
    tree = nodesdb.schemas(database)
    counts = _schema_paths(tree)
    refs = nodesdb.references(database)
    cache: dict[str, list[str]] = {}
    title = _('Relations of the database {name}').format(name=name or database.name)
    lines = [title, "=" * len(title), ""]
    if not refs:
        lines += textwrap.wrap(_('No references: no schema has a .references file (addReference writes it).'), 72)
    else:
        lines += textwrap.wrap(_('{count} references, from the .references files. An arrow goes from the property '
                       'that holds an id to the schema of that id.').format(count=len(refs)), 72)
    for ref in refs:
        lines.append("")
        above, below = _labels(ref)
        lines.extend(_draw(_source(database, counts, ref, cache), _target(database, counts, ref, cache),
                           above, below))
    linked = {r.schema for r in refs} | {r.foreign_schema for r in refs}
    # a schema that only groups linked ones (shop of shop/orders) says nothing more
    alone = [s for s in counts if s not in linked
             and not (counts[s] == 0 and any(x.startswith(s + "/") for x in linked))]
    if alone:
        lines += ["", _('In no reference:')]
        lines += [f"  {s}  ({_count(counts, s)})" for s in alone]
    return "\n".join(lines).rstrip() + "\n"

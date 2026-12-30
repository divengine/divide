"""A Divengine Nodes database, read and edited from its files (UI-independent).

Nodes keeps a database in a folder: each **schema** is a folder (schemas nest), and each **node** a
file named by its id that holds ``serialize($node)``. Next to the nodes, a schema has files of its own:
``.stats`` (a node with the count), ``.references``, ``.first``, ``.last``, the ``.index`` and
``.order`` folders, ``*.idx`` index files and ``<id>.lock`` lock files. This module:

- finds the databases of a project: the folders whose subfolders are schemas (a schema has Nodes' own
  ``.stats`` or ``.references``), outside ``vendor/``, ``node_modules/`` and hidden folders;
- lists a database's schemas and each schema's nodes, with its stats and references;
- lists a schema's own files, Nodes' artifacts (:func:`artifacts`): ``.stats``, ``.references``, each
  node's ``<id>.idx`` (where the node is indexed), the full-text index ``.index/`` (a folder per letter of
  each word, an entry per node in the word's folder) and the orders ``.order/<tag>/`` (a list linked by
  ``next`` / ``previous`` from ``.first`` to ``.last``), all read, never written;
- reads a node (:mod:`divide.run.phpser`), and writes one back under Nodes' own lock (an exclusive
  ``flock`` of ``<id>.lock``, as ``nodes::waitForNodeAndDo`` takes it), so a program using the
  database at the same time is not overwritten mid-write.

What a write does not do: run the program's triggers or indexers (closures that only the program
registers), so a search index of the program is not updated. Only nodes made of arrays and scalars are
written; a node holding a PHP object stays read-only.
"""

from __future__ import annotations

import os
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from divide.run import phpser

MARKERS = (".stats", ".references")  # files only Nodes writes in a schema
RESERVED = {".references", ".index", ".stats", ".first", ".last", ".lock", ".order"}
SKIP_DIRS = {"vendor", "node_modules", "__pycache__"}
LOCK_SUFFIX = ".lock"
INDEX_SUFFIX = ".idx"
LOCK_WAIT = 5.0  # seconds a write waits for a node locked by someone else


class NodesError(RuntimeError):
    pass


class NodeChanged(NodesError):
    """The node's file is not what was read: another program wrote it meanwhile."""


@dataclass
class Schema:
    path: str  # relative to the database, with "/"; "" is the database's own folder
    nodes: list[str] = field(default_factory=list)
    children: list["Schema"] = field(default_factory=list)


def is_schema(folder: Path) -> bool:
    return any((folder / m).is_file() for m in MARKERS)


def find_databases(root: Path, max_depth: int = 6) -> list[Path]:
    """The databases under ``root``: the folders (``DIV_NODES_ROOT``) whose subfolders include a schema.

    A database's own folder has none of Nodes' files; its top schemas do. A schema is not searched
    further (its subfolders are its subschemas).
    """
    found: list[Path] = []

    def subfolders(folder: Path) -> list[Path]:
        try:
            return sorted(e for e in folder.iterdir() if e.is_dir() and e.name not in SKIP_DIRS
                          and not e.name.startswith("."))
        except OSError:
            return []

    def walk(folder: Path, depth: int) -> None:
        subs = subfolders(folder)
        if any(is_schema(sub) for sub in subs):
            found.append(folder)
            return
        if depth < max_depth:
            for sub in subs:
                walk(sub, depth + 1)

    walk(Path(root), 0)
    out: list[Path] = []
    for folder in found:
        real = _root_by_references(folder, Path(root))
        if real not in out:
            out.append(real)
    return out


def _root_by_references(folder: Path, limit: Path) -> Path:
    """The real ``DIV_NODES_ROOT`` of a database found at ``folder``. A top schema with only subschemas
    and no nodes has none of Nodes' files, so the search stops one level too deep; but a reference names
    its schemas from the root (``shop/orders``), so a ``.references`` in ``.../shop/orders`` tells the
    root is two levels up."""
    try:
        holders = sorted(folder.rglob(".references"))[:20]
    except OSError:
        return folder
    for holder in holders:
        refs = _load(holder)
        for ref in refs if isinstance(refs, list) else []:
            for key in ("schema", "foreign_schema"):
                rel = str(ref.get(key, "")).strip("/") if isinstance(ref, dict) else ""
                parts = Path(rel).parts
                here = holder.parent
                if parts and here.parts[-len(parts):] == parts:
                    root = Path(*here.parts[:-len(parts)])
                    if root != folder and folder.is_relative_to(root) and root.is_relative_to(limit):
                        return root
    return folder


def node_ids(folder: Path) -> list[str]:
    """The nodes of a schema folder, as ``nodes::getIds`` lists them (and without lock files)."""
    ids = []
    try:
        entries = sorted(folder.iterdir(), key=lambda e: e.name)
    except OSError:
        return []
    names = {e.name for e in entries}
    for entry in entries:
        name = entry.name
        if entry.is_dir() or name in RESERVED:
            continue
        if name.endswith(INDEX_SUFFIX) and name[: -len(INDEX_SUFFIX)] in names:
            continue
        if name.endswith(LOCK_SUFFIX) and name[: -len(LOCK_SUFFIX)] in names:
            continue
        ids.append(name)
    return ids


def schemas(database: Path) -> Schema:
    """The schema tree of ``database``, each with its nodes."""
    database = Path(database)

    def build(folder: Path, rel: str) -> Schema:
        schema = Schema(rel, node_ids(folder))
        try:
            subs = sorted(e for e in folder.iterdir() if e.is_dir() and e.name not in RESERVED)
        except OSError:
            subs = []
        for sub in subs:
            schema.children.append(build(sub, f"{rel}/{sub.name}" if rel else sub.name))
        return schema

    return build(database, "")


@dataclass
class Artifact:
    """A file or folder of Nodes' own in a schema, as shown: ``path`` relative to the database (a file to
    open; "" for a folder that only groups)."""

    kind: str  # stats, references, node-index, index, word, entry, order, file
    label: str  # its name (an entry: its value and node)
    path: str = ""
    children: list["Artifact"] = field(default_factory=list)
    count: str = ""  # stats: the count; references, node-index, index, word, order: how many


def _load(path: Path) -> object | None:
    try:
        return phpser.loads(path.read_bytes())
    except (OSError, phpser.PhpSerializeError):
        return None


def _count(value: object) -> str:
    return str(value.get("count")) if isinstance(value, dict) and "count" in value else "?"


def artifacts(database: Path, schema: str) -> list[Artifact]:
    """Nodes' own files in ``schema`` (see the module's text); lock files are left out."""
    database = Path(database)
    folder = database / schema

    def rel(*parts: str) -> str:
        return "/".join(p for p in (schema, *parts) if p)

    found: list[Artifact] = []
    if (folder / ".stats").is_file():
        found.append(Artifact("stats", ".stats", rel(".stats"), count=_count(_load(folder / ".stats"))))
    if (folder / ".references").is_file():
        refs = _load(folder / ".references")
        found.append(Artifact("references", ".references", rel(".references"),
                              count=str(len(refs)) if isinstance(refs, list) else "?"))
    for name in (".first", ".last"):
        if (folder / name).is_file():
            found.append(Artifact("file", name, rel(name)))
    ids = set(node_ids(folder))
    try:
        entries = sorted(folder.iterdir(), key=lambda e: e.name)
    except OSError:
        entries = []
    for entry in entries:
        if entry.is_file() and entry.name.endswith(INDEX_SUFFIX) and entry.name[: -len(INDEX_SUFFIX)] in ids:
            value = _load(entry)
            places = value.get("indexes") if isinstance(value, dict) else None
            count = len(places) if isinstance(places, dict) else "?"
            found.append(Artifact("node-index", entry.name, rel(entry.name), count=str(count)))
    if (folder / ".index").is_dir():
        found.append(_index(folder / ".index", rel(".index")))
    if (folder / ".order").is_dir():
        for tag in sorted(e for e in (folder / ".order").iterdir() if e.is_dir()):
            found.append(_order(tag, rel(".order", tag.name)))
    return found


def _index(root: Path, rel: str) -> Artifact:
    """``.index/``: each word (its letters are the folders) with its entries, one per node."""
    words: list[Artifact] = []
    stack = [(root, "")]
    while stack:
        folder, word = stack.pop()
        try:
            entries = sorted(folder.iterdir(), key=lambda e: e.name)
        except OSError:
            continue
        files = [e for e in entries if e.is_file() and e.name not in RESERVED and not e.name.endswith(LOCK_SUFFIX)]
        if files and word:
            here = rel + "/" + "/".join(word)
            items = []
            for f in files:
                value = _load(f)
                node = value.get("id", f.name) if isinstance(value, dict) else f.name
                items.append(Artifact("entry", str(node), f"{here}/{f.name}"))
            words.append(Artifact("word", word, "", items, count=str(len(items))))
        for sub in [e for e in entries if e.is_dir()]:
            stack.append((sub, word + sub.name))
    words.sort(key=lambda a: a.label)
    return Artifact("index", ".index", "", words, count=str(len(words)))


def _order(folder: Path, rel: str) -> Artifact:
    """``.order/<tag>/``: the entries from ``.first`` following ``next`` (any left out, after them)."""
    entries = {e.name: _load(e) for e in folder.iterdir()
               if e.is_file() and e.name not in RESERVED and not e.name.endswith(LOCK_SUFFIX)}
    first = _load(folder / ".first")
    key = first.get("id") if isinstance(first, dict) else None
    ordered: list[str] = []
    while isinstance(key, str) and key in entries and key not in ordered:
        ordered.append(key)
        value = entries[key]
        key = value.get("next") if isinstance(value, dict) else None
    ordered += sorted(k for k in entries if k not in ordered)
    items = []
    for key in ordered:
        value = entries[key]
        label = f"{value.get('value')!s}  {value.get('id', key)}" if isinstance(value, dict) else key
        items.append(Artifact("entry", label, f"{rel}/{key}"))
    stats = _load(folder / ".stats")
    count = _count(stats) if stats is not None else str(len(items))
    return Artifact("order", f".order/{folder.name}", "", items, count=count)


def file_path(database: Path, rel: str) -> Path:
    """A file of the database by its relative path (never outside it)."""
    root = Path(database).resolve()
    path = (root / rel).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise NodesError(f"not a file of the database: {rel!r}")
    return path


def node_path(database: Path, schema: str, node_id: str) -> Path:
    if not node_id or node_id in RESERVED or any(c in node_id for c in '\\/:*?"<>|'):
        raise NodesError(f"not a node id: {node_id!r}")
    folder = (Path(database) / schema).resolve()
    if not folder.is_relative_to(Path(database).resolve()):
        raise NodesError(f"not a schema of the database: {schema!r}")
    return folder / node_id


def read_node(database: Path, schema: str, node_id: str) -> object:
    data = node_path(database, schema, node_id).read_bytes()
    return phpser.loads(data)


def read_special(database: Path, schema: str, name: str) -> object | None:
    """``.stats`` or ``.references`` of a schema, or None."""
    path = Path(database) / schema / name
    try:
        return phpser.loads(path.read_bytes())
    except (OSError, phpser.PhpSerializeError):
        return None


@contextmanager
def node_lock(path: Path, wait: float = LOCK_WAIT):
    """Nodes' lock of a node: an exclusive lock of ``<id>.lock``, waited for ``wait`` seconds."""
    lock = path.with_name(path.name + LOCK_SUFFIX)
    created = not lock.exists()
    handle = open(lock, "a+b")
    try:
        deadline = time.monotonic() + wait
        while True:
            try:
                _lock(handle)
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise NodesError(f"{path.name} is locked by another program")
                time.sleep(0.1)
        try:
            yield
        finally:
            _unlock(handle)
    finally:
        handle.close()
        if created:
            try:
                lock.unlink()  # Nodes removes its own lock files too, once done
            except OSError:
                pass


if sys.platform == "win32":  # pragma: no cover - Windows
    import msvcrt

    def _lock(handle) -> None:
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)

    def _unlock(handle) -> None:
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
else:
    import fcntl

    def _lock(handle) -> None:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _unlock(handle) -> None:
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def read_raw(database: Path, schema: str, node_id: str) -> bytes:
    return node_path(database, schema, node_id).read_bytes()


def write_node(database: Path, schema: str, node_id: str, value: object, wait: float = LOCK_WAIT,
               expected: bytes | None = None) -> bytes:
    """Writes ``value`` as the node, under Nodes' lock, replacing the file at once (a temporary file renamed).

    ``expected``: the bytes read when the node was opened; another content raises :class:`NodeChanged`
    (pass None to write anyway). Returns the bytes written.
    """
    path = node_path(database, schema, node_id)
    if not path.is_file():
        raise NodesError(f"no node {node_id!r} in {schema or '/'}")
    if not phpser.writable(value):
        raise NodesError("only arrays, strings, numbers, booleans and null are written back")
    data = phpser.dumps(value)
    with node_lock(path, wait):
        raw = path.read_bytes()
        if expected is not None and raw != expected:
            raise NodeChanged(f"{node_id} changed since it was read")
        if not phpser.writable(phpser.loads(raw)):
            raise NodesError("the node holds a PHP object: divide does not rewrite it")
        temp = path.with_name(f".{path.name}.divide-{os.getpid()}")
        temp.write_bytes(data)
        os.replace(temp, path)
    return data


def fields(database: Path, schema: str, sample: int = 50) -> list[str]:
    """The fields of the nodes stored in ``schema``, in order of appearance, from up to ``sample`` nodes:
    an array node's keys, an object node's public properties."""
    names: dict[str, None] = {}
    for node_id in node_ids(Path(database) / schema)[:sample]:
        try:
            value = read_node(database, schema, node_id)
        except (OSError, NodesError, phpser.PhpSerializeError):
            continue
        keys = value.keys() if isinstance(value, dict) else \
            value.properties.keys() if isinstance(value, phpser.PhpObject) else ()
        for key in keys:
            if isinstance(key, str) and "\0" not in key:  # a private or protected property is not a field
                names.setdefault(key, None)
    return list(names)


@dataclass(frozen=True)
class Reference:
    """A reference of Nodes (``addReference``): ``property`` of the nodes of ``schema`` holds ids of nodes
    of ``foreign_schema``."""

    schema: str
    property: str
    foreign_schema: str
    update_cascade: bool = True
    delete_cascade: bool = True


def references(database: Path) -> list[Reference]:
    """The references kept in the ``.references`` of a database's schemas (Nodes writes each one in both
    schemas), once each, in the order found."""
    found: dict[Reference, None] = {}

    def walk(schema: Schema) -> None:
        refs = read_special(database, schema.path, ".references") if schema.path else None
        for ref in refs if isinstance(refs, list) else []:
            if isinstance(ref, dict) and {"schema", "property", "foreign_schema"} <= ref.keys():
                found.setdefault(Reference(str(ref["schema"]), str(ref["property"]), str(ref["foreign_schema"]),
                                           bool(ref.get("update_cascade", True)),
                                           bool(ref.get("delete_cascade", True))), None)
        for child in schema.children:
            walk(child)

    walk(schemas(database))
    return list(found)

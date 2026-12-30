"""A Divengine Nodes database, read and edited from its files (UI-independent).

Nodes keeps a database in a folder: each **schema** is a folder (schemas nest), and each **node** a
file named by its id that holds ``serialize($node)``. Next to the nodes, a schema has files of its own:
``.stats`` (a node with the count), ``.references``, ``.first``, ``.last``, the ``.index`` and
``.order`` folders, ``*.idx`` index files and ``<id>.lock`` lock files. This module:

- finds the databases of a project: the folders whose subfolders are schemas (a schema has Nodes' own
  ``.stats`` or ``.references``), outside ``vendor/``, ``node_modules/`` and hidden folders;
- lists a database's schemas and each schema's nodes, with its stats and references;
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
    return found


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

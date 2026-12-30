"""Tools > Nodes: the Divengine Nodes databases of a project, their schemas and nodes, viewed and edited.

The window lists what :mod:`divide.run.nodesdb` finds in the project's folder (no PHP is run): each
database (the folder its program gives as ``DIV_NODES_ROOT``), its schemas (nested), each with its
count of nodes and its references to other schemas, its own files (Nodes' artifacts: stats,
references, each node's ``.idx``, the full-text index by word, the orders in their order), and the
nodes. Enter on a node opens it as JSON in an editor window of its own; F2 there writes it back to its
file, under Nodes' own lock, and asks before overwriting a node another program changed meanwhile. A
node holding a PHP object opens read-only (``"@class"`` names its class). Enter on one of Nodes' files
opens it as JSON, read-only. Ctrl+U, on the tree or in such a window, shows the file as it is stored:
PHP's ``serialize()`` text, read-only (a NUL byte shown as ``\0``). Ctrl+R reads the databases again.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from textual.app import ComposeResult
from textual.binding import Binding
from textual.widgets import Tree
from textual_vision.constants import Command

from divide.i18n import _
from divide.run import nodesdb, nodesdiagram, phpser
from divide.ui.dialogs import confirm, information
from divide.ui.ways import WaysTree
from divide.ui.windows import EditorWindow, TVWindow
from turboframe.ui.filter import Filtered

HINT = _('Enter open · Ctrl+U as stored · Ctrl+E relations · Space fold · Ctrl+R read the databases again')
NodeRef = tuple[Path, str, str]  # database, schema, node id


class NodesTree(WaysTree):
    def __init__(self) -> None:
        super().__init__()
        self.root.label = "nodes"


def schema_label(schema: nodesdb.Schema, database: Path) -> str:
    name = schema.path.rsplit("/", 1)[-1]
    text = f"{name} ({len(schema.nodes)})"
    refs = nodesdb.read_special(database, schema.path, ".references")
    if isinstance(refs, list):
        links = []
        for ref in refs:
            if isinstance(ref, dict) and ref.get("schema") == schema.path and "property" in ref:
                links.append(f"{ref['property']} -> {ref.get('foreign_schema', '?')}")
        if links:
            text += "  " + ", ".join(links)
    return text


def artifact_label(artifact: nodesdb.Artifact) -> str:
    """One of Nodes' files as a row: its name and what it holds."""
    name, count = artifact.label, artifact.count
    if artifact.kind == "stats":
        return f"{name}  " + _('count {count}').format(count=count)
    if artifact.kind == "node-index":
        return f"{name}  " + _('in {count} places').format(count=count)
    if artifact.kind == "index":
        return f"{name}  " + _('{count} words').format(count=count)
    if count:
        return f"{name} ({count})"
    return name


class NodesWindow(TVWindow):
    """The project's Nodes databases; Enter opens a node."""

    HINT = HINT
    BINDINGS = [Binding("ctrl+r", "reload", show=False), Binding("ctrl+u", "stored", show=False),
                Binding("ctrl+e", "relations", show=False)]

    def __init__(self, root: Path, number: int = 0) -> None:
        super().__init__(_('Nodes'), number=number)
        self.project_root = Path(root)
        self.nodes_tree = NodesTree()
        self.databases: list[Path] = []
        self.split_width: int | None = None  # set once the views of nodes open beside it

    def compose_content(self) -> ComposeResult:
        yield Filtered(self.nodes_tree)

    @property
    def lines(self) -> list[str]:
        """The rows shown, as plain text indented by depth (for tests)."""
        return ["  " * (len(line.path) - 1) + str(line.path[-1].label) for line in self.nodes_tree._tree_lines]

    def action_reload(self) -> None:
        self.app.run_worker(self.reload(), group="nodes", exclusive=True)

    async def reload(self) -> None:
        found = await asyncio.to_thread(self._read)
        self.show(found)

    def _read(self) -> list[tuple[Path, nodesdb.Schema]]:
        return [(db, nodesdb.schemas(db)) for db in nodesdb.find_databases(self.project_root)]

    def show(self, found: list[tuple[Path, nodesdb.Schema]]) -> None:
        tree = self.nodes_tree
        keep = tree.cursor_line
        tree.clear()
        self.databases = [db for db, _tree in found]
        title = _('Nodes: {count}').format(count=len(found)) if found else _('Nodes')
        self.title = title
        self.call_after_refresh(lambda: setattr(self, "title", title))  # once the frame is drawn
        if not found:
            tree.root.add_leaf(_('(no Divengine Nodes database found in the project\'s folder)'))
            return
        for db, top in found:
            try:
                name = db.relative_to(self.project_root).as_posix() or "."
            except ValueError:
                name = str(db)
            node = tree.root.add(_('Database {name}').format(name=name), ("database", db), expand=True)
            for schema in top.children:
                self._add_schema(node, db, schema)
        tree._tree_lines  # noqa: B018 - lays the lines out now
        tree.cursor_line = min(max(keep, 0), max(tree.last_line, 0))

    def _add_schema(self, parent, db: Path, schema: nodesdb.Schema) -> None:
        node = parent.add(schema_label(schema, db), ("schema", db, schema.path), expand=False)
        own = nodesdb.artifacts(db, schema.path)
        if own:
            group = node.add(_("Nodes' files ({count})").format(count=len(own)), None, expand=False)
            for artifact in own:
                self._add_artifact(group, db, artifact)
        for child in schema.children:
            self._add_schema(node, db, child)
        for node_id in schema.nodes:
            node.add_leaf(node_id, ("node", db, schema.path, node_id))

    def _add_artifact(self, parent, db: Path, artifact: nodesdb.Artifact) -> None:
        data = ("file", db, artifact.path) if artifact.path else None
        label = artifact_label(artifact)
        if artifact.children:
            node = parent.add(label, data, expand=False)
            for child in artifact.children:
                self._add_artifact(node, db, child)
        else:
            parent.add_leaf(label, data)

    def reveal_schema(self, database: Path, schema: str) -> bool:
        """Unfolds the way to ``schema`` of ``database`` and puts the cursor on it; False when not listed."""
        target = ("schema", Path(database).resolve(), schema)

        def find(node):
            data = node.data
            if isinstance(data, tuple) and data[0] == "schema" and (Path(data[1]).resolve(), data[2]) == target[1:]:
                return node
            for child in node.children:
                hit = find(child)
                if hit is not None:
                    return hit
            return None

        hit = find(self.nodes_tree.root)
        if hit is None:
            return False
        parent = hit.parent
        while parent is not None:
            parent.expand()
            parent = parent.parent
        hit.expand()
        self.nodes_tree._tree_lines  # noqa: B018 - lays the lines out now
        self.nodes_tree.move_cursor(hit)
        return True

    def on_tree_node_selected(self, event: Tree.NodeSelected) -> None:
        event.stop()
        data = event.node.data
        if isinstance(data, tuple) and data[0] in ("schema", "database"):
            event.node.toggle()
        elif isinstance(data, tuple) and data[0] == "node":
            self.app.run_worker(self.app.open_node(*data[1:]))  # type: ignore[attr-defined]
        elif isinstance(data, tuple):
            self.app.run_worker(self.app.open_nodes_file(*data[1:]))  # type: ignore[attr-defined]
        elif event.node.allow_expand:
            event.node.toggle()

    def action_stored(self) -> None:
        node = self.nodes_tree.cursor_node
        data = node.data if node is not None else None
        if isinstance(data, tuple) and data[0] not in ("schema", "database"):
            rel = "/".join(p for p in (data[2], data[3]) if p) if data[0] == "node" else data[2]
            self.app.run_worker(self.app.open_stored(data[1], rel))  # type: ignore[attr-defined]


    def database_at_cursor(self) -> Path | None:
        """The database of the row under the cursor, else the first one."""
        node = self.nodes_tree.cursor_node
        data = node.data if node is not None else None
        if isinstance(data, tuple) and len(data) > 1:
            return Path(data[1])
        return self.databases[0] if self.databases else None

    def action_relations(self) -> None:
        database = self.database_at_cursor()
        if database is None:
            self.app.notify(_('No Divengine Nodes database in the project'), timeout=3)
            return
        self.app.run_worker(self.app.open_nodes_relations(database))  # type: ignore[attr-defined]


def node_text(value: object) -> str:
    return json.dumps(phpser.to_json_value(value), indent=2, ensure_ascii=False) + "\n"


def stored_text(raw: bytes) -> str:
    """A file as stored, for the screen: its UTF-8 text, a NUL byte (of a private property) as ``\\0``."""
    return raw.decode("utf-8", "replace").replace("\0", "\\0")


class NodesTextWindow(EditorWindow):
    """A file of a Nodes database shown as text: ``view`` "json" (decoded) or "stored" (as it is).
    Ctrl+U shows the file as stored (over the editor's own Ctrl+U, deleting to the start of the line)."""

    BINDINGS = [Binding("ctrl+u", "stored", show=False, priority=True)]

    def __init__(self, database: Path, rel: str, view: str, title: str, text: str, *, read_only: bool = True,
                 number: int = 0) -> None:
        self.database, self.rel, self.view = Path(database), rel, view
        self.node_title = title
        super().__init__(None, number=number)
        if view == "json":
            self.editor.lang = "json"
        else:
            self.editor.lang = None
            self.editor.soft_wrap = view == "stored"  # serialize() writes one line; a diagram must not wrap
        self.editor._set_language()
        self.editor.load_text(text)
        self.saved_text = self.editor.text
        self.editor.read_only = read_only

    @property
    def display_name(self) -> str:
        return getattr(self, "node_title", "") or super().display_name

    def action_stored(self) -> None:
        if self.view == "json":  # a node or a file; a diagram has no stored form
            self.app.run_worker(self.app.open_stored(self.database, self.rel))  # type: ignore[attr-defined]


class NodeWindow(NodesTextWindow):
    """A node of a Nodes database as JSON; saving writes it back to its file."""

    def __init__(self, ref: NodeRef, raw: bytes, value: object, title: str, number: int = 0) -> None:
        self.node_ref = ref
        self.node_raw = raw
        rel = "/".join(p for p in (ref[1], ref[2]) if p)
        super().__init__(ref[0], rel, "json", title, node_text(value), read_only=not phpser.writable(value),
                         number=number)


class NodesMixin:
    """Tools > Nodes (mixed into the Divide app)."""

    def nodes_window(self) -> NodesWindow | None:
        return next((w for w in self.windows() if isinstance(w, NodesWindow)), None)  # type: ignore[attr-defined]

    def node_window(self, ref: NodeRef) -> NodeWindow | None:
        return next((w for w in self.windows() if isinstance(w, NodeWindow) and w.node_ref == ref), None)  # type: ignore[attr-defined]

    async def open_nodes(self) -> NodesWindow:
        window = self.nodes_window()
        if window is None:
            window = NodesWindow(self.root, number=self.free_number())  # type: ignore[attr-defined]
            self._insert(window)  # type: ignore[attr-defined]
        else:
            self.raise_window(window)  # type: ignore[attr-defined]
        await window.reload()
        window.nodes_tree.focus()
        return window

    async def open_nodes_at(self, database: Path, schema: str) -> NodesWindow:
        """Tools > Nodes with ``schema`` of ``database`` unfolded and under the cursor (from the debugger)."""
        window = await self.open_nodes()
        if not window.reveal_schema(database, schema):
            self.notify(_('{schema} is not among the databases of the project').format(schema=schema), timeout=4)  # type: ignore[attr-defined]
        return window

    async def open_node(self, database: Path, schema: str, node_id: str) -> NodeWindow | None:
        ref = (Path(database), schema, node_id)
        window = self.node_window(ref)
        if window is not None:
            self._show_editor(window)  # type: ignore[attr-defined]
            return window
        try:
            raw = nodesdb.read_raw(*ref)
            value = phpser.loads(raw)
        except (OSError, nodesdb.NodesError, phpser.PhpSerializeError) as exc:
            await self.run_dialog(information(_('Nodes'), _('The node cannot be read: {error}').format(error=exc)))  # type: ignore[attr-defined]
            return None
        title = f"Nodes: {schema}/{node_id}"
        if not phpser.writable(value):
            title += " " + _('(read-only: a PHP object)')
        window = NodeWindow(ref, raw, value, title, number=self.free_number())  # type: ignore[attr-defined]
        self.place_editor(window)  # type: ignore[attr-defined]
        self._beside_nodes(window)
        self._show_editor(window)  # type: ignore[attr-defined]
        return window

    def _beside_nodes(self, window: NodesTextWindow) -> None:
        """A node or a file opens to the right of the Nodes window, which keeps the left part of its place
        (two fifths, once: every view opens in the same place), so both are seen."""
        nodes = self.nodes_window()
        if nodes is None or nodes.zoomed:
            return
        left = int(nodes.styles.offset.x.value) if nodes.styles.offset.x else 0
        total = (self.desktop.size.width or 80) - left  # type: ignore[attr-defined]
        if nodes.split_width is None:
            if total - max(30, total * 2 // 5) < 30:
                return  # too narrow to share: the view opens over it
            nodes.split_width = max(30, total * 2 // 5)
            nodes.styles.width = nodes.split_width
        window.styles.offset = (left + nodes.split_width, 0)
        window.styles.width = total - nodes.split_width
        window.styles.height = "100%"

    def nodes_view(self, database: Path, rel: str, view: str) -> NodesTextWindow | None:
        return next((w for w in self.windows() if isinstance(w, NodesTextWindow)  # type: ignore[attr-defined]
                     and (w.database, w.rel, w.view) == (Path(database), rel, view)), None)

    async def open_nodes_file(self, database: Path, rel: str) -> NodesTextWindow | None:
        """One of Nodes' own files (stats, references, an index or order entry) as JSON, read-only."""
        window = self.nodes_view(database, rel, "json")
        if window is None:
            try:
                value = phpser.loads(nodesdb.file_path(database, rel).read_bytes())
            except (OSError, nodesdb.NodesError, phpser.PhpSerializeError) as exc:
                await self.run_dialog(information(_('Nodes'), _('The file cannot be read: {error}').format(error=exc)))  # type: ignore[attr-defined]
                return None
            window = NodesTextWindow(database, rel, "json", f"Nodes: {rel}", node_text(value),
                                     number=self.free_number())  # type: ignore[attr-defined]
            self.place_editor(window)  # type: ignore[attr-defined]
            self._beside_nodes(window)
        self._show_editor(window)  # type: ignore[attr-defined]
        return window

    async def open_stored(self, database: Path, rel: str) -> NodesTextWindow | None:
        """A node or one of Nodes' files as it is stored (PHP's serialize() text), read-only."""
        window = self.nodes_view(database, rel, "stored")
        if window is None:
            try:
                raw = nodesdb.file_path(database, rel).read_bytes()
            except (OSError, nodesdb.NodesError) as exc:
                await self.run_dialog(information(_('Nodes'), _('The file cannot be read: {error}').format(error=exc)))  # type: ignore[attr-defined]
                return None
            title = f"Nodes: {rel} " + _('(as stored)')
            window = NodesTextWindow(database, rel, "stored", title, stored_text(raw), number=self.free_number())  # type: ignore[attr-defined]
            self.place_editor(window)  # type: ignore[attr-defined]
            self._beside_nodes(window)
        self._show_editor(window)  # type: ignore[attr-defined]
        return window

    async def open_nodes_relations(self, database: Path) -> NodesTextWindow:
        """The relations of a database drawn in ASCII (divide.run.nodesdiagram), read-only; opened again, it
        is drawn again from the files."""
        try:
            name = Path(database).relative_to(self.root).as_posix() or "."  # type: ignore[attr-defined]
        except ValueError:
            name = str(database)
        text = await asyncio.to_thread(nodesdiagram.render, database, name)
        window = self.nodes_view(database, "", "relations")
        if window is None:
            window = NodesTextWindow(database, "", "relations", _('Nodes: relations of {name}').format(name=name),
                                     text, number=self.free_number())  # type: ignore[attr-defined]
            self.place_editor(window)  # type: ignore[attr-defined]
            self._beside_nodes(window)
        else:
            window.editor.read_only = False
            window.editor.load_text(text)
            window.saved_text = window.editor.text
            window.editor.read_only = True
        self._show_editor(window)  # type: ignore[attr-defined]
        return window

    async def save_node(self, window: NodeWindow) -> bool:
        """F2 in a node's window: its JSON written back to the node's file."""
        try:
            value = json.loads(window.editor.text)
        except ValueError as exc:
            await self.run_dialog(information(_('Save'), _('The node is not valid JSON: {error}').format(error=exc)))  # type: ignore[attr-defined]
            return False
        try:
            try:
                raw = await asyncio.to_thread(nodesdb.write_node, *window.node_ref, value, expected=window.node_raw)
            except nodesdb.NodeChanged:
                question = confirm(_('Save'), _('Another program changed {node} since it was opened. Overwrite it?')
                                   .format(node=window.node_ref[2]))
                if await self.run_dialog(question) != Command.YES:  # type: ignore[attr-defined]
                    return False
                raw = await asyncio.to_thread(nodesdb.write_node, *window.node_ref, value, expected=None)
        except (OSError, nodesdb.NodesError) as exc:
            await self.run_dialog(information(_('Save'), str(exc)))  # type: ignore[attr-defined]
            return False
        window.node_raw = raw
        window.saved_text = window.editor.text
        window.refresh_indicator()
        self.notify(_('Saved {name}').format(name=window.display_name), timeout=2)  # type: ignore[attr-defined]
        return True

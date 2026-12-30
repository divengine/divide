"""Tools > Nodes: the Divengine Nodes databases of a project, their schemas and nodes, viewed and edited.

The window lists what :mod:`divide.run.nodesdb` finds in the project's folder (no PHP is run): each
database (the folder its program gives as ``DIV_NODES_ROOT``), its schemas (nested), each with its
count of nodes and its references to other schemas, and the nodes. Enter on a node opens it as JSON
in an editor window of its own; F2 there writes it back to its file, under Nodes' own lock, and asks
before overwriting a node another program changed meanwhile. A node holding a PHP object opens
read-only (``"@class"`` names its class). Ctrl+R reads the databases again.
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
from divide.run import nodesdb, phpser
from divide.ui.dialogs import confirm, information
from divide.ui.ways import WaysTree
from divide.ui.windows import EditorWindow, TVWindow
from turboframe.ui.filter import Filtered

HINT = _('Enter open the node · Space fold · Ctrl+R read the databases again')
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


class NodesWindow(TVWindow):
    """The project's Nodes databases; Enter opens a node."""

    HINT = HINT
    BINDINGS = [Binding("ctrl+r", "reload", show=False)]

    def __init__(self, root: Path, number: int = 0) -> None:
        super().__init__(_('Nodes'), number=number)
        self.project_root = Path(root)
        self.nodes_tree = NodesTree()
        self.databases: list[Path] = []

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
            node = tree.root.add(_('Database {name}').format(name=name), None, expand=True)
            for schema in top.children:
                self._add_schema(node, db, schema)
        tree._tree_lines  # noqa: B018 - lays the lines out now
        tree.cursor_line = min(max(keep, 0), max(tree.last_line, 0))

    def _add_schema(self, parent, db: Path, schema: nodesdb.Schema) -> None:
        node = parent.add(schema_label(schema, db), None, expand=False)
        for child in schema.children:
            self._add_schema(node, db, child)
        for node_id in schema.nodes:
            node.add_leaf(node_id, (db, schema.path, node_id))

    def on_tree_node_selected(self, event: Tree.NodeSelected) -> None:
        event.stop()
        data = event.node.data
        if isinstance(data, tuple):
            self.app.run_worker(self.app.open_node(*data))  # type: ignore[attr-defined]
        elif event.node.allow_expand:
            event.node.toggle()


def node_text(value: object) -> str:
    return json.dumps(phpser.to_json_value(value), indent=2, ensure_ascii=False) + "\n"


class NodeWindow(EditorWindow):
    """A node of a Nodes database as JSON; saving writes it back to its file."""

    def __init__(self, ref: NodeRef, raw: bytes, value: object, title: str, number: int = 0) -> None:
        self.node_ref = ref
        self.node_raw = raw
        self.node_title = title
        writable = phpser.writable(value)
        super().__init__(None, number=number)
        self.editor.lang = "json"
        self.editor._set_language()
        self.editor.load_text(node_text(value))
        self.saved_text = self.editor.text
        self.editor.read_only = not writable

    @property
    def display_name(self) -> str:
        return getattr(self, "node_title", "") or super().display_name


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

    def _beside_nodes(self, window: NodeWindow) -> None:
        """The node opens to the right of the Nodes window, which keeps the left part of its place, so both
        are seen."""
        nodes = self.nodes_window()
        if nodes is None or nodes.zoomed:
            return
        left = int(nodes.styles.offset.x.value) if nodes.styles.offset.x else 0
        width = nodes.size.width or (self.desktop.size.width or 80) - left  # type: ignore[attr-defined]
        tree_width = max(30, width * 2 // 5)
        if width - tree_width < 30:
            return  # too narrow to share: the node opens over it
        nodes.styles.width = tree_width
        window.styles.offset = (left + tree_width, 0)
        window.styles.width = width - tree_width
        window.styles.height = "100%"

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

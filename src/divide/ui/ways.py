"""Tools > Ways: the control points of a project that uses Divengine Ways, read from its code.

The window lists what :mod:`divide.run.ways` finds in the project's PHP files (never run):

- **Ways**: each pattern with its methods and its controller (``home@Contact``, a closure), its id
  and rules; a pattern computed at run time is marked ``dynamic``;
- **Controllers**: the classes that declare themselves with Ways' comment properties (``#id``,
  ``#listen``), and whether a ``ways::register`` names them;
- **Hooks** and **Rules**.

Enter on a way goes to its controller's code when it is known (a closure, a method of a registered
class), else to where the way is listened; below each way, its two places. What only a run registers
is for the debugger. Ctrl+R reads the project again.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.widgets import Tree
from textual.widgets.tree import TreeNode
from textual_vision.constants import OptionFlag
from textual_vision.group import TVViewMixin

from divide.i18n import _
from divide.run import ways as ways_mod
from divide.ui.windows import TVWindow
from turboframe.ui.filter import Filtered, FilteredTree

HINT = _('Enter go to the code · Space fold · Ctrl+R read the project again')
Place = tuple[str, int]  # a file relative to the project, and a line from 1


class WaysTree(FilteredTree, Tree[object], TVViewMixin):
    ICON_NODE = "► "
    ICON_NODE_EXPANDED = "▼ "
    BINDINGS = [
        Binding("right", "unfold", "Unfold", show=False),
        Binding("left", "fold", "Fold", show=False),
    ]
    DEFAULT_CSS = """
    WaysTree { background: $divide-editor-bg; color: $divide-editor-text; scrollbar-size: 0 0; padding: 0; }
    WaysTree > .tree--guides, WaysTree > .tree--guides-hover, WaysTree > .tree--guides-selected {
        color: $divide-editor-gutter;
    }
    WaysTree > .tree--cursor, WaysTree:focus > .tree--cursor {
        color: $divide-editor-selection; background: $divide-editor-selection-bg; text-style: none;
    }
    WaysTree > .tree--highlight, WaysTree > .tree--highlight-line { background: $divide-editor-bg; }
    """

    def __init__(self) -> None:
        super().__init__("ways")
        self.show_root = False
        self.auto_expand = False  # Enter goes to the code; Space and the arrows fold
        self.guide_depth = 2
        self.tv_options = OptionFlag.SELECTABLE

    def filter_text_of(self, node) -> str:
        return str(node.label)

    def render_label(self, node, base_style, style):
        if node.allow_expand:
            prefix = (self.ICON_NODE_EXPANDED if node.is_expanded else self.ICON_NODE, base_style)
        else:
            prefix = ("  ", base_style)
        return Text.assemble(prefix, (str(node.label), base_style + style))

    def action_unfold(self) -> None:
        node = self.cursor_node
        if node is not None and node.allow_expand:
            if node.is_expanded and node.children:
                self.move_cursor(node.children[0])
            else:
                node.expand()

    def action_fold(self) -> None:
        node = self.cursor_node
        if node is None:
            return
        if node.allow_expand and node.is_expanded:
            node.collapse()
        elif node.parent is not None and node.parent is not self.root:
            self.move_cursor(node.parent)

    async def _on_click(self, event: events.Click) -> None:
        meta = event.style.meta
        if event.button == 1 and "line" in meta and not meta.get("toggle", False):
            event.prevent_default()
            self.cursor_line = meta["line"]
            if event.chain >= 2:
                self.action_select_cursor()


def way_label(way: ways_mod.Way) -> str:
    methods = "|".join(way.methods) if way.methods else "?"
    text = f"{methods:<6} {way.pattern}  -> {way.controller}"
    if way.id and way.id != way.controller and not way.controller.startswith(f"{way.id}@"):
        text += f"  #{way.id}"
    if way.rules:
        text += "  [" + ", ".join(way.rules) + "]"
    if way.dynamic:
        text += "  " + _('(dynamic)')
    return text


def place_label(kind: str, place: Place) -> str:
    return f"{kind}: {place[0]}:{place[1]}"


class WaysWindow(TVWindow):
    """The project's ways, controllers, hooks and rules; Enter goes to the code."""

    HINT = HINT
    BINDINGS = [Binding("ctrl+r", "reload", show=False)]

    def __init__(self, root: Path, number: int = 0) -> None:
        super().__init__(_('Ways'), number=number)
        self.project_root = Path(root)
        self.ways_tree = WaysTree()
        self.index: ways_mod.Index | None = None
        self.folded: set[str] = set()

    def compose_content(self) -> ComposeResult:
        yield Filtered(self.ways_tree)

    @property
    def lines(self) -> list[str]:
        """The rows shown, as plain text indented by depth (for tests)."""
        return ["  " * (len(line.path) - 1) + str(line.path[-1].label) for line in self.ways_tree._tree_lines]

    def action_reload(self) -> None:
        self.app.run_worker(self.reload(), group="ways", exclusive=True)

    async def reload(self) -> None:
        index = await asyncio.to_thread(ways_mod.scan, self.project_root)
        self.show(index)

    def show(self, index: ways_mod.Index) -> None:
        self.index = index
        tree = self.ways_tree
        keep = tree.cursor_line
        tree.clear()
        title = _('Ways: {count}').format(count=len(index.ways)) if index.uses_ways else _('Ways')
        self.title = title
        # a window just inserted has no frame yet: its title is given again once it is drawn
        self.call_after_refresh(lambda: setattr(self, "title", title))
        if not index.uses_ways:
            tree.root.add_leaf(_('(no use of Divengine Ways found in the project\'s PHP files)'))
            return
        ways = self._group(tree.root, "ways", _('Ways ({count})').format(count=len(index.ways)))
        for way in index.ways:
            declared = (way.file, way.line)
            code = (way.target_file, way.target_line) if way.target_file and way.target_line else None
            node = ways.add(way_label(way), code or declared, expand=False)
            node.add_leaf(place_label(_('listened at') if way.source == "listen" else _('declared at'), declared), declared)
            if code is not None and code != declared:
                node.add_leaf(place_label(_('code'), code), code)
            elif way.target_file and code is None:
                node.add_leaf(_('code: {file} (method not found)').format(file=way.target_file), (way.target_file, 1))
        if index.controllers:
            group = self._group(tree.root, "controllers", _('Controllers ({count})').format(count=len(index.controllers)))
            for c in index.controllers:
                where = ", ".join(f"{f}:{n}" for f, n in c.registered) if c.registered else _('not registered')
                group.add_leaf(f"{c.id}  {c.class_name}  {c.file}  ({where})", (c.file, c.line))
        if index.hooks:
            group = self._group(tree.root, "hooks", _('Hooks ({count})').format(count=len(index.hooks)))
            for h in index.hooks:
                group.add_leaf(f"{h.moment}  {h.controller}  {h.file}:{h.line}", (h.file, h.line))
        if index.rules:
            group = self._group(tree.root, "rules", _('Rules ({count})').format(count=len(index.rules)))
            for r in index.rules:
                group.add_leaf(f"{r.name}  {r.file}:{r.line}", (r.file, r.line))
        unlinked = [r for r in index.registers if r.controller is None]
        if unlinked:
            group = self._group(tree.root, "registers", _('Registered files not found ({count})').format(count=len(unlinked)))
            for r in unlinked:
                group.add_leaf(f"{r.path}  {r.file}:{r.line}" + ("  " + _('(dynamic)') if r.dynamic else ""), (r.file, r.line))
        tree._tree_lines  # noqa: B018 - lays the lines out now
        tree.cursor_line = min(max(keep, 0), max(tree.last_line, 0))

    def _group(self, root: TreeNode, key: str, label: str) -> TreeNode:
        return root.add(label, key, expand=key not in self.folded)

    def on_tree_node_collapsed(self, event: Tree.NodeCollapsed) -> None:
        if isinstance(event.node.data, str):
            self.folded.add(event.node.data)

    def on_tree_node_expanded(self, event: Tree.NodeExpanded) -> None:
        if isinstance(event.node.data, str):
            self.folded.discard(event.node.data)

    def on_tree_node_selected(self, event: Tree.NodeSelected) -> None:
        event.stop()
        data = event.node.data
        if isinstance(data, tuple):
            self.go(data)
        elif event.node.allow_expand:
            event.node.toggle()

    def go(self, place: Place) -> None:
        """Opens the file at ``place`` with the bar on its line."""
        path = (self.project_root / place[0]).resolve()
        start = offset_of_line(path, place[1])
        self.app.goto_location(path, start, start)  # type: ignore[attr-defined]


def offset_of_line(path: Path, line: int) -> int:
    """Where line ``line`` (from 1) of ``path`` starts, as a character offset of its text."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
    except OSError:
        return 0
    offset = 0
    for number, row in enumerate(text.split("\n"), 1):
        if number >= line:
            break
        offset += len(row) + 1
    return offset


class WaysMixin:
    """Tools > Ways (mixed into the Divide app)."""

    def ways_window(self) -> WaysWindow | None:
        return next((w for w in self.windows() if isinstance(w, WaysWindow)), None)  # type: ignore[attr-defined]

    async def open_ways(self) -> WaysWindow:
        window = self.ways_window()
        if window is None:
            window = WaysWindow(self.root, number=self.free_number())  # type: ignore[attr-defined]
            self._insert(window)  # type: ignore[attr-defined]
        else:
            self.raise_window(window)  # type: ignore[attr-defined]
        await window.reload()
        window.ways_tree.focus()
        return window

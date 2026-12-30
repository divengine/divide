"""Debug > Divengine: what the Divengine libraries hold where the program stopped.

A debugger window like Watches and the Call stack, refreshed with them each time the program
pauses. For each Divengine library loaded at that point (Ways and Nodes, see :mod:`divide.run.libs`)
it shows what the library holds in its own terms:

- Ways: the way being run, the controllers run so far, the ways listened to with their controllers,
  the hooks and the rules;
- Nodes: its version and ``DIV_NODES_ROOT``, and each ``nodes`` instance the paused frame reaches
  (by the names that reach it), its schema, its triggers and its indexers.

Enter on a line with a place opens that code; on a Nodes instance, Tools > Nodes at its schema.
"""

from __future__ import annotations

from pathlib import Path

from divide.i18n import _
from divide.run import libs
from divide.run.dbgp import DebugError
from turboframe.ui.debugwindows import ListWindow, debug_css


class DivengineWindow(ListWindow):
    """The Divengine libraries of the paused program, line by line; Enter goes to a line's code."""

    DEFAULT_CSS = debug_css("DivengineWindow")
    HINT = _('Enter go to the code · refreshed each time the program pauses')

    def __init__(self, number: int = 0) -> None:
        super().__init__(_('Divengine'), number=number)
        self.places: list[object] = []  # a libs.Place, a ("schema", database, schema), or None

    def empty_text(self) -> str:
        return _('(not running)')

    def show_rows(self, rows: list[tuple[str, object]]) -> None:
        self.places = [place for _text, place in rows]
        self.show([text for text, _place in rows])

    def activate(self, index: int) -> None:
        if not 0 <= index < len(self.places):
            return
        place = self.places[index]
        if isinstance(place, libs.Place):
            self.app.run_worker(self.app.open_place(place.file, place.line), group="debug-view")  # type: ignore[attr-defined]
        elif isinstance(place, tuple) and place[0] == "schema":
            self.app.run_worker(self.app.open_nodes_at(place[1], place[2]), group="debug-view")  # type: ignore[attr-defined]


def _where(place: libs.Place | None, root: Path) -> str:
    if place is None:
        return ""
    try:
        name = place.file.resolve().relative_to(root.resolve()).as_posix()
    except (ValueError, OSError):
        name = place.file.name
    return f"  {name}:{place.line}"


def ways_rows(found: libs.WaysRuntime, root: Path) -> list[tuple[str, libs.Place | None]]:
    """The lines of Ways' section."""
    rows: list[tuple[str, libs.Place | None]] = []
    head = f"Ways {found.version}" if found.version else "Ways"
    rows.append((f"── {head} ──", None))
    if found.legacy:
        rows.append((_('(an older Ways: hooks, rules and the current way need Ways 2.6, ways::getRegistry())'), None))
    else:
        rows.append((_('current way: {way}').format(way=found.current_way or _('(none yet)')), None))
        rows.append((_('executions: {count}').format(count=found.executions or 0)
                     + ("   " + _('done: {names}').format(names=", ".join(found.done)) if found.done else ""), None))
    for way in found.ways:
        rows.append((f"{way.method:<6} {way.way}  -> {way.controller}{_where(way.code, root)}", way.code))
    for hook in found.hooks:
        rows.append((_('hook {moment}: {controller}').format(moment=hook.moment, controller=hook.controller)
                     + _where(hook.code, root), hook.code))
    for rule in found.rules:
        rows.append((_('rule {name}').format(name=rule.name) + _where(rule.code, root), rule.code))
    return rows


def nodes_rows(found: libs.NodesRuntime, root: Path) -> list[tuple[str, object]]:
    """The lines of Nodes' section."""
    rows: list[tuple[str, object]] = []
    head = f"Nodes {found.version}" if found.version else "Nodes"
    rows.append((f"── {head} ──", None))
    if found.root is not None:
        where = found.root_path
        try:
            shown = where.relative_to(root.resolve()).as_posix() if where is not None else found.root
        except ValueError:
            shown = str(where)
        rows.append((_('DIV_NODES_ROOT: {root}').format(root=shown or ".")
                     + ("" if where is not None else "  " + _('(not a folder)')), None))
    if found.log:
        rows.append((_('log: on'), None))
    if not found.instances:
        rows.append((_('(no nodes instance reachable from this frame)'), None))
    for instance in found.instances:
        target = ("schema", found.root_path, instance.schema) if found.root_path and instance.schema else None
        rows.append((f"{', '.join(instance.names)}  " + _('schema {schema}').format(schema=instance.schema or "?"), target))
        for t in instance.triggers:
            rows.append(("  " + _('trigger {event}').format(event=t.event) + _where(t.code, root), t.code))
        for ix in instance.indexers:
            into = ix.index_schema or f"{ix.schema or instance.schema}/.index"
            rows.append(("  " + _('indexer {name} -> {index}').format(name=ix.name, index=into) + _where(ix.code, root), ix.code))
    return rows


class DivengineMixin:
    """Debug > Divengine (mixed into the Divide app)."""

    def divengine_window(self) -> DivengineWindow | None:
        return next((w for w in self.windows() if isinstance(w, DivengineWindow)), None)  # type: ignore[attr-defined]

    def show_divengine(self) -> None:
        window = self.divengine_window()
        if window is None:
            window = DivengineWindow(number=self.free_number())  # type: ignore[attr-defined]
            self._bottom_window(window, side="full")  # type: ignore[attr-defined]
            self.run_worker(self.refresh_divengine(), group="debug-view")  # type: ignore[attr-defined]
        self.raise_window(window)  # type: ignore[attr-defined]

    async def refresh_divengine(self) -> None:
        window = self.divengine_window()
        if window is None:
            return
        session = self.session if self.paused else None  # type: ignore[attr-defined]
        if session is None:
            window.show_rows([])
            return
        base = session.script.parent if getattr(session, "script", None) else self.root  # type: ignore[attr-defined]
        rows: list[tuple[str, object]] = []
        try:
            found = await libs.ways_runtime(session, base, self.debug_frame)  # type: ignore[attr-defined]
        except DebugError:
            found = None
        if found is not None:
            rows += ways_rows(found, self.root)  # type: ignore[attr-defined]
        try:
            nodes = await libs.nodes_runtime(session, base, self.debug_frame)  # type: ignore[attr-defined]
        except DebugError:
            nodes = None
        if nodes is not None:
            rows += nodes_rows(nodes, self.root)  # type: ignore[attr-defined]
        window.show_rows(rows or [(_('(no Divengine library loaded at this point)'), None)])

    async def open_place(self, file: Path, line: int) -> None:
        win = await self.open_file(file)  # type: ignore[attr-defined]
        if win is not None:
            win.editor.move_cursor((max(line - 1, 0), 0), center=True)

"""Debug > Divengine: what the Divengine libraries hold where the program stopped.

A debugger window like Watches and the Call stack, refreshed with them each time the program
pauses. For each Divengine library loaded at that point (today Ways, see :mod:`divide.run.libs`) it
shows what the library holds in its own terms: for Ways, the way being run, the controllers run so
far, the ways listened to with their controllers, the hooks and the rules. Enter on a line with a
place opens that code.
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
        self.places: list[libs.Place | None] = []

    def empty_text(self) -> str:
        return _('(not running)')

    def show_rows(self, rows: list[tuple[str, libs.Place | None]]) -> None:
        self.places = [place for _text, place in rows]
        self.show([text for text, _place in rows])

    def activate(self, index: int) -> None:
        if 0 <= index < len(self.places) and self.places[index] is not None:
            place = self.places[index]
            self.app.run_worker(self.app.open_place(place.file, place.line), group="debug-view")  # type: ignore[attr-defined]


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
        try:
            found = await libs.ways_runtime(session, base, self.debug_frame)  # type: ignore[attr-defined]
        except DebugError:
            found = None
        rows = ways_rows(found, self.root) if found is not None else []  # type: ignore[attr-defined]
        window.show_rows(rows or [(_('(no Divengine library loaded at this point)'), None)])

    async def open_place(self, file: Path, line: int) -> None:
        win = await self.open_file(file)  # type: ignore[attr-defined]
        if win is not None:
            win.editor.move_cursor((max(line - 1, 0), 0), center=True)

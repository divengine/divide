"""Turbo Vision windows of the IDE: editor windows (TurboFrame's), the project tree (TurboFrame's explorer
with divide's outlines), the Output and Messages windows."""

from __future__ import annotations

from divide.i18n import _

import os
from pathlib import Path

from rich.text import Text
from textual.app import ComposeResult
from turboframe.files import SourceFile
from turboframe.ui.editor import EditorWindow as TFEditorWindow
from turboframe.ui.explorer import (ExplorerTree, ExplorerWindow, FileEntry, MemberEntry,  # noqa: F401  (FileEntry,
                                     default_watcher_factory)  # MemberEntry: the entries tests look at)

from divide.editor.div_editor import DivEditor
from divide import themes
from divide import outline as outline_mod
from divide.lang import language_of
from divide.editor.theme import OUTPUT
from turboframe.ui.windows import (HBAR_AFTER_INDICATOR, FrameScrollBar, HRule, IndicatorFrame, LocationsWindow,
                                   MessageItem, MessageList, PassiveScrollBar, Rule, RuleFrame, VRule, WheelList,
                                   _TVWindow, _overlay, _put)

UNTITLED = "NONAME{:02d}.TPL"


def lf_source(source: SourceFile | None) -> SourceFile | None:
    """``source`` with ``\\n`` newlines: divide's lexers, outlines, Flows and offsets count them so, as
    divide has always read its files (a file with ``\\r\\n`` is saved with ``\\n``)."""
    if source is None or "\r" not in source.text:
        return source
    return SourceFile(source.path, source.text.replace("\r\n", "\n").replace("\r", "\n"), source.stamp)


EditorView = DivEditor  # the name divide's windows and dialogs know it by


class EditorWindow(TFEditorWindow):
    """A file in divide's editor (TurboFrame's window: ``* 12:5`` on its bottom border); ``roots`` are the
    template folders its includes are looked up in."""

    EDITOR = DivEditor
    UNTITLED = UNTITLED

    def __init__(self, source: SourceFile | None = None, *, roots: list[Path] | None = None, root: Path | None = None,
                 untitled: int = 0, number: int = 0) -> None:
        super().__init__(lf_source(source), root=root, untitled=untitled, number=number)
        self.editor.roots = roots or []

    def saved(self, source: SourceFile) -> None:
        super().saved(lf_source(source))  # what is on disk now, as the editor holds it


def _watcher(on_change, on_error):
    """TurboFrame's folder watcher, unless ``DIVIDE_NO_WATCH`` is set (then Ctrl+R refreshes)."""
    if os.environ.get("DIVIDE_NO_WATCH") or default_watcher_factory() is None:
        return None
    return default_watcher_factory()(on_change, on_error)


class ProjectTree(ExplorerTree):
    """The project's folder (TurboFrame's explorer): templates, PHP, JSON, Markdown... unfold into their
    outline (``divide.outline``), a template's from its editor's own lexing when it is open."""

    watcher_factory = _watcher

    def unfolds(self, path: Path) -> bool:
        return outline_mod.has_outline(language_of(path))

    def member_text(self, path: Path) -> str | None:
        """With ``\\n`` newlines, as the editor holds a file (``lf_source``): a member's offsets select it there."""
        text = super().member_text(path)
        return text.replace("\r\n", "\n").replace("\r", "\n") if text is not None else None

    def members(self, path: Path, text: str) -> list:
        context: dict = {"path": path}
        window = self.app.window_for(path) if hasattr(self.app, "window_for") else None  # type: ignore[attr-defined]
        if window is not None and window.editor.lang == "div" and window.editor.text == text:
            context.update(tokens=window.editor.tokens, blocks=window.editor.div_blocks())
        return outline_mod.outline(language_of(path), text, **context) or []

    def member_label(self, member) -> Text:
        return outline_mod.rich_label(member, themes.current())


class ProjectWindow(ExplorerWindow):
    """The project window: the open folder's tree, on the left."""

    TREE = ProjectTree

    @property
    def project_tree(self) -> ProjectTree:
        return self.explorer_tree  # type: ignore[return-value]


# Turbo Pascal's Output window: white on black in the Borland palettes.
OUTPUT_CSS = """
    {name} { background: $divide-output-bg; }
    {name} IndicatorFrame .frame--active { color: $divide-output-frame; }
    {name} IndicatorFrame .frame--passive { color: $divide-output-frame-passive; }
    {name} IndicatorFrame .frame--title { color: $divide-output-frame; }
"""


class OutputWindow(_TVWindow):
    """Rendered output of a template, or what a script printed (read only;
    leftover Div tags stay highlighted). White on black."""

    DEFAULT_CSS = OUTPUT_CSS.replace("{name}", "OutputWindow")

    def __init__(self, number: int = 0) -> None:
        super().__init__("Output", number=number)
        self.view = EditorView("", read_only=True, kind=OUTPUT)
        self.template: Path | None = None
        self.summary = ""

    def compose_content(self) -> ComposeResult:
        yield self.view

    def show(self, template: Path, output: str, summary: str) -> None:
        self.template = template
        self.summary = summary
        self.title = _('Output: {name}').format(name=template.name)
        self.view.load_text(output)



class MessagesWindow(LocationsWindow):
    """Turbo Pascal style message window: Div checks of the template and render messages."""

    EMPTY = _('(no messages)')

    def __init__(self, number: int = 0) -> None:
        super().__init__("Messages", number=number)

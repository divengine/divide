"""Search > Find in files (Shift+F2, Borland Pascal's Tools > Grep): a text in every file of the project.

TurboFrame's (``turboframe.ui.findfiles``). Search > Find looks in the file
being edited; this looks in all of the project's files (the same list Go to
file holds: git's when the project is a repository), or the ones a mask names
(``*.tpl;*.php``), with the Find dialog's options. The files open in editors
are searched as they are being edited, saved or not. What it finds goes to a
window along the bottom, as Turbo Pascal's grep put it in the Messages window:
``parts/header.tpl(12): <the line>``; Enter opens the file there.
"""

from __future__ import annotations

from pathlib import Path

from turboframe.ui.findfiles import (FindInFilesDialog, FindResultsWindow, Hit, masks, result_items, search,
                                     wanted)
from turboframe.ui.findfiles import FindInFilesMixin as _FindInFilesMixin

__all__ = ["FindInFilesDialog", "FindInFilesMixin", "FindResultsWindow", "Hit", "masks", "result_items", "search",
           "wanted"]

FindInFilesDialog.MASK_HINT = "*.tpl;*.php"  # the files a Div project works with


class FindInFilesMixin(_FindInFilesMixin):
    """Search > Find in files (mixed into the Divide app)."""

    def find_files_edited(self) -> list[tuple[Path | None, str]]:
        return [(w.path, w.editor.text) for w in self.editor_windows()]  # type: ignore[attr-defined]

    async def find_files_no_root(self) -> None:
        await self.no_folder()  # type: ignore[attr-defined]  # it looks in a project: offer to open one

    def show_find_results(self, window: FindResultsWindow) -> FindResultsWindow:
        return self._open_messages_window(window=window)  # type: ignore[attr-defined]  # along the bottom

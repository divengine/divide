"""Go to file (Ctrl+P) and the command palette (Alt+P), as VS Code's Ctrl+P and Ctrl+Shift+P.

TurboFrame's (``turboframe.ui.palette``). Windows Terminal keeps Ctrl+Shift+P
for its own palette, so divide's is Alt+P (Ctrl+Shift+P still works where the
terminal passes it on). Go to file lists the project's files; without a
project folder, only the files open in editors.
"""

from __future__ import annotations

from pathlib import Path

from turboframe.ui.palette import (CM_COMMANDS, CM_GOTO_FILE, COMMANDS_PREFIX, COMMANDS_TITLE, FILES_TITLE, Item,
                                   PaletteDialog, PaletteList, file_item, match, menu_items, rank)
from turboframe.ui.palette import PaletteMixin as _PaletteMixin

__all__ = ["CM_COMMANDS", "CM_GOTO_FILE", "COMMANDS_PREFIX", "COMMANDS_TITLE", "FILES_TITLE", "Item", "PaletteDialog",
           "PaletteList", "PaletteMixin", "file_item", "match", "menu_items", "rank"]


class PaletteMixin(_PaletteMixin):
    """Search > Go to file and Command palette (mixed into the Divide app)."""

    def palette_root(self) -> Path | None:
        return self.root  # type: ignore[attr-defined]  # the project's, or the files' folder without one

    def palette_items(self, *, commands: bool) -> list[Item]:
        if not commands and self.folder is None:  # type: ignore[attr-defined]  # no folder: the open files
            return []
        return super().palette_items(commands=commands)

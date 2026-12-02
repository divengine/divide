"""File operations of the project window: new file / folder, rename, delete,
move and copy (cut and paste, Move to..., drag and drop).

TurboFrame's (``turboframe.ui.explorer.ExplorerMixin``); ``LocalMenu`` is
TurboFrame's Borland-style local menu (Alt+F10 / right click). divide adds what
follows a renamed or moved file besides its editors (the remembered data files,
the breakpoints, the last template rendered) and checks the includes again
after an operation.
"""

from __future__ import annotations

from pathlib import Path

from turboframe.ui.explorer import TREE_HINT
from turboframe.ui.explorer import ExplorerMixin as _ExplorerMixin
from turboframe.ui.localmenu import LocalMenu

from divide.run import datafiles
from divide.ui.windows import ProjectTree, ProjectWindow

__all__ = ["ExplorerMixin", "LocalMenu", "TREE_HINT"]


class ExplorerMixin(_ExplorerMixin):
    """Project window file operations (mixed into the Divide app)."""

    EXPLORER = ProjectWindow
    NEW_FILE_EXAMPLE = "parts/menu.tpl"

    def paths_moved(self, old: Path, new: Path) -> None:
        """Open windows (TurboFrame's), remembered data files, breakpoints and the last template follow a renamed
        file or folder."""
        super().paths_moved(old, new)
        old, new = old.resolve(), new.resolve()

        def moved(p: Path | None) -> Path | None:
            if p is None:
                return None
            if p == old:
                return new
            try:
                return new / p.relative_to(old)
            except ValueError:
                return p

        self.data_files = {moved(k): moved(v) for k, v in self.data_files.items()}  # type: ignore[attr-defined]
        folder = getattr(self, "folder", None)
        if folder is not None and (problem := datafiles.moved(folder, old, new)):
            self.notify(problem, severity="warning", timeout=8)  # type: ignore[attr-defined]
        breakpoints = getattr(self, "breakpoints", None)
        if breakpoints:
            moved_points: dict = {}
            for k, v in breakpoints.items():
                there = moved(k.resolve())
                moved_points.setdefault(k if there == k.resolve() else there, set()).update(v)
            breakpoints.clear()
            breakpoints.update(moved_points)
        self.last_template = moved(self.last_template)  # type: ignore[attr-defined]
        self.update_status()  # type: ignore[attr-defined]

    def after_tree_action(self, tree: ProjectTree, action: str) -> None:
        super().after_tree_action(tree, action)
        self.recheck_includes()  # type: ignore[attr-defined]  # includes may now resolve, or not

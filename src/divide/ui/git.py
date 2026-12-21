"""The Git menu: what changed, the history, the branches, and git run for them.

TurboFrame's (``turboframe.ui.git``), with every feature: Git > Changes,
History, Branches, Commit, Pull, Push, Fetch, Diff of the file, File history
and Blame; stage, discard, amend, stash, merge and new branches in their
windows' keys and local menus. divide gives the folder (the project's, else the
active file's), the windows' places (the Git log along the bottom), the editor
colours of a diff's sides and where the side-by-side choice is kept.
"""

from __future__ import annotations

from pathlib import Path

from turboframe.ui.diffview import DiffView, highlight_spans
from turboframe.ui.git import (CM_GIT_BLAME, CM_GIT_BRANCHES, CM_GIT_CHANGES, CM_GIT_COMMIT,  # noqa: F401
                               CM_GIT_HISTORY, CM_GIT_PULL, CM_GIT_PUSH, GIT_COMMANDS, HASH, PATH, WHEN, WHO,
                               BlameWindow, CommitDialog, DiffWindow, GitBranchesWindow, GitChangesWindow,
                               GitHistoryWindow, GitLogWindow, GitTree, GitWindow, MessageView, Row, where)
from turboframe.ui.git import GitMixin as _GitMixin
from turboframe.ui.windows import IndicatorFrame, TVWindow  # noqa: F401  (IndicatorFrame: the tests look at it)

from divide import config
from divide.ui.windows import EditorView

_GitWindow = GitWindow  # the name divide's windows know it by

# What divide's other modules and tests take from here, named one by one (no import *): TurboFrame's names,
# divide's GitMixin and the alias above (tests/test_tf_coupling.py).
__all__ = ["CM_GIT_BLAME", "CM_GIT_BRANCHES", "CM_GIT_CHANGES", "CM_GIT_COMMIT", "CM_GIT_HISTORY", "CM_GIT_PULL",
           "CM_GIT_PUSH", "GIT_COMMANDS", "HASH", "PATH", "WHEN", "WHO", "BlameWindow", "CommitDialog", "DiffWindow",
           "GitBranchesWindow", "GitChangesWindow", "GitHistoryWindow", "GitLogWindow", "GitMixin", "GitTree",
           "IndicatorFrame", "MessageView", "Row", "_GitWindow", "where"]


def _syntax(path: str, text: str) -> list:
    """divide's editor colours for ``text`` as a file at ``path`` (none for a file it does not colour)."""
    editor = EditorView(text, path=Path(path), read_only=True)
    return highlight_spans(editor, text) if editor.lang else []


DiffView.store = config  # where the side-by-side choice is kept
DiffView.syntax = _syntax


class GitMixin(_GitMixin):
    """The Git menu, its windows, and git run under the progress box (mixed into the Divide app)."""

    def git_folder(self) -> Path | None:
        return self.root  # type: ignore[attr-defined]  # the project's, else the active file's folder

    def place_git_window(self, window: TVWindow) -> None:
        self._insert(window)  # type: ignore[attr-defined]  # beside the project window

    def place_git_log(self, window: GitLogWindow) -> None:
        """Along the bottom, the desktop's width."""
        desktop = self.desktop  # type: ignore[attr-defined]
        height = desktop.size.height if desktop is not None and desktop.size.height else 24
        window.styles.offset = (0, max(0, height - 10))
        window.styles.width = "100%"
        window.styles.height = 10
        self.insert_window(window)  # type: ignore[attr-defined]

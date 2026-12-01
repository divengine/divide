"""The box Turbo Pascal showed while compiling, for anything that takes a while.

``ProgressDialog``, ``ProgressScreen``, ``run_with_progress`` and the bar are TurboFrame's
(``turboframe.ui.progress``). ``run_with_progress`` reads its auto-close times from TurboFrame's module:
tests that shorten them patch ``turboframe.ui.progress``.
"""

from __future__ import annotations

from turboframe.ui.progress import (AUTO_CLOSE, AUTO_CLOSE_PROBLEMS, BLOCK, TIME, ProgressDialog, ProgressScreen,
                                    bar_text, run_with_progress)

__all__ = ["AUTO_CLOSE", "AUTO_CLOSE_PROBLEMS", "BLOCK", "TIME", "ProgressDialog", "ProgressScreen", "bar_text",
           "run_with_progress"]

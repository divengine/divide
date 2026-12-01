"""Turbo Vision's THistory: an input line remembers what was written in it.

The input line with its history (``HistoryInput``, ``HistoryList``, ``entries``, ``add``) is TurboFrame's
(``turboframe.ui.history``). divide keeps the histories in its config, so they outlive the session.
"""

from __future__ import annotations

from turboframe.ui.history import (MAX_ENTRIES, MAX_SHOWN, HistoryArrow, HistoryInput, HistoryList, MemoryStore,
                                   add, entries, set_store)

from divide import config

__all__ = ["MAX_ENTRIES", "MAX_SHOWN", "HistoryArrow", "HistoryInput", "HistoryList", "MemoryStore", "add",
           "entries", "set_store"]

set_store(config)  # divide's histories live in its config.json

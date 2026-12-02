"""The folders and files opened lately, newest first, in the user's settings (``recent``).

TurboFrame's ``Recent`` over divide's settings: only real paths are kept; one
that no longer exists is left out when the list is read.
"""

from __future__ import annotations

from turboframe.recent import KINDS, LIMIT, Recent

from divide import config

__all__ = ["KINDS", "LIMIT", "add", "entries", "forget"]

_recent = Recent(config)
entries = _recent.entries
add = _recent.add
forget = _recent.forget

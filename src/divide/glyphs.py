"""What divide draws: ASCII and Turbo Vision's own characters (CP437).

A Turbo Vision screen is a grid of cells: a character some terminal or font draws two cells wide, or not at
all, shifts its line and breaks the frames. The policy is TurboFrame's (``turboframe.text``): divide's own
strings keep to ASCII and CP437 (tests/test_glyphs.py checks it with ``check_glyphs``), and text that comes
from elsewhere (the help books) goes through ``screen_text``.
"""

from __future__ import annotations

from turboframe.text import CP437, screen_text

__all__ = ["CP437", "screen_text"]

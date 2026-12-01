"""File marks for the project window: one ASCII character, coloured by type.

The marks and their modes are TurboFrame's (``turboframe.ui.icons``): plain ASCII, the same width in every
terminal, in the blank cell files already have where folders show their ► ▼. divide adds its own file types
(templates, dialects, PHP, Composer) and marks every template as one, whatever its extension.
"""

from __future__ import annotations

from pathlib import Path

from turboframe.ui import icons as _icons
from turboframe.ui.icons import BY_EXTENSION, BY_NAME, FILE, MARKS, MODES, PLAIN

from divide import lang as languages
from divide import themes

__all__ = ["BY_EXTENSION", "BY_NAME", "FILE", "MARKS", "MODES", "PLAIN", "mark_for"]

BY_EXTENSION.update({
    ".tpl": ("{", "lightcyan"),  # Div's braces
    ".div": ("{", "lightcyan"),
    ".dialect": ("%", "lightgreen"),  # a Div dialect
    ".php": ("?", "lightmagenta"),  # <?php
    ".phtml": ("?", "lightmagenta"),
    ".htm": ("<", "lightred"),
    ".xml": ("<", "cyan"),
    ".lock": ("=", "darkgray"),
})
BY_NAME.update({
    "composer.json": ("&", "brown"),
    "composer.lock": ("&", "brown"),
})


def mark_for(path: Path, palette: themes.Palette | None = None) -> tuple[str, str]:
    """``(mark, colour)`` of a file, as TurboFrame's, but a template is marked as one whatever its extension."""
    if path.name not in BY_NAME and languages.language_of(path) == languages.DIV.name:
        return BY_EXTENSION[".tpl"][0], (palette or themes.current()).hex(BY_EXTENSION[".tpl"][1])
    return _icons.mark_for(path, palette)

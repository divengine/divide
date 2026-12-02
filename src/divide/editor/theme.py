"""The editor's TextArea themes, made from the palettes: TurboFrame's (``turboframe.ui.editor``).

The Output window keeps the colours of the Div tags left in a render (``div.``
token kinds); everything else there is plain.
"""

from __future__ import annotations

from turboframe.ui import editor as _editor
from turboframe.ui.editor import EDITOR, OUTPUT, SELECTION, all_themes, editor_theme, output_theme, theme_name

from divide.themes import CGA  # noqa: F401  (the CGA colours, for whoever needs a slot's RGB)

__all__ = ["EDITOR", "OUTPUT", "SELECTION", "all_themes", "editor_theme", "output_theme", "theme_name"]

_editor.OUTPUT_TOKENS = ("div.",)  # before the themes are made (all_themes, on the first editor)

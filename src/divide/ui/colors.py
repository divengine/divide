"""Options > Colors: the colour theme, seen as it is chosen, and the colour depth.

The dialog and its mixin are TurboFrame's (``turboframe.ui.colors``). divide gives them its store (the
config's ``palette`` and ``colors``) and its sample: a template in divide's editor, painted by each theme.
"""

from __future__ import annotations

from pathlib import Path

from turboframe.ui.colors import DETECTED, ColorsDialog, PickButtons, depth_setting
from turboframe.ui.colors import ColorsMixin as _ColorsMixin

from divide import config

__all__ = ["DETECTED", "SAMPLE", "ColorsDialog", "ColorsMixin", "PickButtons", "depth_setting"]

SAMPLE = """{= title: "Colours" =}
<h1>{$title}</h1>  <!-- a comment -->
[$items]{?( $price > 10 )?}<b>{$name}</b>{/?}[/$items]
{% card.tpl %}  {$total:2.} 42"""


class ColorsMixin(_ColorsMixin):
    """Options > Colors in divide: kept in its config, with a template as the sample."""

    colors_store = config

    def colors_sample(self):
        from divide.ui.windows import EditorView

        return EditorView(SAMPLE, path=Path("sample.tpl"), read_only=True)

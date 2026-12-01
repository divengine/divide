"""Every character divide can draw is ASCII or in Turbo Vision's own set (CP437).

A Turbo Vision screen is a grid of cells: a character some terminal or font
draws two cells wide (or not at all) shifts its line and breaks the frames,
on one platform and not on another. CP437 is what the frames themselves need.
"""

from pathlib import Path

from turboframe.text import check_glyphs

SOURCE = Path(__file__).resolve().parent.parent / "src" / "divide"


def test_only_ascii_and_cp437_glyphs():
    found = check_glyphs(SOURCE, skip=("glyphs.py",))  # glyphs.py: the table of what is translated
    assert found == [], "\n".join(found)


def test_scrollbars_snap_to_cells():
    import divide.app  # noqa: F401  (installs the renderer)
    from textual.scrollbar import ScrollBar

    bars = ScrollBar.renderer.render_bar(size=10, virtual_size=37, window_size=10, position=3.3)
    assert all(ch in " " for seg in bars.segments for ch in seg.text)

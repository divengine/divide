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


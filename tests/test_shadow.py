"""Shadows in divide's app (the shadow computation itself is tested in TurboFrame)."""

from textual_vision.menus import MenuBox

from divide.app import Divide
from turboframe.ui.shadow import shadow_style


async def test_menu_casts_shadow_on_screen(tmp_path):
    f = tmp_path / "a.tpl"
    f.write_text("\n".join("x" * 60 for _ in range(30)), encoding="utf-8")
    app = Divide(tmp_path, [f])
    async with app.run_test(size=(100, 30)) as pilot:
        for _ in range(3):
            await pilot.pause()
        await pilot.press("alt+w")
        for _ in range(3):
            await pilot.pause()
        box = app.screen.query_one(MenuBox)
        x, y, w, h = box.region
        strips = app.screen._compositor.render_strips()

        def style_at(cx, cy):
            line = strips[cy].crop(cx, cx + 1)
            return next(iter(line)).style

        shadow = style_at(x + w, y + 2)
        assert shadow.bgcolor == shadow_style().bgcolor and shadow.color == shadow_style().color
        assert style_at(x + w + 3, y + 2).bgcolor != shadow_style().bgcolor
        assert style_at(x + 2, y + h).bgcolor == shadow_style().bgcolor
        assert style_at(x + 1, y + h).bgcolor != shadow_style().bgcolor  # starts 2 columns in

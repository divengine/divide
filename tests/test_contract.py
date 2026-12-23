"""TurboFrame's interaction contract on divide's desktop (turboframe.ui.contract, docs/interaction-contract.md
in TurboFrame): every command reachable from the keyboard, no hotkey twice, no control only the mouse reaches,
the focus where it can be seen, and no window lost after a resize. In both languages divide ships (the menus
are built when the app starts; texts made at import stay English, test_i18n covers them)."""

import pytest

from divide import i18n
from turboframe.ui import contract


@pytest.mark.parametrize("language", ["en", "es"])
@pytest.mark.parametrize("size", [(80, 24), (120, 34)])
async def test_the_desktop_keeps_the_interaction_contract(tmp_path, language, size):
    from divide.app import Divide

    i18n.use(language)
    try:
        app = Divide(tmp_path, [])
        async with app.run_test(size=size) as pilot:
            await pilot.pause(0.3)
            assert contract.contract_problems(app) == []
            assert await contract.resize_problems(pilot) == []
    finally:
        i18n.use("en")

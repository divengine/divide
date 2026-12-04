"""Go to file (Ctrl+P) and the command palette (Alt+P, or a > in Go to file)."""

import pytest
from turboframe.testing import wait_for

from divide.app import CM_ABOUT, Divide
from divide.ui import history
from divide.ui.dialogs import MessageBox
from divide.ui.palette import COMMANDS_TITLE, FILES_TITLE, PaletteDialog, menu_items


@pytest.fixture(autouse=True)
def isolated_config(tmp_path_factory, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path_factory.mktemp("config")))  # not in the project: divide writes there


async def settle(pilot, times: int = 6) -> None:
    for _ in range(times):
        await pilot.pause()


def test_menu_items():
    app = Divide.__new__(Divide)
    found = menu_items(app.init_menu_bar())
    by_text = {i.text: i for i in found}
    assert by_text["File > Open file..."].key == "F3"
    assert by_text["Help > About..."].value == (CM_ABOUT, None)
    assert not any(t.endswith(" > ") for t in by_text)


async def palette(pilot, app) -> PaletteDialog:
    """The palette once its list holds what its line asks for: Go to file reads the folder's files after it
    opens (TurboFrame's PaletteDialog.list_ready), so a fixed number of pauses may come before them."""
    await wait_for(pilot, lambda: bool(app.screen.query(PaletteDialog)) and app.screen.query_one(PaletteDialog).list_ready,
                   what="the palette's list")
    return app.screen.query_one(PaletteDialog)


async def test_go_to_file_and_commands(tmp_path):
    (tmp_path / "parts").mkdir()
    for name in ("page.tpl", "parts/header.tpl", "parts/footer.tpl", "notes.txt"):
        (tmp_path / name).write_text(name, encoding="utf-8")
    app = Divide(tmp_path, [])
    async with app.run_test(size=(100, 30)) as pilot:
        await settle(pilot)
        await pilot.press("ctrl+p")
        dialog = await palette(pilot, app)
        assert dialog.title == FILES_TITLE and len(dialog.shown) == 4
        await pilot.press(*"phd")
        await settle(pilot, 3)
        assert [i.text for i in dialog.shown] == ["parts/header.tpl"]
        await pilot.press("enter")
        await settle(pilot)
        assert app.active_editor().path == tmp_path / "parts" / "header.tpl"
        # a > turns it into the commands; Down moves the bar, the keys stay in the line
        await pilot.press("ctrl+p")
        dialog = await palette(pilot, app)
        assert dialog.shown[0].text == "parts/header.tpl"  # the open ones first
        await pilot.press(">", *"about")
        await settle(pilot, 3)
        assert dialog.title == COMMANDS_TITLE and dialog.shown[0].text == "Help > About..."
        await pilot.press("enter")
        await settle(pilot)
        assert isinstance(app.screen.query_one(MessageBox), MessageBox)  # the About box
        assert history.entries("commands") == ["Help > About..."]
        await pilot.press("escape")
        await settle(pilot)
        # a command run lately is the first one shown
        await pilot.press("alt+p")
        dialog = await palette(pilot, app)
        assert dialog.input.data == ">" and dialog.shown[0].text == "Help > About..."
        await pilot.press("backspace")
        await settle(pilot, 3)
        assert dialog.title == FILES_TITLE
        await pilot.press("escape")
        await settle(pilot)
        assert not app.screen.query(PaletteDialog)

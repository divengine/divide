"""Search > Find in files: a text in every file of the project."""

import pytest

from divide.app import Divide
from divide.ui.findfiles import FindInFilesDialog, FindResultsWindow


@pytest.fixture(autouse=True)
def isolated_config(tmp_path_factory, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path_factory.mktemp("config")))  # not in the project: divide writes there


async def settle(pilot, times: int = 8) -> None:
    for _ in range(times):
        await pilot.pause()


async def test_find_in_files_window(tmp_path):
    tmp_path = tmp_path / "project"  # the config (its histories) lives beside it
    (tmp_path / "parts").mkdir(parents=True)
    (tmp_path / "page.tpl").write_text("{% parts/header %}\nbody\n", encoding="utf-8")
    (tmp_path / "parts" / "header.tpl").write_text("<h1>{$title}</h1>\n<p>header</p>\n", encoding="utf-8")
    app = Divide(tmp_path, [])
    async with app.run_test(size=(100, 30)) as pilot:
        await settle(pilot)
        await pilot.press("shift+f2")
        await settle(pilot)
        dialog = app.screen.query_one(FindInFilesDialog)
        await pilot.press(*"header", "enter")
        for _ in range(60):
            await pilot.pause(0.05)
            if app.find_results_window() is not None:
                break
        await settle(pilot)
        window = app.find_results_window()
        assert isinstance(window, FindResultsWindow) and app.messages_window() is None
        texts = [i.text for i in window.items]
        assert texts[0] == '"header" in *: 2 matches in 2 files'
        assert texts[1:] == ["page.tpl(1): {% parts/header %}", "parts/header.tpl(2): <p>header</p>"]
        assert window.list.focused == 1
        await pilot.press("down", "enter")
        await settle(pilot)
        editor = app.active_editor()
        assert editor.path == tmp_path / "parts" / "header.tpl" and editor.editor.selected_text == "header"
        assert dialog.search_text == "header" and app.search_text == "header"


async def test_filtering_the_results_keeps_where_each_one_goes(tmp_path):
    tmp_path = tmp_path / "project"
    (tmp_path / "parts").mkdir(parents=True)
    (tmp_path / "page.tpl").write_text("{% parts/header %}\nbody\n", encoding="utf-8")
    (tmp_path / "parts" / "header.tpl").write_text("<h1>{$title}</h1>\n<p>header</p>\n", encoding="utf-8")
    app = Divide(tmp_path, [])
    async with app.run_test(size=(100, 30)) as pilot:
        await settle(pilot)
        await pilot.press("shift+f2")
        await settle(pilot)
        await pilot.press(*"header", "enter")
        for _ in range(60):
            await pilot.pause(0.05)
            if app.find_results_window() is not None:
                break
        await settle(pilot)
        window = app.find_results_window()
        await pilot.press(*"<P>")  # only the second file's line: the first one shown
        await settle(pilot)
        assert window.list.items == ["parts/header.tpl(2): <p>header</p>"] and window.list.current == 2
        await pilot.press("enter")
        await settle(pilot)
        editor = app.active_editor()
        assert editor.path == tmp_path / "parts" / "header.tpl" and editor.editor.selected_text == "header"


async def test_a_bound_reached_is_said(tmp_path, monkeypatch):
    """TurboFrame's bounds: a folder with more files than Find in files looks at says so (and the files it
    looked at are still searched)."""
    from turboframe.ui import findfiles

    monkeypatch.setattr(findfiles, "MAX_FILES", 2)
    tmp_path = tmp_path / "project"
    tmp_path.mkdir()
    for name in ("a.tpl", "b.tpl", "c.tpl"):
        (tmp_path / name).write_text("header\n", encoding="utf-8")
    app = Divide(tmp_path, [])
    async with app.run_test(size=(100, 30)) as pilot:
        await settle(pilot)
        await pilot.press("shift+f2")
        await settle(pilot)
        await pilot.press(*"header", "enter")
        for _ in range(60):
            await pilot.pause(0.05)
            if app.find_results_window() is not None:
                break
        assert app.find_results_window() is not None
        assert any("more than 2 files" in str(n.message) for n in app._notifications)

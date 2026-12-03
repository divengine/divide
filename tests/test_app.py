import shutil
from pathlib import Path

from textual_vision.input_line import InputLine

from divide.app import Divide
from divide.ui.dialogs import DialogScreen, FileDialog
from divide.ui.windows import EditorWindow, ProjectWindow

ROOT = Path(__file__).resolve().parents[1]


async def settle(pilot, n: int = 3) -> None:
    for _ in range(n):
        await pilot.pause()


async def test_open_edit_save(tmp_path):
    tpl = tmp_path / "showcase.tpl"
    shutil.copy(ROOT / "examples" / "showcase.tpl", tpl)
    app = Divide(tmp_path, [tpl])
    async with app.run_test(size=(120, 40)) as pilot:
        await settle(pilot)
        win = app.query_one(EditorWindow)
        ed = win.editor
        assert app.focused is ed
        assert ed.div_enabled
        names = {h[2] for line in ed._highlights.values() for h in line}
        assert {"div.loop", "div.var", "div.tplvar", "div.comment"} <= names
        ed.move_cursor((0, 0))
        await pilot.press("X")
        assert win.dirty
        await settle(pilot)
        assert win.frame.indicator == "* 1:2"
        await pilot.press("f2")
        await settle(pilot)
        assert tpl.read_text(encoding="utf-8").startswith("X<!--{")
        assert not win.dirty
        await pilot.press("Y", "ctrl+s")
        await settle(pilot)
        assert tpl.read_text(encoding="utf-8").startswith("XY<!--{")


async def test_a_file_changed_on_disk_is_not_overwritten_without_asking(tmp_path):
    """TurboFrame's saves: written whole (atomic), and a file another program changed since it was read asks
    first; Cancel keeps the disk's version, Overwrite writes the editor's."""
    import os

    from divide.ui.dialogs import MessageBox

    page = tmp_path / "page.tpl"
    page.write_text("mine\n", encoding="utf-8")
    app = Divide(tmp_path, [page])
    async with app.run_test(size=(100, 30)) as pilot:
        for _ in range(40):
            await pilot.pause(0.02)
            if app.active_editor() is not None:
                break
        win = app.active_editor()
        page.write_text("theirs, longer\n", encoding="utf-8")
        later = page.stat().st_mtime + 5
        os.utime(page, (later, later))
        win.editor.insert("x")
        await pilot.press("f2")
        await settle(pilot, 6)
        assert isinstance(app.screen, DialogScreen) and isinstance(app.screen.dialog, MessageBox)
        await pilot.press("escape")  # Cancel
        await settle(pilot, 6)
        assert page.read_text(encoding="utf-8") == "theirs, longer\n" and win.dirty
        await pilot.press("f2")
        await settle(pilot, 6)
        await pilot.press("o")  # Overwrite
        await settle(pilot, 6)
        assert page.read_text(encoding="utf-8") == "xmine\n" and not win.dirty


async def open_editor(pilot, app):
    for _ in range(40):
        await pilot.pause(0.02)
        if app.active_editor() is not None:
            break
    return app.active_editor()


async def test_a_file_with_crlf_newlines_keeps_them_and_is_edited_as_divide_counts_them(tmp_path):
    """A file written on Windows (\\r\\n): the editor holds \\n text, as divide's offsets count it (TurboFrame's
    EditorWindow.LF), so the colours fall on their words and Find in files' results select their match; a save
    writes the file's own \\r\\n back, every line of it, the new ones too."""
    page = tmp_path / "page.tpl"
    page.write_bytes(b"<h1>{$title}</h1>\r\n<p>{$body}</p>\r\n")
    app = Divide(tmp_path, [page])
    async with app.run_test(size=(100, 30)) as pilot:
        win = await open_editor(pilot, app)
        assert "\r" not in win.editor.text and not win.dirty and win.newline == "\r\n"
        assert (5, 9, "div.var") in win.editor._highlights[1]  # "body" of {$body}, where it is on its line
        text = win.editor.text
        start = text.index("{$body}")
        app.goto_location(page, start, start + len("{$body}"))
        await settle(pilot, 4)
        assert win.editor.selected_text == "{$body}"
        win.editor.move_cursor((2, 0))
        win.editor.insert("<p>new</p>\n")
        await pilot.press("f2")
        await settle(pilot, 6)
        assert page.read_bytes() == b"<h1>{$title}</h1>\r\n<p>{$body}</p>\r\n<p>new</p>\r\n" and not win.dirty
        await pilot.press("x", "f2")  # saved again: still its own newlines, and nothing asked (its stamp followed)
        await settle(pilot, 6)
        assert page.read_bytes().count(b"\r\n") == 3 and page.read_bytes().count(b"\n") == 3 and not win.dirty


async def test_a_file_with_lf_newlines_keeps_them_and_a_new_file_gets_lf(tmp_path):
    """A file with \\n newlines stays so; an untitled one saved with Save as gets \\n."""
    page = tmp_path / "page.tpl"
    page.write_bytes(b"<h1>{$title}</h1>\n")
    app = Divide(tmp_path, [page])
    async with app.run_test(size=(100, 30)) as pilot:
        win = await open_editor(pilot, app)
        win.editor.move_cursor((1, 0))
        win.editor.insert("<p>more</p>\n")
        await pilot.press("f2")
        await settle(pilot, 6)
        assert page.read_bytes() == b"<h1>{$title}</h1>\n<p>more</p>\n"
        made = tmp_path / "made.tpl"
        new = await app.open_file(made)  # not on disk yet: an empty buffer, F2 creates it
        new.editor.insert("one\ntwo\n")
        await pilot.press("f2")
        await settle(pilot, 6)
        assert made.read_bytes() == b"one\ntwo\n"


async def test_dialect_detected(tmp_path):
    (tmp_path / "angle.dialect").write_text("{'DIV_TAG_REPLACEMENT_PREFIX': '<<', 'DIV_TAG_REPLACEMENT_SUFFIX': '>>'}", encoding="utf-8")
    tpl = tmp_path / "a.tpl"
    tpl.write_text("@_DIALECT = angle.dialect\nHello <<$name>>\n", encoding="utf-8")
    app = Divide(tmp_path, [tpl])
    async with app.run_test() as pilot:
        await settle(pilot)
        ed = app.query_one(EditorWindow).editor
        assert ed.dialect.name == "angle"
        assert (6, 8, "div.replace") in ed._highlights[1]
        assert "angle" in app.status_line._hint_text


async def test_close_dirty_window_asks(tmp_path):
    f = tmp_path / "x.tpl"
    f.write_text("{$a}", encoding="utf-8")
    app = Divide(tmp_path, [f])
    async with app.run_test() as pilot:
        await settle(pilot)
        await pilot.press("Z", "alt+f3")
        await settle(pilot)
        assert isinstance(app.screen, DialogScreen)
        await pilot.click("#no")
        await settle(pilot)
        assert not app.editor_windows()
        assert f.read_text(encoding="utf-8") == "{$a}"


async def test_close_dirty_cancel_and_yes_letter(tmp_path):
    f = tmp_path / "x.tpl"
    f.write_text("{$a}", encoding="utf-8")
    app = Divide(tmp_path, [f])
    async with app.run_test() as pilot:
        await settle(pilot)
        await pilot.press("Z", "ctrl+w")
        await settle(pilot)
        await pilot.press("escape")
        await settle(pilot)
        assert len(app.editor_windows()) == 1
        await pilot.press("ctrl+w")
        await settle(pilot)
        await pilot.press("y")  # plain letter presses ~Y~es
        await settle(pilot)
        assert not app.editor_windows()
        assert f.read_text(encoding="utf-8") == "Z{$a}"


async def test_open_dialog(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "page.tpl").write_text("{$x}", encoding="utf-8")
    app = Divide(tmp_path, [])
    async with app.run_test(size=(100, 30)) as pilot:
        await settle(pilot)
        assert app.project_window() is not None  # shown when no file is given
        await pilot.press("f3")
        await settle(pilot)
        dialog = app.screen.query_one(FileDialog)
        assert app.focused is dialog.query_one(InputLine)
        assert dialog._entries[-1] == "sub/"
        dialog.input.data = "sub"
        await pilot.press("enter")  # into the folder
        await settle(pilot)
        assert dialog.directory == (tmp_path / "sub").resolve()
        assert "page.tpl" in dialog._entries
        dialog.input.data = "page.tpl"
        await pilot.press("enter")
        await settle(pilot)
        win = app.active_editor()
        assert win is not None and win.path == (tmp_path / "sub" / "page.tpl").resolve()
        assert app.focused is win.editor


async def test_menu_and_windows(tmp_path):
    a, b = tmp_path / "a.tpl", tmp_path / "b.tpl"
    a.write_text("a", encoding="utf-8")
    b.write_text("b", encoding="utf-8")
    app = Divide(tmp_path, [a, b])
    async with app.run_test(size=(100, 30)) as pilot:
        await settle(pilot)
        wa, wb = app.editor_windows()
        assert (wa.number, wb.number) == (1, 2)
        assert app.active_editor() is wb
        await pilot.press("f6")
        await settle(pilot)
        assert app.active_editor() is wa and app.focused is wa.editor
        await pilot.press("alt+2")
        await settle(pilot)
        assert app.active_editor() is wb
        # Options > Colors, through the menu: Turbo C, the theme after Turbo Pascal
        await pilot.press("alt+o", "c")
        await settle(pilot)
        await pilot.press("down")
        await settle(pilot)
        assert app.theme == "turbo-c"  # previewed
        await pilot.press("enter")
        await settle(pilot)
        assert app.theme == "turbo-c"
        # Window > Project toggles the project window
        await pilot.press("ctrl+b")
        await settle(pilot)
        assert isinstance(app.active_window(), ProjectWindow)
        await pilot.press("ctrl+b")
        await settle(pilot)
        assert app.project_window() is None


async def test_new_and_save_as(tmp_path):
    app = Divide(tmp_path, [])
    async with app.run_test(size=(100, 30)) as pilot:
        await settle(pilot)
        await pilot.press("alt+f", "n")
        await settle(pilot)
        win = app.active_editor()
        assert win is not None and win.path is None and win.title == "NONAME00.TPL"
        await pilot.press("H", "i", "f2")
        await settle(pilot)
        dialog = app.screen.query_one(FileDialog)
        dialog.input.data = "hello.tpl"
        await pilot.press("enter")
        await settle(pilot)
        assert (tmp_path / "hello.tpl").read_text(encoding="utf-8") == "Hi"
        assert win.path == (tmp_path / "hello.tpl").resolve() and win.title == "hello.tpl"


# Regressions: Textual runs every handler in the MRO unless prevent_default() is called.


async def test_save_as_with_ok_button(tmp_path):
    app = Divide(tmp_path, [])
    async with app.run_test(size=(100, 30)) as pilot:
        await settle(pilot)
        await pilot.press("alt+f", "n")
        await settle(pilot)
        await pilot.press("A", "f2")
        await settle(pilot)
        dialog = app.screen.query_one(FileDialog)
        dialog.input.data = "new.tpl"
        await pilot.click("#ok")
        await settle(pilot)
        assert not isinstance(app.screen, DialogScreen)
        assert (tmp_path / "new.tpl").read_text(encoding="utf-8") == "A"


async def test_exit_asks_about_unsaved(tmp_path):
    f = tmp_path / "x.tpl"
    f.write_text("", encoding="utf-8")
    app = Divide(tmp_path, [f])
    async with app.run_test() as pilot:
        await settle(pilot)
        await pilot.press("Z", "alt+x")
        await settle(pilot)
        assert isinstance(app.screen, DialogScreen)
        assert app.is_running
        await pilot.press("c")
        await settle(pilot)
        assert app.is_running and len(app.editor_windows()) == 1


async def test_frame_close_and_zoom_icons(tmp_path):
    from textual_vision.constants import Command
    from textual_vision.events import CommandMessage

    f = tmp_path / "x.tpl"
    f.write_text("", encoding="utf-8")
    app = Divide(tmp_path, [f])
    async with app.run_test() as pilot:
        await settle(pilot)
        win = app.editor_windows()[0]
        win.frame.post_message(CommandMessage(Command.ZOOM))
        await settle(pilot)
        assert win.zoomed
        await pilot.press("Z")
        win.frame.post_message(CommandMessage(Command.CLOSE))  # the [■] icon
        await settle(pilot)
        assert isinstance(app.screen, DialogScreen)
        await pilot.press("escape")
        await settle(pilot)
        assert app.editor_windows() == [win]


async def test_f10_opens_menu_and_arrows_navigate(tmp_path):
    from textual_vision.menus import MenuBox

    f = tmp_path / "x.tpl"
    f.write_text("abc", encoding="utf-8")
    app = Divide(tmp_path, [f])
    async with app.run_test(size=(100, 30)) as pilot:
        await settle(pilot)
        ed = app.editor_windows()[0].editor
        await pilot.press("f10")
        await settle(pilot)
        assert isinstance(app.focused, MenuBox)
        await pilot.press("right", "down", "enter")  # Edit > second item... must not reach the editor
        await settle(pilot)
        assert ed.text == "abc"
        assert not app.menu_bar.active


async def test_alt_letter_opens_only_its_menu(tmp_path):
    from textual_vision.menus import MenuBox

    f = tmp_path / "x.tpl"
    f.write_text("abc", encoding="utf-8")
    app = Divide(tmp_path, [f])
    async with app.run_test(size=(100, 30)) as pilot:
        await settle(pilot)
        await pilot.press("alt+w")
        await settle(pilot)
        boxes = list(app.screen.query(MenuBox))
        assert len(boxes) == 1 and "Tile" in [i.plain_name for i in boxes[0].menu.items if hasattr(i, "plain_name")]
        await pilot.press("escape")
        await settle(pilot)
        await pilot.press("f10")
        await settle(pilot)
        assert len(app.screen.query(MenuBox)) == 1 and isinstance(app.focused, MenuBox)


async def test_status_line_spinner(tmp_path):
    from divide.app import SPINNER, HintStatusLine

    app = Divide(tmp_path, [])
    async with app.run_test(size=(100, 30)) as pilot:
        await settle(pilot)
        status = app.status_line
        assert isinstance(status, HintStatusLine)
        app.update_status()
        plain = status._hint_text
        with app.busy("Rendering page.tpl..."):
            first = status._hint_text
            assert first[0] in SPINNER and first.endswith("Rendering page.tpl...")
            await pilot.pause(0.3)
            assert status._hint_text != first  # it turns
            with app.busy("Starting phpactor..."):
                assert status._hint_text.endswith("Starting phpactor...")
            assert status._hint_text.endswith("Rendering page.tpl...")
        assert status._hint_text == plain and status._timer is None


def test_the_applications_commands_are_unique():
    """Each command of the application (``CM_*`` in divide.app) has a number of its own: two with the same
    number would run each other (Run > Data file's Default once had Options > Div engine's)."""
    import divide.app as app_module
    commands: dict[int, list[str]] = {}
    for name, value in vars(app_module).items():
        if name.startswith("CM_") and isinstance(value, int):
            commands.setdefault(int(value), []).append(name)
    shared = {number: names for number, names in commands.items() if len(names) > 1}
    assert shared == {}, shared


def test_run_data_files_default_is_no_other_command_of_divide():
    """The Default button's command ends its dialog: no other command of divide may have its number."""
    import importlib
    import pkgutil
    import divide
    from divide.app import CM_DATA_DEFAULT
    clashes = []
    for info in pkgutil.walk_packages(divide.__path__, "divide."):
        if info.name.endswith(("__main__", ".http", ".stdio")):
            continue
        module = importlib.import_module(info.name)
        for name, value in vars(module).items():
            if name.startswith("CM_") and name != "CM_DATA_DEFAULT" and value == CM_DATA_DEFAULT \
                    and getattr(value, "__class__", None) is type(CM_DATA_DEFAULT):
                clashes.append(f"{info.name}.{name}")
    assert clashes == []


async def test_a_window_opened_over_a_file_keeps_the_focus(tmp_path):
    """A file shown (its editor focused once the screen refreshes), then at once a window over it, as Tools >
    Dialector does: the editor does not take the focus back from it (divengine/turboframe#60, fixed in v0.2.1)."""
    from divide.ui.windows import OutputWindow

    page = tmp_path / "page.tpl"
    page.write_text("{$title}\n", encoding="utf-8")
    app = Divide(tmp_path, [page])
    async with app.run_test(size=(100, 30)) as pilot:
        await settle(pilot, 6)
        win = app.active_editor()
        view = OutputWindow(number=app.free_number())
        app.insert_window(view)
        await settle(pilot, 6)
        app._show_editor(win)  # its editor's focus comes after the next refresh...
        app.raise_window(view)  # ...and meanwhile a window goes over it
        view.view.focus()
        await settle(pilot, 6)
        assert app.active_window() is view and app.focused is view.view

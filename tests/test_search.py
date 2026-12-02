"""Find, Replace and Go to line in divide's editor (the search functions are tested in TurboFrame)."""


from divide.app import Divide
from divide.ui.dialogs import DialogScreen, GotoLineDialog, MessageBox, SearchDialog
from divide.ui.windows import EditorWindow


async def settle(pilot, n=3):
    for _ in range(n):
        await pilot.pause()


async def open_app(tmp_path, text):
    f = tmp_path / "s.tpl"
    f.write_text(text, encoding="utf-8")
    return Divide(tmp_path, [f])


async def run_search(pilot, app, key, query, replacement=None, *, flags=None, button="#ok"):
    await pilot.press(key)
    await settle(pilot)
    dialog = app.screen.query_one(SearchDialog)
    dialog.query_input.data = query
    if replacement is not None:
        dialog.replace_input.data = replacement
    if flags is not None:
        dialog.flags.value = flags
    await pilot.click(button)
    await settle(pilot)


async def test_find_and_search_again(tmp_path):
    app = await open_app(tmp_path, "{$a}\n{$b}\n{$a}\n")
    async with app.run_test(size=(100, 30)) as pilot:
        await settle(pilot)
        ed = app.query_one(EditorWindow).editor
        await run_search(pilot, app, "ctrl+f", "{$a}")
        assert ed.selected_text == "{$a}" and ed.selection.start == (0, 0)
        await pilot.press("ctrl+l")
        await settle(pilot)
        assert ed.selection.start == (2, 0)
        await pilot.press("ctrl+l")  # no more below: Find wraps around to the first one
        await settle(pilot)
        assert ed.selection.start == (0, 0) and not isinstance(app.screen, DialogScreen)
        await run_search(pilot, app, "ctrl+f", "{$zzz}")  # not there: a message box
        assert isinstance(app.screen, DialogScreen)
        assert isinstance(app.screen.dialog, MessageBox)
        await pilot.press("enter")
        await settle(pilot)
        assert not isinstance(app.screen, DialogScreen)


async def test_find_prefills_word_at_cursor(tmp_path):
    app = await open_app(tmp_path, "hello world\n")
    async with app.run_test(size=(100, 30)) as pilot:
        await settle(pilot)
        app.query_one(EditorWindow).editor.move_cursor((0, 8))
        await pilot.press("ctrl+f")
        await settle(pilot)
        assert app.screen.query_one(SearchDialog).query_input.data == "world"


async def test_change_all_without_prompt_is_one_undo(tmp_path):
    app = await open_app(tmp_path, "x {$a} {$a} {$a}")
    async with app.run_test(size=(100, 30)) as pilot:
        await settle(pilot)
        ed = app.query_one(EditorWindow).editor
        await run_search(pilot, app, "ctrl+r", "{$a}", "{$b}", flags=0, button="#all")
        assert ed.text == "x {$b} {$b} {$b}"
        ed.undo()
        assert ed.text == "x {$a} {$a} {$a}"


async def test_replace_with_prompt(tmp_path):
    app = await open_app(tmp_path, "a a a")
    async with app.run_test(size=(100, 30)) as pilot:
        await settle(pilot)
        ed = app.query_one(EditorWindow).editor
        await run_search(pilot, app, "ctrl+r", "a", "b", flags=8, button="#all")  # prompt on
        await pilot.press("y")  # first: yes
        await settle(pilot)
        await pilot.press("n")  # second: no
        await settle(pilot)
        await pilot.press("y")  # third: yes
        await settle(pilot)
        assert ed.text == "b a b"
        assert not isinstance(app.screen, DialogScreen)


async def test_goto_line(tmp_path):
    app = await open_app(tmp_path, "1\n2\n3\n4\n")
    async with app.run_test(size=(100, 30)) as pilot:
        await settle(pilot)
        ed = app.query_one(EditorWindow).editor
        await pilot.press("ctrl+g")
        await settle(pilot)
        app.screen.query_one(GotoLineDialog).input.data = "3"
        await pilot.press("enter")
        await settle(pilot)
        assert ed.cursor_location == (2, 0)


async def test_typing_replaces_prefill_and_enter_is_ok(tmp_path):
    app = await open_app(tmp_path, "hello world\nworld\n")
    async with app.run_test(size=(100, 30)) as pilot:
        await settle(pilot)
        ed = app.query_one(EditorWindow).editor
        ed.move_cursor((0, 1))
        await pilot.press("ctrl+f")
        await settle(pilot)
        await pilot.press("w", "o", "r", "l", "d", "enter")
        await settle(pilot)
        assert not isinstance(app.screen, DialogScreen)
        assert ed.selection.start == (0, 6) and ed.selected_text == "world"

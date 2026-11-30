"""AT-001 Edit a file, save it, and find it saved when the project is opened again (UC1, UC2).

Preconditions: a project with one template, ``page.tpl``, holding ``Hello``; no settings.
Actions: open the project with the file (``divide PROJECT page.tpl``), type ``World `` at the start,
F2, Alt+X; open the project again with the same file.
Expected: the window names ``page.tpl``; after F2 the file on disk holds ``World Hello``;
divide exits; opened again, the screen shows ``World Hello``; no process of the test is left.
"""
from divide.app import Divide

from support.pilot import screen, until, until_on_screen

SIZE = (100, 30)


async def test_edit_save_and_reopen(box, monkeypatch, evidence, checkpoint, no_process_left):
    box.apply(monkeypatch)
    page = box.root / "page.tpl"
    page.write_text("Hello\n", encoding="utf-8")

    app = Divide(box.root, [page])
    async with app.run_test(size=SIZE) as pilot:
        await until_on_screen(pilot, "page.tpl")
        checkpoint.pilot(app, "opened", "divide opened the project with page.tpl")
        await pilot.press(*"World ")
        await until_on_screen(pilot, "World Hello")
        await pilot.press("f2")
        await until(pilot, lambda: page.read_text(encoding="utf-8") == "World Hello\n", "page.tpl saved on disk")
        checkpoint.pilot(app, "saved", "F2 saved World Hello to page.tpl")
        await pilot.press("alt+x")
        await until(pilot, lambda: not app.is_running, "divide to exit after Alt+X")

    again = Divide(box.root, [page])
    async with again.run_test(size=SIZE) as pilot:
        await until_on_screen(pilot, "World Hello")
        assert "*" not in screen(again).splitlines()[-2][:8]  # no unsaved mark on the status frame
        checkpoint.pilot(again, "reopened", "Opened again, page.tpl shows World Hello, with no unsaved mark")
        await pilot.press("alt+x")
        await until(pilot, lambda: not again.is_running, "divide to exit after Alt+X")

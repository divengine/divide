"""Changes made outside divide, through the system's own notifications (watchdog): the project window
that follows them (TurboFrame's explorer and watcher, whose own tests are TurboFrame's).

The real native observer of the platform they run on watches (inotify, FSEvents, ReadDirectoryChangesW):
nothing is polled.
"""

import asyncio
import os
import shutil
import threading
from pathlib import Path

import pytest

from turboframe.watch import Batch

WAIT = 5.0  # seconds a notification may take on a loaded CI machine


@pytest.fixture
def tree(tmp_path):
    root = tmp_path / "p"
    for folder in ("a", "b", "a/deep"):
        (root / folder).mkdir(parents=True)
    (root / "a" / "x.txt").write_text("x")
    return root.resolve()


# ------------------------------------------------------------------ the project window
async def until(pilot, condition, what, tries: int = 250) -> None:
    """``what``: the failure's message, or a function that gives it (the state at the failure)."""
    for _ in range(tries):
        await pilot.pause(0.02)
        if condition():
            return
    pytest.fail(what() if callable(what) else what)


def watch_state(tree, folder: Path | None = None, expanded=None) -> str:
    """What the tree and its watcher say (for a failure: #29)."""
    watcher = tree.watcher
    lines = [f"watched: {sorted(str(f) for f in watcher.folders) if watcher else None}",
             f"refused: {sorted(str(f) for f in getattr(watcher, '_refused', ()))}",
             f"watch problem: {tree.watch_problem}",
             f"generation: {getattr(watcher, 'generation', None)}",
             f"watched folders asked: {[str(f) for f in tree.watched_folders()]}"]
    if folder is not None:
        node = tree._node_for(folder)
        lines.append(f"node now: {None if node is None else (id(node), node.is_expanded, node.data.loaded, names(node))}")
        if expanded is not None:
            lines.append(f"node expanded: {(id(expanded), expanded.is_expanded, expanded.data.loaded)}"
                         f" (the same: {expanded is node})")
    lines.append(f"root: {names(tree.root)}")
    lines.append(f"notifications: {[str(n.message) for n in tree.app._notifications]}")
    return "\n".join(lines)


def names(node) -> list[str]:
    return sorted(c.data.path.name for c in node.children if c.data is not None)


async def project(pilot, app):
    await until(pilot, lambda: app.project_window() is not None and app.project_window().project_tree.watcher is not None,
                "no project window watching")
    tree = app.project_window().project_tree
    await until(pilot, lambda: tree.root.children, "the project did not load")
    return tree


async def opened(pilot, tree, folder: Path):
    node = tree._node_for(folder)
    node.expand()
    await until(pilot, lambda: tree._node_for(folder) is not None and tree._node_for(folder).data.loaded
                and folder in tree.watcher.folders,
                lambda: f"{folder.name} did not open\n" + watch_state(tree, folder, node))
    return tree._node_for(folder)


async def test_outside_changes_appear_and_moves_show_on_both_sides(tree):
    from divide.app import Divide

    app = Divide(tree, [])
    async with app.run_test(size=(100, 30)) as pilot:
        t = await project(pilot, app)
        await until(pilot, lambda: t.watcher.folders == {tree}, "the project's folder is not watched")
        await opened(pilot, t, tree / "a")
        await opened(pilot, t, tree / "b")
        (tree / "made.txt").write_text("")
        (tree / "newdir").mkdir()
        await until(pilot, lambda: {"made.txt", "newdir"} <= set(names(t.root)), "creations not shown")
        os.replace(tree / "a" / "x.txt", tree / "b" / "x.txt")
        await until(pilot, lambda: "x.txt" not in names(t._node_for(tree / "a")) and "x.txt" in names(t._node_for(tree / "b")),
                    "the move was not shown on both sides")
        (tree / "made.txt").rename(tree / "renamed.txt")
        await until(pilot, lambda: "renamed.txt" in names(t.root) and "made.txt" not in names(t.root), "the rename was not shown")
        shutil.rmtree(tree / "newdir")
        await until(pilot, lambda: "newdir" not in names(t.root), "the deletion was not shown")


async def test_the_tree_keeps_its_place(tree):
    from divide.app import Divide

    for i in range(40):
        (tree / f"file{i:02}.txt").write_text("")
    app = Divide(tree, [])
    async with app.run_test(size=(100, 20)) as pilot:
        t = await project(pilot, app)
        await opened(pilot, t, tree / "a")
        target = t._node_for(tree / "file30.txt")
        t.move_cursor(target)
        await pilot.pause(0.2)
        y, line = t.scroll_offset.y, t.cursor_line
        assert y > 0
        (tree / "file99.txt").write_text("")  # below: nothing should move
        await until(pilot, lambda: "file99.txt" in names(t.root), "the new file was not shown")
        await pilot.pause(0.2)
        assert t.selected_path == tree / "file30.txt" and t.cursor_line == line and t.scroll_offset.y == y
        assert t._node_for(tree / "a").is_expanded  # what was open stays open


async def test_watches_follow_folding_and_closed_folders_load_fresh(tree):
    from divide.app import Divide

    app = Divide(tree, [])
    async with app.run_test(size=(100, 30)) as pilot:
        t = await project(pilot, app)
        a = await opened(pilot, t, tree / "a")
        a.collapse()
        await until(pilot, lambda: t.watcher.folders == {tree}, "the closed folder is still watched")
        (tree / "a" / "while-closed.txt").write_text("")
        await pilot.pause(0.6)
        await opened(pilot, t, tree / "a")
        await until(pilot, lambda: "while-closed.txt" in names(t._node_for(tree / "a")), "not read again when it opened")


async def test_a_deleted_open_folder_and_the_buffers_are_left_alone(tree):
    from divide.app import Divide

    app = Divide(tree, [])
    async with app.run_test(size=(100, 30)) as pilot:
        t = await project(pilot, app)
        await app.open_file(tree / "a" / "x.txt")
        await until(pilot, lambda: app.window_for(tree / "a" / "x.txt") is not None, "the file did not open")
        await opened(pilot, t, tree / "a")
        await opened(pilot, t, tree / "a" / "deep")
        editor = app.window_for(tree / "a" / "x.txt").editor
        editor.insert("unsaved ")
        (tree / "a" / "x.txt").write_text("changed outside")
        shutil.rmtree(tree / "a" / "deep")
        await until(pilot, lambda: "deep" not in names(t._node_for(tree / "a")), "the deleted folder is still shown")
        await until(pilot, lambda: tree / "a" / "deep" not in t.watcher.folders, "the deleted folder is still watched")
        assert editor.text == "unsaved x"  # the buffer is never reloaded from the disk


async def test_switching_and_closing_projects_stop_the_watcher(tree, tmp_path):
    from divide.app import Divide

    other = tmp_path / "other"
    (other / "q").mkdir(parents=True)
    app = Divide(tree, [])
    async with app.run_test(size=(100, 30)) as pilot:
        t = await project(pilot, app)
        first = t.watcher
        stale = Batch(first.generation, frozenset({tree}))
        await app.open_folder(other)
        await until(pilot, lambda: first.stopped, "the old project's watcher was not stopped")
        t2 = await project(pilot, app)
        assert t2.watcher.folders == {other.resolve()}
        t._apply_changes(stale)  # a batch of the old project arriving late: nothing happens
        (other / "seen.txt").write_text("")
        await until(pilot, lambda: "seen.txt" in names(t2.root), "the new project is not watched")
        await app.close_folder()
        await until(pilot, lambda: t2.watcher is None, "closing the folder did not stop the watcher")
    await asyncio.sleep(0.3)
    from watchdog.utils import BaseThread
    assert [t for t in threading.enumerate() if isinstance(t, BaseThread)] == []  # no observer left


async def test_ctrl_r_still_refreshes_without_the_watcher(tree, monkeypatch):
    from divide.app import Divide

    monkeypatch.setenv("DIVIDE_NO_WATCH", "1")
    app = Divide(tree, [])
    async with app.run_test(size=(100, 30)) as pilot:
        await until(pilot, lambda: app.project_window() is not None, "no project window")
        t = app.project_window().project_tree
        await until(pilot, lambda: t.root.children, "the project did not load")
        assert t.watcher is None
        (tree / "manual.txt").write_text("")
        await pilot.pause(0.6)
        assert "manual.txt" not in names(t.root)
        t.focus()
        await pilot.press("ctrl+r")
        await until(pilot, lambda: "manual.txt" in names(t.root), "Ctrl+R did not refresh")


async def test_a_filter_survives_outside_changes(tree):
    from divide.app import Divide

    app = Divide(tree, [])
    async with app.run_test(size=(100, 30)) as pilot:
        t = await project(pilot, app)
        t.focus()
        await pilot.press(*"txt")
        await until(pilot, lambda: t.filter_text == "txt", "no filter")
        (tree / "other.txt").write_text("")
        await until(pilot, lambda: "other.txt" in names(t.root), "not shown under the filter")
        assert t.filter_text == "txt"


# ------------------------------------------------------------------ review: generations and threads
async def test_a_folder_closed_or_reloaded_while_it_is_read(tree, monkeypatch):
    from turboframe.ui import explorer as windows  # the tree's listing is TurboFrame's

    from divide.app import Divide

    gate = threading.Event()
    reading = threading.Event()
    real = windows.disk_entries

    def slow(folder, shown):  # the disk is slow: the tree changes while it is read
        reading.set()
        gate.wait(5)
        return real(folder, shown)

    app = Divide(tree, [])
    async with app.run_test(size=(100, 30)) as pilot:
        t = await project(pilot, app)
        await opened(pilot, t, tree / "a")
        monkeypatch.setattr(windows, "disk_entries", slow)
        reloads = []
        original = t.reload_node
        monkeypatch.setattr(t, "reload_node", lambda node: (reloads.append(node.data.path), original(node))[1])

        # 1. the folder closes while its listing is read: nothing is reloaded, nothing fails
        (tree / "a" / "one.txt").write_text("")
        await until(pilot, reading.is_set, "the listing was not read")
        t._node_for(tree / "a").collapse()
        gate.set()
        await pilot.pause(0.5)
        assert tree / "a" not in reloads

        # 2. the folder is reloaded (Ctrl+R) while its listing is read: shown once, no duplicates
        reading.clear(); gate.clear()
        await opened(pilot, t, tree / "a")
        (tree / "a" / "two.txt").write_text("")
        await until(pilot, reading.is_set, "the listing was not read")
        await t.reload_node(t._node_for(tree / "a"))  # the tree changes under the worker
        gate.set()
        await until(pilot, lambda: "two.txt" in names(t._node_for(tree / "a")), "the new file is not shown")
        await pilot.pause(0.5)
        shown = names(t._node_for(tree / "a"))
        assert shown.count("two.txt") == 1 and shown.count("one.txt") == 1

        # 3. the folder disappears while its listing is read
        reading.clear(); gate.clear()
        (tree / "a" / "three.txt").write_text("")
        await until(pilot, reading.is_set, "the listing was not read")
        shutil.rmtree(tree / "a")
        await t.reload_node(t.root)
        gate.set()
        await until(pilot, lambda: "a" not in names(t.root), "the deleted folder is still shown")
        await pilot.pause(0.5)


async def test_an_empty_folder_opened_is_watched_even_when_the_update_runs_first(tree):
    """#29: opening a folder asks for the watched set before Textual marks the folder loaded; when that update
    runs first (a slow machine), the folder is left out, and an empty folder ("b" here) is never populated to
    ask again, so changes in it went unseen ("b did not open" on Windows CI). TurboFrame's explorer asks again
    when Textual queues the folder for loading (divengine/turboframe a8d519d, v0.2.0): the order is forced here."""
    from divide.app import Divide

    app = Divide(tree, [])
    async with app.run_test(size=(100, 30)) as pilot:
        t = await project(pilot, app)
        node = t._node_for(tree / "b")
        assert node is not None and not node.data.loaded and not any((tree / "b").iterdir())  # empty
        node._expanded = True  # opened: Textual has not queued it for loading yet
        t.watcher.set_folders(t.watched_folders())  # the expansion's update, run first: not loaded, left out
        assert tree / "b" not in t.watcher.folders
        t._add_to_load_queue(node)  # Textual queues it: loaded now
        await until(pilot, lambda: tree / "b" in t.watcher.folders, lambda: "b is not watched\n" + watch_state(t, tree / "b"))

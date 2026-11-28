"""#16: a folder read again (an outside change, the save's own notice) while Ctrl+R is still
reloading it must not throw away the files and members the reload unfolds again; a folder
that really changed is still reloaded.

No fixed waits: the reload is held on an event while it reads the project's folder, and it
is let go only once the folder read again has reached its comparison (it waits for the
tree's lock, or, compared at once, it has asked for a reload of its own). Each wait has a
time limit, so a step never reached fails the test instead of hanging it."""

import asyncio
from pathlib import Path

from divide.app import Divide
from divide.ui.windows import ProjectTree
from test_members import labels, project, settle, until  # noqa: F401  (its config fixture too)
from test_members import isolated_config  # noqa: F401

UNFOLDED = ["cart.php", "  Cart", "    - $items: array", "    + add(string $name): self", "  total(): float"]
LIMIT = 10  # seconds: a step not reached by then has not happened


async def unfold(pilot, app):
    await settle(pilot)
    tree = app.project_window().project_tree
    await until(pilot, lambda: len(tree.root.children) == 3)
    cart = next(c for c in tree.root.children if c.label.plain == "cart.php")
    tree.move_cursor(cart)
    await pilot.press("right")
    await settle(pilot)
    cart.children[0].expand()
    await settle(pilot)
    assert labels(tree.root)[:5] == UNFOLDED
    assert tree.watcher is not None
    return tree


def hold_root_load(monkeypatch):
    """Ctrl+R's reload held while it reads the project's folder: the tree is half rebuilt."""
    reading, go_on = asyncio.Event(), asyncio.Event()
    load = ProjectTree._load_directory

    def held(self, node):
        worker = load(self, node)
        if node is not self.root or go_on.is_set():
            return worker

        class Held:
            async def wait(self_):
                reading.set()
                await go_on.wait()
                return await worker.wait()
        return Held()

    monkeypatch.setattr(ProjectTree, "_load_directory", held)
    return reading, go_on


def watch_refresh(tree, monkeypatch):
    """The folder read again, seen at its comparison: `compared` is set when its task waits for
    the tree's lock (held by the reload) or asks for a reload; `reloads` lists those asked."""
    compared, reloads, task = asyncio.Event(), [], {}
    acquire, reload_node = tree.lock.acquire, tree.reload_node

    async def acquiring():
        if asyncio.current_task() is task.get("refresh"):
            compared.set()
        await acquire()

    def reloading(node):
        if asyncio.current_task() is task.get("refresh"):
            reloads.append(node)
            compared.set()
        return reload_node(node)

    monkeypatch.setattr(tree.lock, "acquire", acquiring)  # RLock.__aenter__ calls self.acquire()
    monkeypatch.setattr(tree, "reload_node", reloading)

    def start(folder: Path):
        task["refresh"] = asyncio.ensure_future(tree._refresh_folders([folder]))
        return task["refresh"]
    return start, compared, reloads


async def test_a_folder_read_again_during_a_reload_keeps_what_it_unfolds(tmp_path, monkeypatch):
    root = project(tmp_path)
    app = Divide(root, [])
    async with app.run_test(size=(100, 30)) as pilot:
        tree = await unfold(pilot, app)
        reading, go_on = hold_root_load(monkeypatch)
        start, compared, reloads = watch_refresh(tree, monkeypatch)

        reload = asyncio.ensure_future(tree.reload())
        # not pilot.pause(): it waits for the tree's idle, which waits for the reload's lock
        await asyncio.wait_for(reading.wait(), LIMIT)
        # meanwhile the folder is read again, as an outside change (or the save's notice) makes it
        refresh = start(Path(tree.path))
        await asyncio.wait_for(compared.wait(), LIMIT)  # it has read the disk and reached the tree
        assert not reload.done()  # the tree it reached is the one half rebuilt
        go_on.set()
        await asyncio.wait_for(reload, LIMIT)
        await asyncio.wait_for(refresh, LIMIT)
        await settle(pilot, 20)
        await until(pilot, lambda: labels(tree.root)[:5] == UNFOLDED, tries=60)
        assert reloads == []  # the folder matched the disk once the reload ended: nothing reloaded twice


async def test_a_folder_that_really_changed_is_reloaded(tmp_path, monkeypatch):
    root = project(tmp_path)
    app = Divide(root, [])
    async with app.run_test(size=(100, 30)) as pilot:
        tree = await unfold(pilot, app)
        start, compared, reloads = watch_refresh(tree, monkeypatch)
        (root / "orders.php").write_text("<?php\n", encoding="utf-8")

        await asyncio.wait_for(start(root), LIMIT)
        await settle(pilot, 20)
        assert reloads == [tree.root]
        await until(pilot, lambda: "orders.php" in labels(tree.root), tries=60)


async def test_a_change_during_a_reload_is_still_shown(tmp_path, monkeypatch):
    root = project(tmp_path)
    app = Divide(root, [])
    async with app.run_test(size=(100, 30)) as pilot:
        tree = await unfold(pilot, app)
        reading, go_on = hold_root_load(monkeypatch)
        start, compared, reloads = watch_refresh(tree, monkeypatch)

        reload = asyncio.ensure_future(tree.reload())
        await asyncio.wait_for(reading.wait(), LIMIT)
        # a file made while the reload is held: the reload may or may not have listed it, the
        # folder read again has; whichever, once both end the tree shows it
        (root / "orders.php").write_text("<?php\n", encoding="utf-8")
        refresh = start(root)
        await asyncio.wait_for(compared.wait(), LIMIT)
        go_on.set()
        await asyncio.wait_for(reload, LIMIT)
        await asyncio.wait_for(refresh, LIMIT)
        await settle(pilot, 20)
        await until(pilot, lambda: "orders.php" in labels(tree.root), tries=60)

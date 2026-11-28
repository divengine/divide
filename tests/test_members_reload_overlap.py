"""#16: a folder read again (an outside change, the save's own notice) while Ctrl+R is still
reloading it must not throw away the files and members the reload unfolds again."""

import asyncio
from pathlib import Path

from divide.app import Divide
from divide.ui.windows import ProjectTree
from test_members import labels, project, settle, until  # noqa: F401  (its config fixture too)
from test_members import isolated_config  # noqa: F401


async def test_a_folder_read_again_during_a_reload_keeps_what_it_unfolds(tmp_path, monkeypatch):
    root = project(tmp_path)
    app = Divide(root, [])
    async with app.run_test(size=(100, 30)) as pilot:
        await settle(pilot)
        tree = app.project_window().project_tree
        await until(pilot, lambda: len(tree.root.children) == 3)
        cart = next(c for c in tree.root.children if c.label.plain == "cart.php")
        tree.move_cursor(cart)
        await pilot.press("right")
        await settle(pilot)
        cart.children[0].expand()
        await settle(pilot)
        unfolded = ["cart.php", "  Cart", "    - $items: array", "    + add(string $name): self", "  total(): float"]
        assert labels(tree.root)[:5] == unfolded
        assert tree.watcher is not None

        # Ctrl+R's reload is held while it reads the project's folder: the tree is half rebuilt
        reading = asyncio.Event()
        go_on = asyncio.Event()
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
        reload = asyncio.ensure_future(tree.reload())
        for _ in range(100):  # not pilot.pause(): it waits for the tree's idle, which waits for the reload's lock
            if reading.is_set():
                break
            await asyncio.sleep(0.05)
        assert reading.is_set()
        # meanwhile the folder is read again, as an outside change (or the save's notice) makes it
        refresh = asyncio.ensure_future(tree._refresh_folders([Path(tree.path)]))
        await asyncio.sleep(0.5)  # it reads the disk and compares it with the tree, half rebuilt
        go_on.set()
        await reload
        await refresh
        await settle(pilot, 20)
        await until(pilot, lambda: labels(tree.root)[:5] == unfolded, tries=60)

"""AT-020 Refusing to trust a provider runs nothing, and the next refresh asks again (UC6).

Preconditions: as AT-019; the provider also leaves a witness file when it runs.
Actions: open templates/dto.tpl; Run > Refresh template data; Cancel (Esc); again; Cancel.
Expected: asked both times; no witness file, no snapshot, no process of the test while asking and after.
"""
from divide.app import Divide

import turboframe.testing.terminal as tf

from support import providers
from support.pilot import screen, until, until_on_screen

SIZE = (140, 40)


async def test_a_refused_provider_never_runs(generator_project, box, monkeypatch, evidence, checkpoint, no_process_left):
    box.apply(monkeypatch)
    root = generator_project
    script = root / providers.SCRIPT
    script.write_text(script.read_text(encoding="utf-8").replace(
        "declare(strict_types=1);", "declare(strict_types=1);\nfile_put_contents('ran.txt', 'ran');", 1), encoding="utf-8")
    app = Divide(root, [root / providers.TEMPLATE])
    async with app.run_test(size=SIZE) as pilot:
        try:
            await until_on_screen(pilot, "templates/dto.tpl")
            for _ in range(2):
                await pilot.press("alt+r", "h")
                await until_on_screen(pilot, "It is not a sandbox")
                assert [p for p in tf.marked(box.mark, box.run_id) if "php" in " ".join(p.cmdline())] == []
                await pilot.press("escape")             # Cancel
                await until(pilot, lambda: "It is not a sandbox" not in screen(app), "the question to close")
            checkpoint.pilot(app, "refused-twice", "Asked twice, refused twice: nothing ran")
            assert not (root / "ran.txt").exists() and providers.snapshots(root) == []
        except BaseException:
            (evidence / "screen.txt").write_text(screen(app), encoding="utf-8")
            raise
        await pilot.press("alt+x")
        await until(pilot, lambda: not app.is_running, "divide to exit after Alt+X")
    assert not (root / "ran.txt").exists()

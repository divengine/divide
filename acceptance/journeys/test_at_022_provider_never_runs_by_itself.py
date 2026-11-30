"""AT-022 A provider never runs by itself: not on opening, typing, completing, checking, nor for MCP (UC6, UC4, UC17).

Preconditions: as AT-019; the provider leaves a witness file when it runs.
Actions: open the project with templates/dto.tpl; trust the provider with one refresh (Alt+R, H, T),
then remove its snapshot (Alt+R, V, Remove snapshot) and the witness, so that it is trusted and has no
data; type in the template; ask for completion (Ctrl+Space); Run > Check (Alt+F9); ask divide's MCP
server for div_render of the template.
Expected: no witness file and no PHP of the provider at any point; MCP refuses, saying that the
template has no valid snapshot and that it never runs providers (it does not render with another file).
"""
import json

import pytest

from divide.app import Divide
from divide.mcpserver import tools

from support import providers
from support.pilot import screen, until, until_on_screen

SIZE = (140, 40)


async def test_nothing_runs_the_provider_but_the_user(generator_project, box, monkeypatch, evidence, checkpoint, no_process_left):
    box.apply(monkeypatch)
    root = generator_project
    script = root / providers.SCRIPT
    script.write_text(script.read_text(encoding="utf-8").replace(
        "declare(strict_types=1);", "declare(strict_types=1);\nfile_put_contents('ran.txt', 'ran');", 1), encoding="utf-8")
    app = Divide(root, [root / providers.TEMPLATE])
    async with app.run_test(size=SIZE) as pilot:
        try:
            await until_on_screen(pilot, "templates/dto.tpl")
            await pilot.press("alt+r", "h")                  # trusted the only way there is: by the user
            await until_on_screen(pilot, "It is not a sandbox")
            await pilot.press("t")
            await until(pilot, lambda: providers.snapshots(root), "the snapshot", timeout=30)
            await providers.settled(pilot)
            await pilot.press("alt+r", "v")                  # Run > Template data provider: Remove snapshot
            await until_on_screen(pilot, "Snapshot: valid")
            await pilot.press("v")
            await until(pilot, lambda: providers.snapshots(root) == [], "the snapshot to be removed")
            (root / "ran.txt").unlink()
            await pilot.press("ctrl+end", *"{$cla")
            await pilot.press("ctrl+space")
            await pilot.press("escape")
            await pilot.press("alt+f9")
            await until(pilot, lambda: "press any key" in screen(app) or "Checking" not in screen(app), "the check")
            await pilot.press("escape")
            with pytest.raises(tools.ToolError) as refused:
                await tools.call(tools.Project(root), "div_render", {"template": providers.TEMPLATE})
            assert "no valid snapshot" in str(refused.value) and "never runs providers" in str(refused.value)
            await pilot.pause(1.0)                     # past the lint and include timers that typing started
            assert not (root / "ran.txt").exists() and providers.snapshots(root) == []
            checkpoint.pilot(app, "nothing-ran", "Typed, completed, checked and asked MCP: the provider never ran")
        except BaseException:
            (evidence / "screen.txt").write_text(screen(app), encoding="utf-8")
            raise
        await pilot.press("alt+x")
        await until_on_screen(pilot, "Save")              # the template was changed: do not save it
        await pilot.press("n")
        await until(pilot, lambda: not app.is_running, "divide to exit after Alt+X")
    assert not (root / "ran.txt").exists()
    assert json.loads((root / ".div" / "data-files.json").read_text(encoding="utf-8"))["templates"][providers.TEMPLATE]

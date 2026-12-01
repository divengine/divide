"""AT-021 A provider that fails says why, and the last valid data is kept (UC6).

Preconditions: as AT-019, the provider's time limit set to 2 seconds; trusted and refreshed once in divide.
Actions: the script is replaced, in turn, by one that exits with 1, one that prints JSON that is not
valid, and one that sleeps past the limit; for each, Run > Refresh template data, Refresh (R) on the
script's changes.
Expected: for each, Messages says why (exit code 1; no valid JSON with its line and column; longer
than 2s and stopped), the snapshot still holds the first refresh's data and records the failure; the
sleeping PHP is stopped; no process of the test is left.
"""
import json

from divide.app import Divide

import turboframe.testing.terminal as tf

from support import providers
from support.pilot import screen, until, until_on_screen

SIZE = (140, 40)
FAILING = [
    ("<?php fwrite(STDERR, 'no model'); exit(1);", "exit code 1"),
    ("<?php echo '{\"class\": ';", "no valid JSON"),
    ("<?php sleep(30); echo '{}';", "longer than 2s"),
]


async def refresh(pilot, app, first: bool) -> None:
    await pilot.press("alt+r", "h")
    await until_on_screen(pilot, "It is not a sandbox" if first else "The script changed since the last refresh")
    await pilot.press("t" if first else "r")


async def test_failures_keep_the_last_valid_data(generator_project, box, monkeypatch, evidence, checkpoint, no_process_left):
    box.apply(monkeypatch)
    root = generator_project
    providers.set_provider(root, php=providers.SCRIPT, args=["model/package_info.json"], timeout_seconds=2)
    app = Divide(root, [root / providers.TEMPLATE])
    async with app.run_test(size=SIZE) as pilot:
        try:
            await until_on_screen(pilot, "templates/dto.tpl")
            await refresh(pilot, app, first=True)
            await until(pilot, lambda: (providers.snapshot(root) or {}).get("data"), "the first snapshot", timeout=30)
            good = providers.snapshot(root)["data"]
            assert good["class"] == "PackageInfo"
            for script, why in FAILING:
                (root / providers.SCRIPT).write_text(script, encoding="utf-8")
                await providers.settled(pilot)
                await refresh(pilot, app, first=False)
                await until(pilot, lambda: why in ((providers.snapshot(root) or {}).get("failure") or {}).get("message", ""),
                            f"the failure ({why}) to be recorded", timeout=30)
                await providers.settled(pilot)
                await until_on_screen(pilot, why)                       # in Messages
                assert "The last valid data is kept" in screen(app)
                checkpoint.pilot(app, "failure-" + ("exit" if "exit" in why else "json" if "JSON" in why else "timeout"),
                                 f"Messages says why ({why}) and that the last valid data is kept")
                assert providers.snapshot(root)["data"] == good
                await until(pilot, lambda: not [p for p in tf.marked(box.mark, box.run_id) if "php" in " ".join(p.cmdline())],
                            "the provider's PHP to be gone")
            (evidence / "snapshot.json").write_text(json.dumps(providers.snapshot(root)["failure"], indent=1), encoding="utf-8")
        except BaseException:
            (evidence / "screen.txt").write_text(screen(app), encoding="utf-8")
            raise
        await providers.settled(pilot)
        await pilot.press("alt+x")
        await until(pilot, lambda: not app.is_running, "divide to exit after Alt+X")

"""AT-023 A script changed after a refresh is shown as stale, and its changes before it runs again (UC6).

Preconditions: as AT-019; trusted and refreshed once in divide.
Actions: change the script (it adds a field); Run > Template data provider (Alt+R, V); Close;
Run > Refresh template data; Refresh (R) on the changes shown.
Expected: the provider box says the snapshot is stale, without running anything (the snapshot is
unchanged); the refresh first shows the added line; after it, the snapshot has the new field and
is valid again.
"""
from divide.app import Divide

from support import providers
from support.pilot import screen, until, until_on_screen

SIZE = (140, 40)
ADDED = "$model['generated_by'] = 'divide';"


async def test_a_changed_script_is_stale_until_refreshed(generator_project, box, monkeypatch, evidence, checkpoint, no_process_left):
    box.apply(monkeypatch)
    root = generator_project
    app = Divide(root, [root / providers.TEMPLATE])
    async with app.run_test(size=SIZE) as pilot:
        try:
            await until_on_screen(pilot, "templates/dto.tpl")
            await pilot.press("alt+r", "h")
            await until_on_screen(pilot, "It is not a sandbox")
            await pilot.press("t")
            await until(pilot, lambda: (providers.snapshot(root) or {}).get("data"), "the first snapshot", timeout=30)
            await providers.settled(pilot)
            first = providers.snapshot(root)
            script = root / providers.SCRIPT
            text = script.read_text(encoding="utf-8")
            line = next(x for x in text.splitlines() if x.startswith("$model = json_decode("))
            script.write_text(text.replace(line, line + "\n" + ADDED, 1), encoding="utf-8")  # one line added

            await pilot.press("alt+r", "v")                # Run > Template data pro~v~ider...
            await until_on_screen(pilot, "stale: the script changed since")
            checkpoint.pilot(app, "stale", "The provider box says the snapshot is stale; nothing ran")
            assert providers.snapshot(root) == first
            await pilot.press("escape")                    # Close
            await until(pilot, lambda: "stale: the script changed since" not in screen(app), "the box to close")

            await pilot.press("alt+r", "h")
            await until_on_screen(pilot, "The script changed since the last refresh")
            assert "+" + ADDED in screen(app)
            checkpoint.pilot(app, "changes-shown", "The next refresh shows the added line first")
            await pilot.press("r")
            await until(pilot, lambda: providers.snapshot(root)["data"].get("generated_by") == "divide",
                        "the refreshed snapshot", timeout=30)
            await providers.settled(pilot)
            await pilot.press("alt+r", "v")
            await until_on_screen(pilot, "Snapshot: valid")
            checkpoint.pilot(app, "valid-again", "After the refresh, the snapshot is valid again")
            await pilot.press("escape")
        except BaseException:
            (evidence / "screen.txt").write_text(screen(app), encoding="utf-8")
            raise
        await providers.settled(pilot)
        await pilot.press("alt+x")
        await until(pilot, lambda: not app.is_running, "divide to exit after Alt+X")

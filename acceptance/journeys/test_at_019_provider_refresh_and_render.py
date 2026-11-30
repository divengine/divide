"""AT-019 A template's data comes from the generator's own provider: refresh, trust, render (UC6, UC4).

Preconditions: a copy of examples/generator with its Composer packages; its .div/data-files.json gives
templates/dto.tpl the provider tools/template-data.php (the generator's template_data()); no
snapshot; no settings (nothing trusted).
Actions: open the project with templates/dto.tpl; Run > Refresh template data (Alt+R, H); the trust
question names the script and says it is real PHP, not a sandbox: Trust and refresh (T); Ctrl+F9.
Expected: one snapshot is written under .div/data-snapshots (kept out of git by its .gitignore); the
render in Output is, byte for byte, what the generator's own render() gives for the model (PHP run by
the test, not by divide); no process of the test is left.
"""
from divide.app import Divide

from support import providers
from support.pilot import screen, until, until_on_screen

SIZE = (140, 40)


async def test_refresh_trust_and_render_like_the_generator(generator_project, box, monkeypatch, evidence, checkpoint, no_process_left):
    box.apply(monkeypatch)
    root = generator_project
    expected = providers.expected_dto(root)
    app = Divide(root, [root / providers.TEMPLATE])
    async with app.run_test(size=SIZE) as pilot:
        try:
            await until_on_screen(pilot, "templates/dto.tpl")
            await pilot.press("alt+r", "h")                 # Run > Refres~h~ template data
            await until_on_screen(pilot, "It is not a sandbox")
            assert providers.SCRIPT in screen(app) and providers.snapshots(root) == []
            checkpoint.pilot(app, "trust-question", "The trust question names the script: real PHP, not a sandbox")
            await pilot.press("t")                          # Trust and refresh
            await until(pilot, lambda: providers.snapshots(root), "the snapshot to be written", timeout=30)
            await providers.settled(pilot)
            assert (root / providers.SNAPSHOTS / ".gitignore").read_text(encoding="utf-8").strip().endswith("*")
            await pilot.press("ctrl+f9")                    # Run > Run: the template, with its snapshot
            await until(pilot, lambda: app.output_window() is not None and app.output_window().view.text.strip(),
                        "the render in Output", timeout=30)
            assert app.output_window().view.text.rstrip("\n") == expected.rstrip("\n")
            checkpoint.pilot(app, "rendered", "Ctrl+F9 rendered the template with the snapshot, as the generator does")
            await providers.settled(pilot)
        except BaseException:
            (evidence / "screen.txt").write_text(screen(app), encoding="utf-8")
            raise
        await providers.settled(pilot)
        await pilot.press("alt+x")
        await until(pilot, lambda: not app.is_running, "divide to exit after Alt+X")

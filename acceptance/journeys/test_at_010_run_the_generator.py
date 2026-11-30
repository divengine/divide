"""AT-010 Run examples/generator from divide and get artifacts that say what the model says (UC20).

Preconditions: a copy of examples/generator with its Composer packages (Div, Runner); no build/,
no saved run; no settings.
Actions: open the project with its Flow (``divide PROJECT flows/generate_php_dto.yml``), Alt+1, Ctrl+F9,
type ``generate.json`` as the initial context, Enter (Run); then the same again (after a run the
Output window has the focus, so Alt+1 goes back to the Flow first).
Expected:
- the first run ends ``done`` (the progress box and the Output window say so) and its report says
  the class was generated;
- the artifacts pass the independent check (:mod:`support.generated`): ``php -l``, the class read
  back through Reflection has the model's fields, types and nullability as promoted readonly
  properties, ``fromArray()``/``toArray()``, the README lists every field, the manifest's hashes are
  the files';
- the second run ends ``done``, skips generation (``regenerated: false``) and leaves both files
  byte for byte as they were;
- no process of the test is left once divide exits.
"""
from divide.app import Divide

from support import generated
from support.pilot import screen, until, until_on_screen

FLOW = "flows/generate_php_dto.yml"
SIZE = (140, 40)


def stamp(path):
    return path.stat().st_mtime_ns if path.exists() else None


async def run_once(pilot, root) -> None:
    """One run from the keyboard, until it has ended: its report rewritten and the progress box gone."""
    report = root / "build" / "report.json"
    before = stamp(report)
    await pilot.press("alt+1")                      # window 1, the Flow: after a run, Output has the focus
    await pilot.press("ctrl+f9")                    # Run > Run, on a Flow: the Run Flow dialog
    await until_on_screen(pilot, "a JSON object typed here")  # the dialog's own label, not the log's words
    await pilot.press(*"generate.json")             # the field is selected: typing replaces it
    await pilot.press("enter")                      # Run
    await until(pilot, lambda: stamp(report) != before, "the run to write build/report.json", timeout=60)
    if "press any key" in screen(pilot.app):        # the progress box also closes on its own
        await pilot.press("escape")
    await until(pilot, lambda: "Running Flow" not in screen(pilot.app), "the progress box to close")


async def test_the_generator_runs_from_divide_and_its_artifacts_check(generator_project, box, monkeypatch,
                                                                     evidence, checkpoint, no_process_left):
    box.apply(monkeypatch)
    root = generator_project
    app = Divide(root, [root / FLOW])
    async with app.run_test(size=SIZE) as pilot:
        try:
            await until_on_screen(pilot, "generate_php_dto.yml")
            checkpoint.pilot(app, "flow-opened", "The generator's Flow, open in divide")
            await run_once(pilot, root)
            await until_on_screen(pilot, "State: done")
            checkpoint.pilot(app, "first-run-done", "The first run ended done")

            problems = generated.check(root)
            assert problems == [], "\n".join(problems)
            assert generated.report(root)["regenerated"] is True
            first = {p: generated.sha256(root / "build" / p) for p in ("src/PackageInfo.php", "README.md")}

            await run_once(pilot, root)
            await until_on_screen(pilot, "State: done")
            assert generated.report(root)["regenerated"] is False
            assert {p: generated.sha256(root / "build" / p) for p in first} == first
            assert generated.check(root) == []
            checkpoint.pilot(app, "second-run-done", "The second run ended done and skipped generation")
        except BaseException:
            (evidence / "screen.txt").write_text(screen(app), encoding="utf-8")
            raise
        await pilot.press("alt+x")
        await until(pilot, lambda: not app.is_running, "divide to exit after Alt+X")

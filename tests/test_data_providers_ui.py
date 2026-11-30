"""Run > Refresh template data and Run > Template data provider (H1b) in divide.

The provider runs only when the user asks and trusts it; a render of a template whose provider has
no valid snapshot never takes another file; a changed script is shown before it runs again. The
provider leaves a witness file when it runs. Needs php; the renders need Div (DIVIDE_DIV_PHP)."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest

from divide.app import Divide
from divide.run import datafiles
from divide.run import dataprovider as dp
from divide.run.datafiles import Provider
from divide.run.render import ENV_ENGINE
from divide.ui.dialogs import MessageBox
from divide.ui.progress import ProgressScreen

pytestmark = pytest.mark.skipif(shutil.which("php") is None, reason="php not in PATH")
ENGINE = os.environ.get(ENV_ENGINE)
needs_div = pytest.mark.skipif(not (ENGINE and Path(ENGINE).is_file()), reason=f"needs {ENV_ENGINE} pointing to Div")

WITNESS = "ran.txt"
SCRIPT = """<?php
file_put_contents('ran.txt', 'ran');
$model = json_decode(file_get_contents($argv[1]), true);
echo json_encode($model);
"""
PROVIDER = Provider("templates/dto.tpl", "tools/data.php", ("model/info.json",))


def project(tmp_path: Path) -> Path:
    root = (tmp_path / "gen").resolve()
    for folder in ("templates", "tools", "model"):
        (root / folder).mkdir(parents=True)
    (root / "templates" / "dto.tpl").write_text("class {$class}", encoding="utf-8")
    (root / "templates" / "dto.json").write_text('{"class": "Convention"}', encoding="utf-8")  # never used instead
    (root / "model" / "info.json").write_text('{"class": "PackageInfo"}', encoding="utf-8")
    (root / "tools" / "data.php").write_text(SCRIPT, encoding="utf-8")
    assert datafiles.choose_provider(root, root / "templates" / "dto.tpl", PROVIDER) is None
    return root


async def refreshed(root: Path) -> None:
    """Trusted and refreshed before divide opens; the witness removed."""
    dp.trust(root, PROVIDER)
    assert (await dp.refresh(root, PROVIDER, reviewed=dp.review(root, PROVIDER).sha256)).ok
    (root / WITNESS).unlink()


async def until(pilot, condition, tries: int = 200) -> None:
    for _ in range(tries):
        if condition():
            return
        await pilot.pause(0.05)
    raise AssertionError("never happened")


def box(app) -> MessageBox | None:
    found = app.screen.query(MessageBox)
    return found.first() if found else None


def progress(app) -> bool:
    return any(isinstance(screen, ProgressScreen) for screen in app.screen_stack)


def box_text(app) -> str:
    found = box(app)
    return found._text if found is not None else ""


async def menu(pilot, letter: str) -> None:
    await pilot.press("alt+r", letter)  # Run > Refres~h~ template data / Template data pro~v~ider...


async def test_opening_typing_and_completing_run_nothing(tmp_path):
    root = project(tmp_path)
    tpl = root / "templates" / "dto.tpl"
    app = Divide(root, [tpl])
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause()
        editor = app.active_editor().editor
        assert app.provider_for(tpl) == PROVIDER
        await pilot.press("end", "x")
        data = app.completion_data_for(editor)
        assert not isinstance(data, dict) or "class" not in data  # no snapshot: no data, not the convention's file
        await pilot.pause(0.5)  # past the lint and include timers
    assert not (root / WITNESS).exists()


async def test_completion_uses_the_snapshot_without_running_it(tmp_path):
    root = project(tmp_path)
    await refreshed(root)
    tpl = root / "templates" / "dto.tpl"
    app = Divide(root, [tpl])
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause()
        assert app.completion_data_for(app.active_editor().editor)["class"] == "PackageInfo"
    assert not (root / WITNESS).exists()


@needs_div
async def test_the_first_refresh_asks_for_trust_then_the_render_uses_the_snapshot(tmp_path):
    root = project(tmp_path)
    app = Divide(root, [root / "templates" / "dto.tpl"])
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        await menu(pilot, "h")
        await until(pilot, lambda: box(app) is not None)
        text = box_text(app)
        assert "tools/data.php" in text and "model/info.json" in text and "not a sandbox" in text
        assert not (root / WITNESS).exists()
        await pilot.press("t")  # ~T~rust and refresh
        await until(pilot, lambda: dp.read(root, PROVIDER).usable)
        await until(pilot, lambda: not progress(app) and box(app) is None)  # the box closes by itself
        assert dp.trusted(root, PROVIDER)
        await pilot.press("ctrl+f9")
        await until(pilot, lambda: app.output_window() is not None and app.output_window().view.text == "class PackageInfo")


async def test_refusing_trust_runs_nothing_and_asks_again(tmp_path):
    root = project(tmp_path)
    app = Divide(root, [root / "templates" / "dto.tpl"])
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        for _ in range(2):
            await menu(pilot, "h")
            await until(pilot, lambda: box(app) is not None)
            assert "not a sandbox" in box_text(app)
            await pilot.press("escape")
            await until(pilot, lambda: box(app) is None)
        assert not dp.trusted(root, PROVIDER)
    assert not (root / WITNESS).exists() and not (root / ".div" / dp.FOLDER).exists()


@needs_div
async def test_a_render_without_a_snapshot_never_takes_another_file(tmp_path):
    root = project(tmp_path)
    dp.trust(root, PROVIDER)
    app = Divide(root, [root / "templates" / "dto.tpl"])
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        await pilot.press("ctrl+f9")
        await until(pilot, lambda: box(app) is not None)
        assert "no valid snapshot" in box_text(app) and "not rendered with another file" in box_text(app)
        await pilot.press("escape")
        await until(pilot, lambda: box(app) is None)
        await pilot.pause(0.3)
        out = app.output_window()
        assert out is None or "Convention" not in out.view.text
    assert not (root / WITNESS).exists()


async def test_a_changed_script_is_shown_before_it_runs_again(tmp_path):
    root = project(tmp_path)
    await refreshed(root)
    script = root / "tools" / "data.php"
    script.write_text(SCRIPT.replace("echo json_encode($model);", "$model['extra'] = 1;\necho json_encode($model);"), encoding="utf-8")
    app = Divide(root, [root / "templates" / "dto.tpl"])
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        await menu(pilot, "h")
        await until(pilot, lambda: box(app) is not None)
        assert "+$model['extra'] = 1;" in box_text(app)
        await pilot.press("escape")
        await until(pilot, lambda: box(app) is None)
        assert not (root / WITNESS).exists()
        await menu(pilot, "h")
        await until(pilot, lambda: box(app) is not None)
        await pilot.press("r")  # ~R~efresh
        await until(pilot, lambda: dp.read(root, PROVIDER).data.get("extra") == 1)
    assert (root / WITNESS).exists()


async def test_a_failed_refresh_says_why_and_keeps_the_last_data(tmp_path):
    root = project(tmp_path)
    await refreshed(root)
    (root / "tools" / "data.php").write_text("<?php fwrite(STDERR, 'PHP Warning:  broken in /x.php on line 2'); exit(1);",
                                             encoding="utf-8")
    app = Divide(root, [root / "templates" / "dto.tpl"])
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        await menu(pilot, "h")
        await until(pilot, lambda: box(app) is not None)
        await pilot.press("r")
        await until(pilot, lambda: dp.read(root, PROVIDER).failure is not None)
        tpl = root / "templates" / "dto.tpl"
        await until(pilot, lambda: any("exit code 1" in i.text for i in app.provider_messages.get(tpl, [])))
        texts = [i.text for i in app.provider_items(tpl)]
        assert any("last valid data is kept" in t for t in texts)
        assert dp.read(root, PROVIDER).data == {"class": "PackageInfo"}


async def test_trust_is_withdrawn_and_the_snapshot_removed_from_the_provider_box(tmp_path):
    root = project(tmp_path)
    await refreshed(root)
    app = Divide(root, [root / "templates" / "dto.tpl"])
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        await menu(pilot, "v")
        await until(pilot, lambda: box(app) is not None)
        assert "Trusted: yes" in box_text(app) and "Snapshot: valid" in box_text(app)
        await pilot.press("w")  # ~W~ithdraw trust
        await until(pilot, lambda: not dp.trusted(root, PROVIDER))
        await until(pilot, lambda: box(app) is None)
        await menu(pilot, "v")
        await until(pilot, lambda: box(app) is not None)
        await pilot.press("v")  # Remo~v~e snapshot
        await until(pilot, lambda: not dp.read(root, PROVIDER).usable)
    assert not (root / WITNESS).exists()
    assert json.loads((root / datafiles.FILE).read_text(encoding="utf-8"))["templates"]["templates/dto.tpl"]["provider"]


async def test_enter_in_the_trust_question_cancels(tmp_path):
    """Cancel is the trust question's first choice: Enter alone never runs the script."""
    root = project(tmp_path)
    app = Divide(root, [root / "templates" / "dto.tpl"])
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        await menu(pilot, "h")
        await until(pilot, lambda: box(app) is not None)
        await pilot.pause()
        default = [b for b in box(app).query("Button") if b.is_default]
        assert [b.id for b in default] == ["cancel"]
        await pilot.press("enter")
        await until(pilot, lambda: box(app) is None)
        assert not dp.trusted(root, PROVIDER)
    assert not (root / WITNESS).exists()


async def test_diagnostics_belong_to_the_template_whose_provider_ran(tmp_path):
    root = project(tmp_path)
    (root / "templates" / "other.tpl").write_text("{$class}", encoding="utf-8")
    other = Provider("templates/other.tpl", "tools/other.php")
    (root / "tools" / "other.php").write_text("<?php echo '{}';", encoding="utf-8")
    assert datafiles.choose_provider(root, root / "templates" / "other.tpl", other) is None
    await refreshed(root)
    (root / "tools" / "data.php").write_text("<?php exit(1);", encoding="utf-8")
    tpl = root / "templates" / "dto.tpl"
    app = Divide(root, [root / "templates" / "other.tpl", tpl])
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        await menu(pilot, "h")
        await until(pilot, lambda: box(app) is not None)
        await pilot.press("r")
        await until(pilot, lambda: any("exit code 1" in i.text for i in app.provider_items(tpl)))
        assert app.provider_items(root / "templates" / "other.tpl") == []  # not another template's failure


@needs_div
async def test_an_invalid_provider_entry_never_renders_with_the_convention(tmp_path):
    root = project(tmp_path)
    (root / datafiles.FILE).write_text(json.dumps({"templates": {"templates/dto.tpl": {"provider": {"php": "/etc/x.php"}}}}),
                                       encoding="utf-8")
    tpl = root / "templates" / "dto.tpl"
    app = Divide(root, [tpl])
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        assert tpl in app.invalid_providers and "must be a path inside the project" in app.provider_items(tpl)[0].text
        data = app.completion_data_for(app.active_editor().editor)
        assert not isinstance(data, dict) or "class" not in data
        await pilot.press("ctrl+f9")
        await until(pilot, lambda: box(app) is not None)
        assert "is not valid" in box_text(app) and "not rendered with another file" in box_text(app)
        await pilot.press("escape")
        await until(pilot, lambda: box(app) is None)
        out = app.output_window()
        assert out is None or "Convention" not in out.view.text


async def test_a_refresh_whose_snapshot_cannot_be_kept_is_reported_as_failed(tmp_path):
    root = project(tmp_path)
    dp.trust(root, PROVIDER)
    (root / ".div" / dp.FOLDER).write_text("a file where the folder goes", encoding="utf-8")
    tpl = root / "templates" / "dto.tpl"
    app = Divide(root, [tpl])
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        await menu(pilot, "h")
        await until(pilot, lambda: any("Error:" in i.text for i in app.provider_items(tpl)))
        assert any(dp.FOLDER in i.text for i in app.provider_items(tpl))
        assert not any("data refreshed" in i.text for i in app.provider_items(tpl))


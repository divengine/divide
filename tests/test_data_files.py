"""Run > Data file: the data file chosen for a template is remembered in .div/data-files.json.

The file keeps paths relative to the project, and nothing else. Without a choice, Div's convention
holds (page.tpl takes page.json). A file divide cannot read as that shape is never overwritten.
"""
import json
from pathlib import Path

import pytest

from divide.app import Divide
from divide.run import datafiles
from divide.ui.dialogs import FileDialog

FILE = Path(".div") / "data-files.json"


def project(tmp_path: Path) -> Path:
    root = tmp_path / "gen"
    (root / "templates").mkdir(parents=True)
    (root / "fixtures").mkdir()
    (root / "templates" / "dto.tpl").write_text("{$class}", encoding="utf-8")
    (root / "fixtures" / "dto.json").write_text('{"class": "PackageInfo"}', encoding="utf-8")
    return root.resolve()


def stored(root: Path) -> dict:
    return json.loads((root / FILE).read_text(encoding="utf-8"))


# ---------------------------------------------------------------- the file


def test_a_choice_is_kept_as_project_paths_and_read_back(tmp_path):
    root = project(tmp_path)
    tpl, data = root / "templates" / "dto.tpl", root / "fixtures" / "dto.json"
    assert datafiles.choose(root, tpl, data) is None
    assert stored(root) == {"templates": {"templates/dto.tpl": "fixtures/dto.json"}}
    assert datafiles.load(root).chosen == {tpl: data}


def test_without_the_file_there_is_no_choice_and_no_problem(tmp_path):
    choices = datafiles.load(project(tmp_path))
    assert choices.chosen == {} and choices.problems == []


def test_forgetting_a_choice_keeps_the_other_entries_and_keys(tmp_path):
    root = project(tmp_path)
    (root / FILE).parent.mkdir()
    (root / FILE).write_text(json.dumps({"note": "team", "templates": {
        "templates/dto.tpl": "fixtures/dto.json", "templates/readme.tpl": "fixtures/dto.json"}}), encoding="utf-8")
    assert datafiles.choose(root, root / "templates" / "dto.tpl", None) is None
    assert stored(root) == {"note": "team", "templates": {"templates/readme.tpl": "fixtures/dto.json"}}


def test_a_file_that_is_not_valid_json_is_reported_and_never_overwritten(tmp_path):
    root = project(tmp_path)
    (root / FILE).parent.mkdir()
    (root / FILE).write_text("{broken", encoding="utf-8")
    problem = datafiles.choose(root, root / "templates" / "dto.tpl", root / "fixtures" / "dto.json")
    assert problem and "not valid JSON" in problem
    assert (root / FILE).read_text(encoding="utf-8") == "{broken"
    assert datafiles.load(root).problems


def test_a_file_of_another_shape_is_never_overwritten(tmp_path):
    root = project(tmp_path)
    (root / FILE).parent.mkdir()
    (root / FILE).write_text('{"templates": ["dto.tpl"]}', encoding="utf-8")
    assert datafiles.choose(root, root / "templates" / "dto.tpl", None)
    assert (root / FILE).read_text(encoding="utf-8") == '{"templates": ["dto.tpl"]}'


def test_paths_outside_the_project_are_not_remembered(tmp_path):
    root = project(tmp_path)
    outside = tmp_path / "elsewhere.json"
    outside.write_text("{}", encoding="utf-8")
    assert "outside the project" in datafiles.choose(root, root / "templates" / "dto.tpl", outside)
    assert "outside the project" in datafiles.choose(root, outside, root / "fixtures" / "dto.json")
    assert not (root / FILE).exists()


def test_entries_that_leave_the_project_are_skipped_when_read_and_kept_in_the_file(tmp_path):
    root = project(tmp_path)
    (root / FILE).parent.mkdir()
    bad = {"templates/dto.tpl": "../secret.json", "/etc/x.tpl": "fixtures/dto.json", "C:/x.tpl": "a.json"}
    (root / FILE).write_text(json.dumps({"templates": bad}), encoding="utf-8")
    choices = datafiles.load(root)
    assert choices.chosen == {} and len(choices.problems) == 3
    datafiles.choose(root, root / "templates" / "readme.tpl", root / "fixtures" / "dto.json")
    assert stored(root)["templates"] == {**bad, "templates/readme.tpl": "fixtures/dto.json"}


def test_a_renamed_file_or_folder_is_followed(tmp_path):
    root = project(tmp_path)
    datafiles.choose(root, root / "templates" / "dto.tpl", root / "fixtures" / "dto.json")
    assert datafiles.moved(root, root / "fixtures" / "dto.json", root / "fixtures" / "package.json") is None
    assert stored(root)["templates"] == {"templates/dto.tpl": "fixtures/package.json"}
    assert datafiles.moved(root, root / "templates", root / "tpl") is None
    assert stored(root)["templates"] == {"tpl/dto.tpl": "fixtures/package.json"}


# ---------------------------------------------------------------- in divide


async def settle(pilot, n=4):
    for _ in range(n):
        await pilot.pause()


async def open_data_file_dialog(app, pilot) -> FileDialog:
    await pilot.press("alt+r", "d")  # Run > Data file...
    await settle(pilot)
    return app.screen.query_one(FileDialog)


async def test_the_choice_holds_when_the_project_is_opened_again(tmp_path):
    root = project(tmp_path)
    tpl, data = root / "templates" / "dto.tpl", root / "fixtures" / "dto.json"
    app = Divide(root, [tpl])
    async with app.run_test(size=(100, 30)) as pilot:
        await settle(pilot)
        assert app.data_file_for(tpl) == root / "templates" / "dto.json"  # Div's convention
        dialog = await open_data_file_dialog(app, pilot)
        assert not dialog.query("#default")  # nothing chosen yet: nothing to reset
        dialog.input.data = str(data)
        await pilot.press("enter")
        await settle(pilot)
        assert app.data_file_for(tpl) == data
    assert stored(root) == {"templates": {"templates/dto.tpl": "fixtures/dto.json"}}

    again = Divide(root, [tpl])
    async with again.run_test(size=(100, 30)) as pilot:
        await settle(pilot)
        assert again.data_file_for(tpl) == data


async def test_default_goes_back_to_divs_convention(tmp_path):
    root = project(tmp_path)
    tpl = root / "templates" / "dto.tpl"
    datafiles.choose(root, tpl, root / "fixtures" / "dto.json")
    app = Divide(root, [tpl])
    async with app.run_test(size=(100, 30)) as pilot:
        await settle(pilot)
        dialog = await open_data_file_dialog(app, pilot)
        assert dialog.query("#default")
        await pilot.press("alt+d")  # ~D~efault
        await settle(pilot)
        assert not app.screen.query(FileDialog)
        assert app.data_file_for(tpl) == root / "templates" / "dto.json"
    assert stored(root) == {"templates": {}}


async def test_a_broken_file_is_reported_on_opening_and_left_as_it_is(tmp_path):
    root = project(tmp_path)
    (root / FILE).parent.mkdir()
    (root / FILE).write_text("{broken", encoding="utf-8")
    app = Divide(root, [root / "templates" / "dto.tpl"])
    notes: list[str] = []
    async with app.run_test(size=(100, 30)) as pilot:
        app.notify = lambda message, **kw: notes.append(str(message))  # type: ignore[method-assign]
        app.load_data_files()
        await settle(pilot)
        assert any("not valid JSON" in n for n in notes)
        assert app.data_file_for(root / "templates" / "dto.tpl") == root / "templates" / "dto.json"
    assert (root / FILE).read_text(encoding="utf-8") == "{broken"


async def test_a_rename_in_the_project_window_is_followed_in_the_file(tmp_path):
    root = project(tmp_path)
    tpl, data = root / "templates" / "dto.tpl", root / "fixtures" / "dto.json"
    datafiles.choose(root, tpl, data)
    app = Divide(root, [tpl])
    async with app.run_test(size=(100, 30)) as pilot:
        await settle(pilot)
        renamed = root / "fixtures" / "package.json"
        data.rename(renamed)
        app.paths_moved(data, renamed)  # what the project window calls after it renames a file
        assert app.data_file_for(tpl) == renamed
    assert stored(root) == {"templates": {"templates/dto.tpl": "fixtures/package.json"}}


def test_the_default_buttons_hotkey_is_free_in_every_language():
    """Alt+<its letter> must reach the button: no application-wide Alt binding may take it (Alt+P is
    the command palette, Alt+X exits), and it must fit the button (12 columns, 2 of them padding)."""
    import re
    from babel.messages.pofile import read_po
    from divide import i18n
    from divide.app import Divide
    taken = {key.strip() for b in Divide.BINDINGS for key in b.key.split(",") if key.strip().startswith("alt+")}
    labels = {"en": "~D~efault"}
    for po in i18n.LOCALE_DIR.glob("*/LC_MESSAGES/divide.po"):
        with po.open("rb") as f:
            message = read_po(f).get("~D~efault")
        labels[po.parent.parent.name] = message.string
    for language, label in labels.items():
        hotkey = re.search(r"~(.)~", label).group(1).lower()
        assert f"alt+{hotkey}" not in taken, f"{language}: Alt+{hotkey.upper()} is taken"
        assert len(label.replace("~", "")) <= 10, f"{language}: {label!r} does not fit the button"


# ---------------------------------------------------------------- never outside the project


def link(path: Path, target: Path, directory: bool = False) -> None:
    try:
        path.symlink_to(target, target_is_directory=directory)
    except OSError:
        pytest.skip("this system does not let the test make a symbolic link")


def outside_mapping(tmp_path: Path) -> Path:
    """A folder outside the project, with a data-files.json of its own."""
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "data-files.json").write_text('{"templates": {"templates/dto.tpl": "fixtures/dto.json"}}',
                                               encoding="utf-8")
    return elsewhere


def snapshot(folder: Path) -> dict:
    return {p.name: p.read_bytes() for p in folder.iterdir()}


def test_a_div_folder_that_links_outside_is_neither_read_nor_written(tmp_path):
    root = project(tmp_path)
    elsewhere = outside_mapping(tmp_path)
    before = snapshot(elsewhere)
    link(root / ".div", elsewhere, directory=True)
    choices = datafiles.load(root)
    assert choices.chosen == {} and any("leads outside the project" in p for p in choices.problems)
    problem = datafiles.choose(root, root / "templates" / "dto.tpl", None)
    assert problem and "leads outside the project" in problem
    assert datafiles.moved(root, root / "templates", root / "tpl")
    assert snapshot(elsewhere) == before  # nothing written, nothing added (no temporary file either)


def test_a_data_files_json_that_is_a_link_is_neither_read_nor_written(tmp_path):
    root = project(tmp_path)
    elsewhere = outside_mapping(tmp_path)
    before = snapshot(elsewhere)
    (root / ".div").mkdir()
    link(root / FILE, elsewhere / "data-files.json")
    assert any("symbolic link" in p for p in datafiles.load(root).problems)
    assert datafiles.load(root).chosen == {}
    assert "symbolic link" in datafiles.choose(root, root / "templates" / "dto.tpl", root / "fixtures" / "dto.json")
    assert (root / FILE).is_symlink() and snapshot(elsewhere) == before


def test_a_dangling_div_link_is_not_followed_to_create_a_folder(tmp_path):
    root = project(tmp_path)
    target = tmp_path / "made-by-divide"
    link(root / ".div", target, directory=True)
    assert datafiles.choose(root, root / "templates" / "dto.tpl", root / "fixtures" / "dto.json")
    assert not target.exists()


def test_a_planted_temporary_file_or_link_is_never_followed(tmp_path):
    root = project(tmp_path)
    elsewhere = outside_mapping(tmp_path)
    before = snapshot(elsewhere)
    (root / ".div").mkdir()
    link(root / ".div" / "data-files.json.tmp", elsewhere / "data-files.json")  # the old fixed name
    assert datafiles.choose(root, root / "templates" / "dto.tpl", root / "fixtures" / "dto.json") is None
    assert stored(root) == {"templates": {"templates/dto.tpl": "fixtures/dto.json"}}
    assert snapshot(elsewhere) == before
    assert sorted(p.name for p in (root / ".div").iterdir()) == ["data-files.json", "data-files.json.tmp"]


def test_a_div_link_inside_the_project_is_followed(tmp_path):
    root = project(tmp_path)
    (root / "settings").mkdir()
    link(root / ".div", root / "settings", directory=True)
    assert datafiles.choose(root, root / "templates" / "dto.tpl", root / "fixtures" / "dto.json") is None
    assert json.loads((root / "settings" / "data-files.json").read_text(encoding="utf-8"))["templates"]
    assert datafiles.load(root).chosen == {root / "templates" / "dto.tpl": root / "fixtures" / "dto.json"}

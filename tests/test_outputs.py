"""What a run changed in an output folder (H2): looks before and after, compared, as Git's diff."""

import os
import sys
from pathlib import Path

import pytest

from turboframe.git import parse_diff
from divide.run import outputs


def write(path: Path, text: str | bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
    return path


def test_the_folder_is_one_of_the_projects(tmp_path):
    (tmp_path / "build").mkdir()
    write(tmp_path / "file.txt", "x")
    assert outputs.check_folder(tmp_path, "") == (None, None)
    assert outputs.check_folder(tmp_path, " build ") == ((tmp_path / "build").resolve(), None)
    assert outputs.check_folder(tmp_path, "not/yet") == ((tmp_path / "not/yet").resolve(), None)  # a first run makes it
    for text, why in (("..", "inside the project"), (".", "whole project"), (".div/runner", ".div"),
                      ("file.txt", "not a folder"), (str(tmp_path.parent), "inside the project")):
        folder, problem = outputs.check_folder(tmp_path, text)
        assert folder is None and why in problem, (text, problem)


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links need privileges on Windows")
def test_a_link_out_of_the_project_is_not_an_output_folder(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    project = tmp_path / "project"
    project.mkdir()
    os.symlink(outside, project / "build")
    folder, problem = outputs.check_folder(project, "build")
    assert folder is None and "inside the project" in problem


def test_the_projects_default_comes_from_div_outputs_json(tmp_path):
    assert outputs.project_default(tmp_path) == ""
    write(tmp_path / ".div/outputs.json", '{"folder": "build/out"}')
    assert outputs.project_default(tmp_path) == "build/out"
    write(tmp_path / ".div/outputs.json", "not json")
    assert outputs.project_default(tmp_path) == ""
    write(tmp_path / ".div/outputs.json", '{"folder": 3}')
    assert outputs.project_default(tmp_path) == ""


def test_added_changed_deleted_and_unchanged(tmp_path):
    out = tmp_path / "build"
    write(out / "same.txt", "same\n")
    write(out / "edited.php", "<?php\n\necho 1;\necho 2;\n")
    write(out / "gone/old.txt", "old\n")
    before = outputs.snapshot(out)
    write(out / "edited.php", "<?php\n\necho 1;\necho 3;\n")
    (out / "gone/old.txt").unlink()
    write(out / "new/dto.php", "<?php\nclass Dto {}\n")
    changes = outputs.compare(before, outputs.snapshot(out), "build")
    assert (changes.added, changes.changed, changes.deleted, changes.unchanged) == (
        ["new/dto.php"], ["edited.php"], ["gone/old.txt"], 1)
    assert changes.paths() == [("M", "edited.php"), ("-", "gone/old.txt"), ("+", "new/dto.php")]
    assert outputs.summary(changes) == "1 new, 1 changed, 1 deleted, 1 unchanged"

    diff = parse_diff(outputs.diff_text(changes, "build"))  # what the Git viewer's diff window reads
    files = {f.new_path: f for f in diff.files}
    assert set(files) == {"build/edited.php", "build/gone/old.txt", "build/new/dto.php"}
    assert files["build/new/dto.php"].status == "added" and files["build/gone/old.txt"].status == "deleted"
    edited = files["build/edited.php"]
    assert edited.status == "modified"
    lines = [(line.kind, line.text) for line in edited.hunks[0].lines]
    assert ("-", "echo 2;") in lines and ("+", "echo 3;") in lines and (" ", "echo 1;") in lines
    added = [(line.kind, line.text, line.new) for line in files["build/new/dto.php"].hunks[0].lines]
    assert added == [("+", "<?php", 1), ("+", "class Dto {}", 2)]


def test_nothing_changed_and_an_absent_folder(tmp_path):
    out = tmp_path / "build"
    first = outputs.snapshot(out)  # not there yet: an empty look
    assert first.entries == {} and first.complete
    write(out / "a.txt", "a\n")
    changes = outputs.compare(first, outputs.snapshot(out), "build")
    assert changes.added == ["a.txt"] and changes.any
    again = outputs.compare(outputs.snapshot(out), outputs.snapshot(out), "build")
    assert not again.any and again.unchanged == 1 and outputs.diff_text(again) == ""


def test_binary_and_large_files_are_compared_without_lines(tmp_path, monkeypatch):
    monkeypatch.setattr(outputs, "KEEP_FILE", 10)
    out = tmp_path / "build"
    write(out / "image.png", b"\x89PNG\0\1")
    write(out / "large.txt", "0123456789abc\n")
    before = outputs.snapshot(out)
    assert before.entries["large.txt"].data is None and before.entries["large.txt"].digest  # compared by its hash
    write(out / "image.png", b"\x89PNG\0\2")
    write(out / "large.txt", "0123456789abd\n")
    changes = outputs.compare(before, outputs.snapshot(out), "build")
    assert changes.changed == ["image.png", "large.txt"]
    assert {f.status for f in parse_diff(outputs.diff_text(changes, "build")).files} == {"binary"}


def test_a_folder_too_large_is_looked_at_only_in_part(tmp_path, monkeypatch):
    monkeypatch.setattr(outputs, "MAX_FILES", 3)
    out = tmp_path / "build"
    for n in range(5):
        write(out / f"{n}.txt", str(n))
    look = outputs.snapshot(out)
    assert len(look.entries) == 3 and not look.complete
    assert not outputs.compare(look, look, "build").complete


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links need privileges on Windows")
def test_links_are_not_followed(tmp_path):
    secret = write(tmp_path / "outside/secret.txt", "secret\n")
    out = tmp_path / "build"
    out.mkdir()
    os.symlink(secret, out / "link.txt")
    os.symlink(secret.parent, out / "dir")
    os.mkfifo(out / "fifo")  # never opened: it would block
    look = outputs.snapshot(out)
    assert set(look.entries) == {"link.txt", "dir"}
    assert look.entries["link.txt"] == outputs.Entry("link", digest=str(secret))
    assert all(entry.data is None for entry in look.entries.values())


# ---------------------------------------------------------------- approved output (H3)
def approval(root: Path, approved: str = "approved", output: str = "build") -> outputs.Approval:
    folder = (root / approved).resolve()
    look = outputs.compare(outputs.snapshot(folder), outputs.snapshot((root / output).resolve()), output)
    return outputs.Approval(folder, approved, look)


def test_the_approved_folder_is_the_projects_and_apart_from_the_output(tmp_path):
    build = (tmp_path / "build").resolve()
    write(tmp_path / "file.txt", "x")
    write(tmp_path / ".div/outputs.json", '{"folder": "build", "approved": "tests/approved"}')
    assert outputs.project_default(tmp_path, "approved") == "tests/approved"
    assert outputs.check_approved(tmp_path, "", build) == (None, None)
    assert outputs.check_approved(tmp_path, "tests/approved", build) == ((tmp_path / "tests/approved").resolve(), None)
    for text, output, why in (("..", build, "inside the project"), (".", build, "whole project"),
                              (".div/ok", build, ".div"), ("file.txt", build, "not a folder"),
                              ("approved", None, "needs an output folder"),
                              ("build/approved", build, "hold one another"), ("build", build, "hold one another"),
                              ("out", (tmp_path / "out/build").resolve(), "hold one another")):
        folder, problem = outputs.check_approved(tmp_path, text, output)
        assert folder is None and why in problem, (text, problem)


def test_the_output_against_the_approved_one_and_accepting_it(tmp_path):
    write(tmp_path / "approved/page.txt", "title\nfirst\n")
    write(tmp_path / "approved/same.txt", "same\n")
    write(tmp_path / "approved/gone/old.txt", "old\n")
    write(tmp_path / "build/page.txt", "title\nsecond\n")
    write(tmp_path / "build/same.txt", "same\n")
    write(tmp_path / "build/sub/new.txt", "new\n")
    found = approval(tmp_path)
    assert outputs.approval_summary(found) == "1 not approved yet, 1 differ, 1 missing, 1 as approved"
    assert found.changes.paths() == [("-", "gone/old.txt"), ("M", "page.txt"), ("+", "sub/new.txt")]
    diff = outputs.diff_text(found.changes, "build")
    assert "-first" in diff and "+second" in diff

    assert outputs.accept(found) == (2, 1)
    files = sorted(p.relative_to(tmp_path / "approved").as_posix() for p in (tmp_path / "approved").rglob("*"))
    assert files == ["page.txt", "same.txt", "sub", "sub/new.txt"]  # the emptied folder is gone too
    assert (tmp_path / "approved/page.txt").read_text() == "title\nsecond\n"
    assert not approval(tmp_path).changes.any
    assert (tmp_path / "build/page.txt").read_text() == "title\nsecond\n"  # the output is left as it was


def test_a_first_approval_makes_the_folder(tmp_path):
    write(tmp_path / "build/a.txt", "a\n")
    found = approval(tmp_path)
    assert outputs.approval_summary(found) == "1 not approved yet, 0 differ, 0 missing, 0 as approved"
    assert outputs.accept(found) == (1, 0) and (tmp_path / "approved/a.txt").read_text() == "a\n"


def test_a_path_that_is_a_folder_on_one_side_and_a_file_on_the_other(tmp_path):
    write(tmp_path / "approved/x/inner.txt", "inner\n")
    write(tmp_path / "approved/y", "file\n")
    write(tmp_path / "build/x", "now a file\n")
    write(tmp_path / "build/y/inner.txt", "now a folder\n")
    assert outputs.accept(approval(tmp_path)) == (2, 2)
    assert (tmp_path / "approved/x").read_text() == "now a file\n"
    assert (tmp_path / "approved/y/inner.txt").read_text() == "now a folder\n"


def test_nothing_is_accepted_when_a_folder_changed_since(tmp_path):
    write(tmp_path / "approved/a.txt", "old\n")
    write(tmp_path / "build/a.txt", "new\n")
    found = approval(tmp_path)
    write(tmp_path / "build/a.txt", "newer\n")
    with pytest.raises(outputs.AcceptError, match="changed since"):
        outputs.accept(found)
    found = approval(tmp_path)
    write(tmp_path / "approved/b.txt", "added by hand\n")
    with pytest.raises(outputs.AcceptError, match="changed since"):
        outputs.accept(found)
    assert (tmp_path / "approved/a.txt").read_text() == "old\n"


def test_nothing_is_accepted_past_the_file_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(outputs, "MAX_FILES", 2)
    for name in "abc":
        write(tmp_path / f"build/{name}.txt", name)
    with pytest.raises(outputs.AcceptError, match="first 2 files"):
        outputs.accept(approval(tmp_path))
    assert not (tmp_path / "approved").exists()


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links need privileges on Windows")
def test_links_are_not_accepted_nor_written_through(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    write(tmp_path / "build/a.txt", "a\n")
    os.symlink(outside / "x", tmp_path / "build/link")
    with pytest.raises(outputs.AcceptError, match="symbolic link"):
        outputs.accept(approval(tmp_path))
    (tmp_path / "build/link").unlink()
    write(tmp_path / "build/sub/b.txt", "b\n")
    (tmp_path / "approved").mkdir()
    os.symlink(outside, tmp_path / "approved/sub")  # a link in the approved folder leading out of it
    with pytest.raises(outputs.AcceptError, match="under a symbolic link"):
        outputs.accept(approval(tmp_path))
    assert list(outside.iterdir()) == [] and not (tmp_path / "approved/a.txt").exists()

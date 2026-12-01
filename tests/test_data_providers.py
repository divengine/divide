"""Template data providers (H1b, divide.run.dataprovider): a PHP script of the project prints a
template's data as JSON, only when the user asks and trusts it; what it printed is the snapshot.

The provider tests run real PHP (skipped without php in PATH). A provider here leaves a witness
file when it runs, so a test can tell that nothing ran."""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import stat
import time
from pathlib import Path

import pytest

from turboframe import process as children
from divide.run import datafiles
from divide.run import dataprovider as dp
from divide.run.datafiles import Provider

needs_php = pytest.mark.skipif(shutil.which("php") is None, reason="php not in PATH")

WITNESS = "ran.txt"
GOOD = """<?php
file_put_contents('ran.txt', getenv('DIVIDE_TEMPLATE') . ' ' . getenv('DIVIDE_DATA_PROVIDER') . ' ' . getcwd());
$model = json_decode(file_get_contents($argv[1]), true);
$model['stdin'] = stream_get_contents(STDIN);
echo json_encode($model);
"""


def project(tmp_path: Path, script: str = GOOD) -> Path:
    root = (tmp_path / "gen").resolve()
    for folder in ("templates", "tools", "model"):
        (root / folder).mkdir(parents=True)
    (root / "templates" / "dto.tpl").write_text("{$class}", encoding="utf-8")
    (root / "model" / "info.json").write_text('{"class": "PackageInfo"}', encoding="utf-8")
    (root / "tools" / "data.php").write_text(script, encoding="utf-8")
    return root


def provider(**over) -> Provider:
    return Provider(**({"template": "templates/dto.tpl", "php": "tools/data.php", "args": ("model/info.json",)} | over))


def refresh(root: Path, found: Provider) -> dp.Refresh:
    return asyncio.run(dp.refresh(root, found, reviewed=dp.review(root, found).sha256))


def trusted(root: Path, found: Provider | None = None) -> Provider:
    found = found or provider()
    dp.trust(root, found)
    return found


def snapshot_file(root: Path, template: str = "templates/dto.tpl") -> Path:
    return root / ".div" / dp.FOLDER / dp.snapshot_name(template)


# ---------------------------------------------------------------- the definition in .div/data-files.json
def test_a_provider_is_kept_in_data_files_and_read_back(tmp_path):
    root = project(tmp_path)
    tpl = root / "templates" / "dto.tpl"
    assert datafiles.choose_provider(root, tpl, provider(timeout=20)) is None
    stored = json.loads((root / datafiles.FILE).read_text(encoding="utf-8"))
    assert stored == {"templates": {"templates/dto.tpl": {"provider": {
        "php": "tools/data.php", "args": ["model/info.json"], "timeout_seconds": 20}}}}
    choices = datafiles.load(root)
    assert choices.providers == {tpl: provider(timeout=20.0)} and choices.chosen == {} and choices.problems == []
    assert datafiles.choose(root, tpl, root / "model" / "info.json") is None  # a data file replaces it
    assert datafiles.load(root).providers == {}
    assert datafiles.choose_provider(root, tpl, provider()) is None and datafiles.choose_provider(root, tpl, None) is None
    assert json.loads((root / datafiles.FILE).read_text(encoding="utf-8")) == {"templates": {}}


@pytest.mark.parametrize("spec, why", [
    ({"php": "../outside.php"}, '"php" must be a path inside the project'),
    ({"php": "/etc/passwd"}, '"php" must be a path inside the project'),
    ({"php": "tools/data.php", "args": "model/info.json"}, '"args" must be a list of texts'),
    ({"php": "tools/data.php", "timeout_seconds": 61}, '"timeout_seconds" must be a number from 1 to 60'),
    ({"php": "tools/data.php", "timeout_seconds": True}, '"timeout_seconds" must be a number from 1 to 60'),
    ({"php": "tools/data.php", "command": "rm"}, "unknown key 'command'"),
])
def test_an_invalid_provider_is_skipped_and_said(tmp_path, spec, why):
    root = project(tmp_path)
    (root / ".div").mkdir()
    (root / datafiles.FILE).write_text(json.dumps({"templates": {"templates/dto.tpl": {"provider": spec}}}), encoding="utf-8")
    choices = datafiles.load(root)
    assert choices.providers == {} and len(choices.problems) == 1 and why in choices.problems[0]


def test_a_moved_script_is_followed(tmp_path):
    root = project(tmp_path)
    datafiles.choose_provider(root, root / "templates" / "dto.tpl", provider())
    assert datafiles.moved(root, root / "tools", root / "providers") is None
    assert datafiles.load(root).providers[root / "templates" / "dto.tpl"].php == "providers/data.php"


# ---------------------------------------------------------------- trust
@needs_php
def test_nothing_runs_without_trust(tmp_path):
    root = project(tmp_path)
    with pytest.raises(dp.ProviderError, match="not trusted"):
        refresh(root, provider())
    assert not (root / WITNESS).exists() and not (root / ".div").exists()


def test_trust_is_bound_to_the_project_and_the_definition(tmp_path):
    root, other = project(tmp_path), project(tmp_path / "other")
    found = trusted(root)
    assert dp.trusted(root, found)
    assert not dp.trusted(other, found)
    assert not dp.trusted(root, provider(args=("model/other.json",)))
    assert not dp.trusted(root, provider(php="tools/other.php"))
    assert dp.trusted(root, provider(timeout=30))  # a limit is not what runs
    assert dp.revoke(root, found) == 1 and not dp.trusted(root, found)
    trusted(root, found), trusted(root, provider(args=()))
    assert dp.revoke(root) == 2 and not dp.trusted(root, provider(args=()))


# ---------------------------------------------------------------- a refresh
@needs_php
def test_a_refresh_keeps_the_data_as_the_snapshot(tmp_path):
    root = project(tmp_path)
    found = trusted(root)
    done = refresh(root, found)
    assert done.ok, done
    assert (root / WITNESS).read_text(encoding="utf-8") == f"templates/dto.tpl 1 {root}"  # its folder and environment
    snap = dp.read(root, found)
    assert snap.state == "valid" and snap.data == {"class": "PackageInfo", "stdin": ""}  # stdin closed
    folder = root / ".div" / dp.FOLDER
    assert (folder / ".gitignore").read_text(encoding="utf-8").splitlines()[-1] == "*"
    if os.name == "posix":
        assert stat.S_IMODE(snapshot_file(root).stat().st_mode) == 0o600
        assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    assert dp.remove(root, "templates/dto.tpl") and dp.read(root, found).state == "none"


@needs_php
@pytest.mark.parametrize("script, status, message", [
    ("<?php echo '{\"a\": NaN}';", "json", "NaN is not JSON"),
    ("<?php echo '{\"a\": [Infinity]}';", "json", "Infinity is not JSON"),
    ("<?php echo '{\"a\": -Infinity}';", "json", "-Infinity is not JSON"),
    ("<?php fwrite(STDERR, 'broken'); exit(1);", "exit", "exit code 1"),
    ("<?php echo '{\"a\": 1,\n \"b\": }';", "json", "line 2, column"),
    ("<?php echo '[1, 2]';", "json", "not an object"),
    ("<?php echo \"\\xff\";", "json", "not UTF-8"),
    ("<?php echo '{}'; undefined_function();", "exit", "exit code 255"),
])
def test_a_failed_refresh_keeps_the_last_valid_data_and_says_why(tmp_path, script, status, message):
    root = project(tmp_path)
    found = trusted(root)
    assert refresh(root, found).ok
    (root / "tools" / "data.php").write_text(script, encoding="utf-8")
    done = refresh(root, found)
    assert done.status == status and message in done.message, done
    snap = dp.read(root, found)
    assert snap.data == {"class": "PackageInfo", "stdin": ""} and snap.failure["status"] == status
    assert snap.state == "stale"  # the script changed since that data


@needs_php
def test_a_php_error_goes_to_standard_error_not_into_the_data(tmp_path):
    root = project(tmp_path, "<?php echo $undefined; echo '{\"ok\": true}';")
    found = trusted(root)
    done = refresh(root, found)
    assert done.ok and dp.read(root, found).data == {"ok": True}
    assert "undefined" in done.stderr.lower()


@needs_php
def test_a_failure_without_earlier_data_leaves_no_data(tmp_path):
    root = project(tmp_path, "<?php exit(3);")
    found = trusted(root)
    assert refresh(root, found).status == "exit"
    snap = dp.read(root, found)
    assert snap.state == "none" and not snap.usable and snap.failure["exit_code"] == 3


@needs_php
def test_the_time_limit_stops_the_provider(tmp_path):
    root = project(tmp_path, "<?php file_put_contents('ran.txt', 'x'); sleep(30); echo '{}';")
    found = trusted(root, provider(timeout=1))
    started = time.monotonic()
    done = refresh(root, found)
    assert done.status == "timeout" and time.monotonic() - started < 10
    assert children.running() == []


@needs_php
def test_output_past_the_limit_stops_the_provider_while_it_runs(tmp_path):
    # 1 MB at a time, then it would sleep: only reading while it runs can stop it before its time limit
    root = project(tmp_path, "<?php for ($i = 0; $i < 8; $i++) { echo str_repeat('x', 1000000); } sleep(30);")
    found = trusted(root, provider(timeout=20))
    started = time.monotonic()
    done = refresh(root, found)
    assert done.status == "too_large" and done.stdout_bytes <= dp.STDOUT_MAX
    assert time.monotonic() - started < 15 and children.running() == []


@needs_php
def test_standard_error_is_kept_within_its_limit(tmp_path):
    root = project(tmp_path, "<?php fwrite(STDERR, str_repeat('e', 200000)); echo '{}';")
    found = trusted(root)
    done = refresh(root, found)
    assert done.ok and len(done.stderr) == dp.STDERR_KEPT and done.stderr_bytes == 200000


@needs_php
def test_cancelling_a_refresh_kills_php(tmp_path):
    root = project(tmp_path, "<?php file_put_contents('ran.txt', 'x'); sleep(30); echo '{}';")
    found = trusted(root, provider(timeout=60))

    async def go() -> None:
        task = asyncio.ensure_future(dp.refresh(root, found, reviewed=dp.review(root, found).sha256))
        for _ in range(200):
            await asyncio.sleep(0.05)
            if (root / WITNESS).exists():
                break
        assert children.running(), "PHP never started"
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(go())
    assert children.running() == []
    assert dp.read(root, found).failure["status"] == "cancelled"


# ---------------------------------------------------------------- the snapshot's validity
@needs_php
def test_a_snapshot_of_another_definition_is_never_used(tmp_path):
    root = project(tmp_path)
    assert refresh(root, trusted(root)).ok
    other = provider(args=("model/other.json",))
    snap = dp.read(root, other)
    assert snap.state == "none" and snap.data is None and "another provider definition" in snap.problem


@needs_php
def test_a_changed_script_is_shown_before_the_next_refresh(tmp_path):
    root = project(tmp_path)
    found = trusted(root)
    assert dp.review(root, found).changed is False  # no snapshot yet: nothing to compare
    assert refresh(root, found).ok
    (root / WITNESS).unlink()
    script = root / "tools" / "data.php"
    script.write_text(GOOD.replace("echo json_encode($model);", "$model['extra'] = 1;\necho json_encode($model);"), encoding="utf-8")
    assert dp.read(root, found).state == "stale"
    shown = dp.review(root, found)
    assert shown.changed and "+$model['extra'] = 1;" in shown.diff
    assert not (root / WITNESS).exists()  # reviewing and reading ran nothing


# ---------------------------------------------------------------- never through a link, never outside the project
@pytest.mark.skipif(os.name != "posix", reason="symbolic links")
def test_snapshots_are_never_read_or_written_through_a_link(tmp_path):
    root = project(tmp_path)
    found = trusted(root)
    outside = tmp_path / "outside"
    outside.mkdir()
    (root / ".div").mkdir()
    (root / ".div" / dp.FOLDER).symlink_to(outside, target_is_directory=True)
    assert dp.read(root, found).state == "none"
    assert "symbolic link" in (dp._record(root, found, b"<?php", dp.Refresh("ok"), {"a": 1}) or "")
    assert list(outside.iterdir()) == []
    (root / ".div" / dp.FOLDER).unlink()
    (root / ".div" / dp.FOLDER).mkdir()
    target = outside / "planted.json"
    target.write_text("{}", encoding="utf-8")
    snapshot_file(root).symlink_to(target)
    assert "symbolic link" in (dp._record(root, found, b"<?php", dp.Refresh("ok"), {"a": 1}) or "")
    assert target.read_text(encoding="utf-8") == "{}"


@needs_php
@pytest.mark.skipif(os.name != "posix", reason="symbolic links")
def test_a_script_that_leads_outside_the_project_is_not_run(tmp_path):
    root = project(tmp_path)
    outside = tmp_path / "evil.php"
    outside.write_text("<?php file_put_contents('ran.txt', 'x'); echo '{}';", encoding="utf-8")
    (root / "tools" / "data.php").unlink()
    (root / "tools" / "data.php").symlink_to(outside)
    found = trusted(root)
    with pytest.raises(dp.ProviderError, match="outside the project"):
        refresh(root, found)
    assert not (root / WITNESS).exists()


# ---------------------------------------------------------------- the technical review's corrections
@needs_php
def test_standard_error_is_shown_but_never_kept_on_disk(tmp_path):
    root = project(tmp_path, "<?php fwrite(STDERR, 'secret-' . 'token-in-a-log'); echo '{}';")  # not in the script's text
    found = trusted(root)
    done = refresh(root, found)
    assert done.ok and "secret-token-in-a-log" in done.stderr       # for the diagnostics, in divide
    on_disk = snapshot_file(root).read_text(encoding="utf-8")
    assert "secret-token-in-a-log" not in on_disk and '"stderr_bytes": 21' in on_disk
    (root / "tools" / "data.php").write_text("<?php fwrite(STDERR, 'secret-' . 'token-in-a-log'); exit(2);", encoding="utf-8")
    assert refresh(root, found).status == "exit"                      # a failure: still only its size
    assert "secret-token-in-a-log" not in snapshot_file(root).read_text(encoding="utf-8")


@needs_php
def test_a_refresh_whose_snapshot_cannot_be_written_is_not_a_success(tmp_path):
    root = project(tmp_path)
    found = trusted(root)
    (root / ".div").mkdir()
    (root / ".div" / dp.FOLDER).write_text("a file where the folder goes", encoding="utf-8")
    done = refresh(root, found)
    assert not done.ok and done.status == "not_kept" and dp.FOLDER in done.message
    assert dp.read(root, found).usable is False


@needs_php
def test_a_script_changed_after_its_review_is_not_run(tmp_path):
    root = project(tmp_path)
    found = trusted(root)
    reviewed = dp.review(root, found).sha256
    (root / "tools" / "data.php").write_text(GOOD + "// changed after the review\n", encoding="utf-8")
    with pytest.raises(dp.ProviderError, match="changed after it was reviewed"):
        asyncio.run(dp.refresh(root, found, reviewed=reviewed))
    assert not (root / WITNESS).exists() and dp.read(root, found).state == "none"


@needs_php
def test_a_script_changed_while_it_runs_has_its_output_refused(tmp_path):
    slow = "<?php file_put_contents('ran.txt', 'x'); usleep(600000); echo '{\"late\": true}';"
    root = project(tmp_path, slow)
    found = trusted(root, provider(timeout=20))

    async def go() -> dp.Refresh:
        task = asyncio.ensure_future(dp.refresh(root, found, reviewed=dp.review(root, found).sha256))
        for _ in range(200):
            if (root / WITNESS).exists():
                break
            await asyncio.sleep(0.02)
        (root / "tools" / "data.php").write_text(slow + "\n// edited while it ran", encoding="utf-8")
        return await task

    done = asyncio.run(go())
    assert done.status == "changed" and not done.ok and "changed while it ran" in done.message
    assert dp.read(root, found).usable is False


@needs_php
def test_php_that_cannot_be_started_is_a_diagnosed_failure(tmp_path):
    root = project(tmp_path)
    found = trusted(root)
    broken = tmp_path / "not-php"
    broken.write_text("not a program", encoding="utf-8")  # not executable
    done = asyncio.run(dp.refresh(root, found, reviewed=dp.review(root, found).sha256, php=str(broken)))
    assert done.status == "start" and not done.ok and "php could not be started" in done.message
    assert dp.read(root, found).failure["status"] == "start"
    assert not (root / WITNESS).exists() and children.running() == []


def test_an_invalid_provider_entry_leaves_its_template_without_data(tmp_path):
    root = project(tmp_path)
    (root / ".div").mkdir()
    (root / datafiles.FILE).write_text(json.dumps({"templates": {"templates/dto.tpl": {"provider": {"php": "../x.php"}}}}),
                                       encoding="utf-8")
    choices = datafiles.load(root)
    tpl = root / "templates" / "dto.tpl"
    assert choices.providers == {} and tpl not in choices.chosen
    assert '"php" must be a path inside the project' in choices.invalid[tpl]


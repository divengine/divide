"""divide.run.sandbox: bubblewrap detected, never assumed, and what a run in it can and cannot do (F3b, #24).

The tests that run PHP in bubblewrap skip where bubblewrap cannot run (not Linux, no bwrap, user namespaces
off), unless DIVIDE_REQUIRE_SANDBOX is set (the Linux CI jobs): there a missing sandbox fails.
"""

import asyncio
import os
import shutil
import sys
from pathlib import Path

import pytest

from divide.run import sandbox
from divide.run.script import run_script

REQUIRED = bool(os.environ.get("DIVIDE_REQUIRE_SANDBOX"))


def usable() -> bool:
    problem = sandbox.problem()
    if problem is not None and REQUIRED:
        pytest.fail(f"DIVIDE_REQUIRE_SANDBOX is set and bubblewrap cannot run: {problem}")
    return problem is None and shutil.which("php") is not None


@pytest.fixture
def sandboxed():
    if not usable():
        pytest.skip("needs bubblewrap (Linux, user namespaces) and php")


@pytest.mark.skipif(sys.platform == "win32", reason="bubblewrap's paths are POSIX")
def test_the_arguments_bind_the_output_folder_and_see_paths_under_tmp_again():
    project, target = Path("/tmp/divide-p"), Path("/tmp/divide-t")
    context, home_file = Path("/tmp/divide-c/context.json"), Path("/home/someone/run.php")
    args = sandbox.arguments(project, project / "build", target, [project / "vendor" / "run.php", context, home_file],
                             bwrap="bwrap")
    tmp = str(Path("/tmp").resolve())
    p, t, c = (str(x.resolve()) for x in (project, target, context))
    assert args == ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", tmp,
                    # what the private /tmp would hide, read-only again: the project, the context (not the
                    # bootstrap inside the project, nor a file outside /tmp)
                    "--ro-bind", p, p, "--ro-bind", c, c,
                    # the output folder over the read-only project, then no network and a session of its own
                    "--bind", t, str(Path(p) / "build"),
                    "--unshare-all", "--die-with-parent", "--new-session", "--chdir", p]


def test_without_linux_or_bwrap_nothing_is_sandboxed(monkeypatch, tmp_path):
    monkeypatch.setattr(sandbox, "_checked", {})
    monkeypatch.setattr(sys, "platform", "win32")
    assert "Linux only" in sandbox.problem()
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(shutil, "which", lambda name: None)
    assert "bwrap was not found" in sandbox.problem()


@pytest.mark.skipif(sys.platform == "win32", reason="a shell script stands for bwrap")
def test_a_bwrap_that_cannot_run_is_said(monkeypatch, tmp_path):
    monkeypatch.setattr(sandbox, "_checked", {})
    monkeypatch.setattr(sys, "platform", "linux")
    fake = tmp_path / "bwrap"
    fake.write_text("#!/bin/sh\necho 'bwrap: setting up uid map: Permission denied' >&2\nexit 1\n")
    fake.chmod(0o755)
    assert sandbox.problem(str(fake)) == "bubblewrap cannot run here: bwrap: setting up uid map: Permission denied"


PROBE = """<?php
$r = [];
$r['output'] = @file_put_contents(__DIR__ . '/build/page.txt', "page\\n") !== false;
$r['project'] = @file_put_contents(__DIR__ . '/mine.txt', 'x') !== false;
$r['home'] = @file_put_contents(getenv('HOME') . '/.divide-sandbox-probe', 'x') !== false;
$r['tmp'] = @file_put_contents('/tmp/divide-sandbox-probe', 'x') !== false;
$r['network'] = @fsockopen('1.1.1.1', 80, $errno, $errstr, 2) !== false;
echo json_encode($r);
"""


async def test_a_run_in_bubblewrap_writes_only_its_output_and_has_no_network(sandboxed, tmp_path):
    import json
    project, target = tmp_path / "p", tmp_path / "out"
    (project / "build").mkdir(parents=True)
    target.mkdir()
    (project / "probe.php").write_text(PROBE, encoding="utf-8")
    result = await run_script(project / "probe.php", cwd=project,
                              wrapper=sandbox.arguments(project, project / "build", target))
    assert result.exit_code == 0, result.errors
    assert json.loads(result.output) == {"output": True, "project": False, "home": False, "tmp": True, "network": False}
    assert (target / "page.txt").read_text() == "page\n"  # the output landed in the temporary folder
    assert not any((project / "build").iterdir()) and not (project / "mine.txt").exists()
    assert not (Path.home() / ".divide-sandbox-probe").exists() and not Path("/tmp/divide-sandbox-probe").exists()


def _running(marker: str) -> list[str]:
    found = []
    for entry in Path("/proc").iterdir():
        try:
            if entry.name.isdigit() and marker.encode() in (entry / "cmdline").read_bytes():
                found.append(entry.name)
        except OSError:
            continue
    return found


async def test_stopping_a_sandboxed_run_leaves_no_php(sandboxed, tmp_path):
    project, target = tmp_path / "p", tmp_path / "out"
    (project / "build").mkdir(parents=True)
    target.mkdir()
    script = project / "sleeps-in-the-sandbox.php"
    script.write_text("<?php sleep(60);\n", encoding="utf-8")
    task = asyncio.ensure_future(run_script(script, cwd=project, wrapper=sandbox.arguments(project, project / "build", target)))
    for _ in range(100):
        await asyncio.sleep(0.05)
        if len(_running(script.name)) >= 2:  # bwrap and php inside it
            break
    assert _running(script.name), "the sandboxed php did not start"
    task.cancel()
    result = await task
    assert result.stopped
    for _ in range(40):
        if not _running(script.name):
            break
        await asyncio.sleep(0.05)
    assert _running(script.name) == []

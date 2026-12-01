"""divide.run.git is TurboFrame's git service (its own tests are TurboFrame's): how divide's git ends when it
is cancelled or timed out, with its whole process group."""

import subprocess
import sys
from pathlib import Path

import pytest

from divide.run import git

pytestmark = pytest.mark.skipif(git.program() is None, reason="git is not installed")


def sh(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout


def repo(root: Path) -> Path:
    sh(root, "init", "-q", "-b", "main")
    sh(root, "config", "user.name", "Test")
    sh(root, "config", "user.email", "test@example.com")
    sh(root, "config", "commit.gpgsign", "false")
    return root


# ------------------------------------------- git's whole process group ends with it (turboframe.process)
def _alive(pid: int) -> bool:
    import os
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    if not os.path.isdir("/proc/self"):  # no /proc (macOS): ps says whether it is a zombie
        state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
        return bool(state) and not state.startswith("Z")
    try:  # a zombie is dead too: it only waits for its parent to read it
        with open(f"/proc/{pid}/stat", encoding="utf-8") as stat:
            return stat.read().split(")")[-1].split()[0] != "Z"
    except FileNotFoundError:  # it ended between the two looks
        return False


def _slow_alias(root: Path) -> Path:
    """`git slow`: a shell alias that starts a sleep of its own (a grandchild of divide, as ssh is for a
    push), writes its pid and waits for it."""
    repo(root)
    pidfile = root / "child.pid"
    sh(root, "config", "alias.slow", f"!sleep 30 & echo $! > '{pidfile}.part' && mv '{pidfile}.part' '{pidfile}'; wait")
    return pidfile


async def _child_pid(pidfile: Path) -> int:
    import asyncio
    for _ in range(500):
        if pidfile.exists() and pidfile.read_text(encoding="utf-8").strip():
            return int(pidfile.read_text(encoding="utf-8"))
        await asyncio.sleep(0.01)
    raise AssertionError("the alias wrote no pid")


async def _gone(pid: int) -> bool:
    import asyncio
    for _ in range(500):
        if not _alive(pid):
            return True
        await asyncio.sleep(0.01)
    return False


@pytest.mark.skipif(sys.platform == "win32", reason="process groups are POSIX's")
async def test_a_timed_out_git_ends_its_whole_group_and_stays_a_timeout(tmp_path):
    import time
    pidfile = _slow_alias(tmp_path)
    began = time.monotonic()
    with pytest.raises(TimeoutError):  # not GitError ("git could not start"): TimeoutError is an OSError
        await git.run(["slow"], tmp_path, timeout=2)
    # killing git alone would leave the sleep holding git's output open until its own 30 s end
    assert time.monotonic() - began < 15, "the run waited for the alias's sleep: its group was not ended"
    pid = await _child_pid(pidfile)
    assert await _gone(pid), "the alias's sleep outlived the timed-out git"


@pytest.mark.skipif(sys.platform == "win32", reason="process groups are POSIX's")
async def test_a_cancelled_git_ends_its_whole_group(tmp_path):
    import asyncio
    pidfile = _slow_alias(tmp_path)
    task = asyncio.ensure_future(git.run(["slow"], tmp_path, timeout=60))
    pid = await _child_pid(pidfile)
    assert _alive(pid)
    import time
    began = time.monotonic()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    # killing git alone would leave the sleep holding git's output open until its own 30 s end
    assert time.monotonic() - began < 15, "the cancel waited for the alias's sleep: its group was not ended"
    assert await _gone(pid), "the alias's sleep outlived the cancelled git"

"""#30: divide's loop closes even when a process was being started as the app closed.

On Python 3.11 and 3.12 (CPython gh-103847), a task cancelled while asyncio is still starting its
process never ends if closing the loop also cancels asyncio's own pipe connection: the loop's close
then waits for it forever. In the suite, a lint timer that fired as the app closed started ``php -l``
after Textual had cancelled the app's workers, and the run stalled until CI's timeout.

The app's cases run in a Python of their own, so a hang is a failed test, not a stalled run.
"""
import asyncio
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

import divide
from divide.run import children

SLEEPER = [sys.executable, "-c", "import time; time.sleep(30)"]
PIPES = dict(stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)


def run_python(tmp_path, script: str):
    src = str(Path(divide.__file__).resolve().parents[1])  # this checkout's divide, not an installed one
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([src, os.environ.get("PYTHONPATH", "")]))
    return subprocess.run([sys.executable, "-c", textwrap.dedent(script)], capture_output=True, text=True,
                          timeout=90, cwd=tmp_path, env=env)


async def test_nothing_starts_once_the_app_is_closing():
    children.closing()
    try:
        with pytest.raises(asyncio.CancelledError):
            await children.start(*SLEEPER)
        assert children.running() == []
    finally:
        children.opening()
    proc = await children.start(sys.executable, "-c", "pass")
    assert await asyncio.wait_for(proc.wait(), 10) == 0


async def test_settle_waits_for_a_process_being_started():
    task = asyncio.ensure_future(children.start(*SLEEPER, **PIPES))
    await asyncio.sleep(0)  # inside create_subprocess_exec
    assert await children.settle(10)
    proc = task.result()
    assert proc in children.running()
    children.kill_all()
    await asyncio.wait_for(proc.wait(), 10)


SCRIPT = """
    import asyncio, sys, tempfile
    from pathlib import Path
    from textual.worker_manager import WorkerManager
    from divide.app import Divide
    from divide.run import children

    SLEEPER = [sys.executable, "-c", "import time; time.sleep(30)"]
    PIPES = dict(stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)

    async def spawn():
        proc = await children.start(*SLEEPER, **PIPES)
        await proc.wait()

    cancel_all = WorkerManager.cancel_all

    def cancel_all_then_start(self):
        # as the lint timer did: a worker starts a process after Textual cancelled the workers
        cancel_all(self)
        self._app.run_worker(spawn(), group="late")

    WorkerManager.cancel_all = cancel_all_then_start

    async def main():
        app = Divide(Path(tempfile.mkdtemp()), [])
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()

    for _ in range(5):
        with asyncio.Runner() as runner:
            runner.run(main())
    print("closed")
"""


def test_the_loop_closes_when_a_process_starts_as_the_app_closes(tmp_path):
    """Without the closing gate this hangs on Python 3.11; on 3.14 it closes either way."""
    r = run_python(tmp_path, SCRIPT)
    assert r.returncode == 0, r.stderr[-3000:]
    assert r.stdout.strip().endswith("closed")

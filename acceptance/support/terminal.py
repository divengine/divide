"""divide in a real terminal: what divide's terminal tests start.

The terminal itself (tui-test), its fixture and the helpers (``start``, ``alt``, ``exit_code``) are
TurboFrame's (``turboframe.testing.terminal``). What tui-test 0.1.1 taught (Alt+key as one write, key names it
ignores, the program's own exit code) is written there.
"""
from __future__ import annotations

import os
import sys
import sysconfig
from pathlib import Path


def divide_command() -> str:
    """What the terminal tests start: ``$DIVIDE_ACCEPTANCE_COMMAND`` when set (a packaged binary,
    for the smoke tests before a release), else the installed ``divide`` entry point next to this
    Python: what a user runs."""
    given = os.environ.get("DIVIDE_ACCEPTANCE_COMMAND")
    if given:
        return given
    name = "divide.exe" if os.name == "nt" else "divide"
    # where pip puts the launcher: this Python's scripts folder (Scripts\ on Windows, bin/ elsewhere), or next to
    # the interpreter (a virtual environment's bin/)
    folders = [Path(sysconfig.get_path("scripts")), Path(sys.executable).parent]
    for folder in folders:
        if (folder / name).exists():
            return str(folder / name)
    raise RuntimeError(f"{name} not found in {', '.join(map(str, folders))}: install divide in this environment "
                       "(pip install -e .)")


async def eventually(condition, timeout: float, what: str) -> None:
    """Wait for ``condition()`` (a process started or ended, a server listening), looking every 0.1 s and
    yielding to the terminal's session between looks; fail after ``timeout`` seconds. A bound in time, not
    in tries: a look at a text already on the screen returns at once, so counting them bounds nothing."""
    import asyncio
    import time

    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError(f"{what} (after {timeout:.0f} s)")
        await asyncio.sleep(0.1)


async def selected(terminal, text: str, timeout: float = 10.0) -> None:
    """Wait until ``text`` on the screen is drawn selected: its cells take a background other than the
    field's past its end. A dialog selects its line's text once it has refreshed, so a key typed before
    that is selected with the rest and replaced by the next one (divide #381); waiting for the selection
    on the screen is waiting for the dialog to be ready. The middle of the text and a cell a few columns
    past it are compared, so a column counted from 0 or from 1 reads the same."""
    import asyncio
    import time

    deadline = time.monotonic() + timeout
    while True:
        try:
            where = await terminal.get_by_text(text).location()
            row, first, last = where.start.row, where.start.column, where.end.column
            inside, = await terminal.cells(first + len(text) // 2, row)
            past, = await terminal.cells(last + 3, row)
            if inside.bg != past.bg or inside.inverse != past.inverse:
                return
        except Exception:  # not on the screen yet
            pass
        if time.monotonic() > deadline:
            raise AssertionError(f"{text!r} was not drawn selected (after {timeout:.0f} s)")
        await asyncio.sleep(0.1)

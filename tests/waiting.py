"""Waits for divide's tests, on TurboFrame's public test helpers (``turboframe.testing``).

A wait is a bound, not a pause: it returns as soon as its condition holds. The test files used to carry their
own loops that counted pauses of 0.05 s ("tries"); they now come here, keeping their signatures, so that no
assertion changes:

- ``until(pilot, check, tries=, ...)`` checks first, then pauses (the old ``until``);
- ``wait(pilot, condition, what, tries=)`` pauses first, then checks (the old ``wait``: the app gets one turn
  before the first look, as the keys just pressed may not have been handled yet).

Bounds. ``tries`` counted pauses, and a pause of 0.05 s lasts longer than that on a loaded runner, so the old
loops waited at least ``tries * 0.05`` seconds and often more. TurboFrame's ``wait_for`` keeps a deadline in
wall-clock seconds; it is set at ``tries * step * SLACK``, so no wait is shorter than it used to be. A wait
that still runs out has been waiting at least twice as long as its old bound, which tells a hang from a slow
runner (#47).

Diagnosis. A wait that runs out says what it waited for and the state of the app (``app_state``): its screens,
the dialog, the focus, the windows, Textual's workers and divide's child processes. With
``DIVIDE_TEST_EVIDENCE`` set (the CI does), the screen as it was is saved there too, as SVG and text.
"""

from __future__ import annotations

import os
from pathlib import Path

from turboframe import process
from turboframe.testing import dialog_ready, wait_for

__all__ = ["SLACK", "app_state", "dialog_ready", "until", "wait", "wait_for"]

SLACK = 2  # the deadline is twice the old loops' least time (a pause lasts longer than asked on a busy runner)


def children() -> list[str]:
    """divide's child processes still running (TurboFrame's process registry)."""
    out = []
    for p in process.running():
        args = getattr(p, "args", None)
        out.append(f"{getattr(p, 'pid', '?')} {process.command_line(args) if isinstance(args, list) else args!r}")
    return out


def app_state(app, tag: str = "failed") -> str:
    """What explains a wait that failed: the screens, the focus, the active window, the workers, the children."""
    desktop = getattr(app, "desktop", None)
    active = app.active_window() if hasattr(app, "active_window") else None
    lines = [
        f"screen stack: {[type(s).__name__ for s in app.screen_stack]}",
        f"dialog: {type(getattr(app.screen, 'dialog', None)).__name__}",
        f"dialog ready: {dialog_ready(app)}",
        f"focused: {app.focused!r}",
        f"desktop current: {getattr(desktop, 'current', None)!r}",
        f"active window: {type(active).__name__} {getattr(active, 'title', '')!r}",
        f"windows (bottom to top): {[type(w).__name__ for w in app.windows()] if hasattr(app, 'windows') else []}",
        f"workers: {[(w.name, w.group, w.state.name) for w in app.workers]}",
        f"child processes: {children()}",
    ]
    folder = os.environ.get("DIVIDE_TEST_EVIDENCE")
    if folder:  # the screen as it was, for a failure on a runner
        Path(folder).mkdir(parents=True, exist_ok=True)
        name = os.environ.get("PYTEST_CURRENT_TEST", "test").split(" ")[0]
        name = "".join(c if c.isalnum() or c in "-_." else "_" for c in name)
        (Path(folder) / f"{name}-{tag}.svg").write_text(app.export_screenshot(), encoding="utf-8")
        (Path(folder) / f"{name}-{tag}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return "\n".join(lines)


def _say(what) -> str:
    return str(what() if callable(what) else what) if what else ""


async def _bounded(pilot, check, seconds: float, what, detail) -> None:
    try:
        await wait_for(pilot, check, timeout=seconds, what=_say(what) or getattr(check, "__name__", "a condition"))
    except AssertionError as failure:
        extra = _say(detail)
        raise AssertionError(f"{failure}{chr(10) + extra if extra else ''}\n{app_state(pilot.app)}") from None


async def until(pilot, check, tries: int = 200, message=None, *, state=None, what="", step: float = 0.05,
                seconds: float | None = None) -> bool:
    """Until ``check()`` holds: checked first, then the app runs. ``message`` and ``state`` are callables whose
    text is added to a failure (the old helpers' arguments). Returns True, for the tests that assert on it."""
    bound = seconds if seconds is not None else tries * step * SLACK
    await _bounded(pilot, check, bound, what, message or state)
    return True


async def wait(pilot, condition, what="", tries: int = 200, *, step: float = 0.05) -> None:
    """The app runs one pause, then until ``condition()`` holds. ``what``: the failure's message, or a function
    that gives it."""
    await pilot.pause(step)
    await _bounded(pilot, condition, tries * step * SLACK, what, None)

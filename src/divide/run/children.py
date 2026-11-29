"""The processes divide starts die with it.

Language servers (phpactor indexes the whole project), PHP scripts under
Xdebug, ``php -S``, renders: none of them may outlive divide, whichever way it
ends (Alt+X, an error, Ctrl+C, a test that leaves, a kill). Two guards:

- every process is started with ``options()``: on Linux the kernel sends it
  SIGTERM when divide dies (``PR_SET_PDEATHSIG``), even if divide is killed;
- every process is ``track()``-ed, and ``kill_all()`` (when the app closes,
  and at exit) kills the ones still running.

``start()`` does all of that for ``asyncio.create_subprocess_exec``. Once the app
closes (``closing()``), ``start()`` starts nothing more, and ``settle()`` waits until
no process is still being started: divide's loop must not close while asyncio starts
one (#30, CPython gh-103847).
"""

from __future__ import annotations

import asyncio
import atexit
import weakref
import signal
import sys

_PR_SET_PDEATHSIG = 1
_running: list = []  # asyncio.subprocess.Process (or anything with .returncode and .kill())
_starting: set = set()  # one future per process asyncio is still starting, done once it has
_closing: "weakref.WeakSet[asyncio.AbstractEventLoop]" = weakref.WeakSet()  # loops whose app is closing


def _die_with_parent() -> None:  # runs in the child, before exec
    import ctypes

    ctypes.CDLL(None, use_errno=True).prctl(_PR_SET_PDEATHSIG, signal.SIGTERM)


def options() -> dict:
    """Keyword arguments for ``asyncio.create_subprocess_exec``."""
    return {"preexec_fn": _die_with_parent} if sys.platform.startswith("linux") else {}


def track(process):
    """Remember ``process`` to kill it when divide ends; returns it."""
    _running[:] = [p for p in _running if p.returncode is None]
    if process is not None:
        _running.append(process)
    return process


async def start(*argv, **kwargs):
    """``asyncio.create_subprocess_exec(*argv, **kwargs)`` with ``options()`` (which ``kwargs`` may
    extend), ``track()``-ed."""
    loop = asyncio.get_running_loop()
    if loop in _closing:
        # e.g. a timer that fired as the app closed: nothing may start now (see settle())
        raise asyncio.CancelledError("divide is closing")
    started = loop.create_future()
    _starting.add(started)
    try:
        return track(await asyncio.create_subprocess_exec(*argv, **{**options(), **kwargs}))
    finally:
        _starting.discard(started)
        started.set_result(None)


def closing() -> None:
    """The app on this loop is closing: ``start()`` starts nothing more on it."""
    _closing.add(asyncio.get_running_loop())


def opening() -> None:
    """An app runs on this loop (again): ``start()`` starts processes."""
    _closing.discard(asyncio.get_running_loop())


async def settle(timeout: float = 5.0) -> bool:
    """Wait (at most ``timeout`` seconds) until no process is still being started; True when none is.

    On Python 3.11 and 3.12 (CPython gh-103847, fixed in 3.13), a task cancelled while asyncio
    starts its process ends only once asyncio has connected that process's pipes. Closing the
    loop cancels every task at once, asyncio's own pipe connection among them: the task then
    waits for pipes that never connect, and the loop never closes (#30). So whatever divide is
    starting must have started, or failed to, before its loop closes: when the app unmounts, it
    calls ``closing()`` (nothing new starts) and then settles."""
    loop = asyncio.get_running_loop()
    pending = [f for f in _starting if f.get_loop() is loop and not f.done()]
    if pending:
        await asyncio.wait(pending, timeout=timeout)
    return not any(f.get_loop() is loop and not f.done() for f in _starting)


def kill(process) -> None:
    """Kill ``process`` if it still runs (one that just ended is not an error)."""
    try:
        process.kill()
    except (ProcessLookupError, OSError):
        pass


def running() -> list:
    return [p for p in _running if p.returncode is None]


def kill_all() -> None:
    """Kill every process divide started that still runs."""
    for process in running():
        kill(process)
    _running.clear()


atexit.register(kill_all)

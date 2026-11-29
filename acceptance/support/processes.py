"""The processes of one test, found by the mark in their environment (see :mod:`.isolation`).

Independent of divide: it does not ask divide what it started. A process divide started (PHP, a
language server, ``php -S``, git) inherits divide's environment, so it carries the mark too.
"""
from __future__ import annotations

import os
import time

import psutil

from .isolation import MARK


def marked(run_id: str) -> list[psutil.Process]:
    """The processes with the mark, except this one (a Pilot journey runs divide in the test's process)."""
    found = []
    own = os.getpid()
    for proc in psutil.process_iter(["pid"]):
        try:
            if proc.pid != own and proc.environ().get(MARK) == run_id:
                found.append(proc)
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess, OSError):
            continue
    return found


def describe(procs: list[psutil.Process]) -> str:
    lines = []
    for proc in procs:
        try:
            lines.append(f"{proc.pid} {' '.join(proc.cmdline())[:200]}")
        except psutil.Error:
            lines.append(f"{proc.pid} (gone)")
    return "\n".join(lines)


def wait_none_left(run_id: str, timeout: float) -> list[psutil.Process]:
    """The marked processes still alive after ``timeout`` seconds (none: an empty list).

    Polls the process table until it is empty or the deadline passes: the condition, not a sleep."""
    deadline = time.monotonic() + timeout
    while True:
        left = [p for p in marked(run_id) if p.is_running() and p.status() != psutil.STATUS_ZOMBIE]
        if not left or time.monotonic() >= deadline:
            return left
        time.sleep(0.05)


def kill(procs: list[psutil.Process]) -> None:
    """Cleanup after a failed check, so one test's leftovers never reach the next."""
    for proc in procs:
        try:
            proc.kill()
        except psutil.Error:
            pass

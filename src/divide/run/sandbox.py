"""Runs in bubblewrap (Linux): the project read-only, a folder of it bound to a temporary one, no network.

Generating twice and comparing (F3b) runs a Flow two times. A Flow's effects happen on each run, so the
two runs are made where they can do little: in bubblewrap (``bwrap``), without root, with

- the whole system read-only (``--ro-bind / /``), the project included;
- the output folder bound to a temporary folder, so what the Flow writes there lands outside the project;
- a private, empty ``/tmp`` (``--tmpfs /tmp``), gone after the run;
- no network (``--unshare-all``: a network namespace with no interface), and its own process tree, which
  dies with divide (``--die-with-parent``), in a session of its own (``--new-session``).

A Flow that writes anywhere else, or needs a database or a mail server over the network, fails there: the
run's report says it ran in this sandbox (:data:`DESCRIPTION`). The decision and the measurements are in
docs/function-simulation.md, 11 (#24).

bubblewrap is detected, never assumed (:func:`problem`): it is Linux only, and it needs unprivileged user
namespaces (or a profile that allows them for it). Where it cannot run, nothing runs twice. UI-independent.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from divide.i18n import _

DESCRIPTION = _("bubblewrap: the project read-only, the output folder in a temporary one, a private /tmp, no network")
PROBE_SECONDS = 10
_checked: dict[str, str | None] = {}


def problem(bwrap: str | None = None) -> str | None:
    """Why runs cannot be sandboxed here, or None when bubblewrap ran a probe. Checked once per path."""
    if sys.platform != "linux":
        return _("Generating twice needs bubblewrap, which is Linux only")
    found = bwrap or shutil.which("bwrap")
    if not found:
        return _("bwrap was not found in the PATH: install bubblewrap to generate twice")
    if found not in _checked:
        _checked[found] = _probe(found)
    return _checked[found]


def _probe(bwrap: str) -> str | None:
    try:
        done = subprocess.run([bwrap, "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--unshare-all",
                               "--die-with-parent", "true"], stdin=subprocess.DEVNULL, capture_output=True,
                              timeout=PROBE_SECONDS, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        return _("bubblewrap cannot run here: {error}").format(error=exc)
    if done.returncode != 0:
        said = done.stderr.decode("utf-8", "replace").strip().splitlines()
        return _("bubblewrap cannot run here: {error}").format(error=said[0] if said else done.returncode)
    return None


def _under(path: Path, folder: Path) -> bool:
    return path == folder or folder in path.parents


def arguments(project: Path, folder: Path, target: Path, visible: list[Path] | tuple[Path, ...] = (),
              bwrap: str | None = None) -> list[str]:
    """``bwrap`` and its options, to put before ``php ...``: ``project`` read-only, its ``folder`` (the output
    folder, which must exist: it is the mount point) bound to ``target``, a private ``/tmp``. ``visible`` are
    other paths the run reads (the Runner bootstrap, a context file, a function root): those under ``/tmp``
    are bound again, read-only, over the private one, as the project is."""
    project, folder = project.resolve(), folder.resolve()
    tmp = Path("/tmp").resolve()
    args = [bwrap or shutil.which("bwrap") or "bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc",
            "--tmpfs", str(tmp)]
    again: list[Path] = []
    for path in (project, *(Path(p).resolve() for p in visible)):
        if _under(path, tmp) and not any(_under(path, seen) for seen in again):
            again.append(path)
    for path in again:
        args += ["--ro-bind", str(path), str(path)]
    args += ["--bind", str(target.resolve()), str(folder),
             "--unshare-all", "--die-with-parent", "--new-session", "--chdir", str(project)]
    return args

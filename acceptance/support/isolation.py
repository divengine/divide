"""Each test runs divide on a copy of a project, with settings of its own.

- The user's settings, histories, recent lists (``XDG_CONFIG_HOME``, on every system) and Div setup (``DIV_HOME``)
  are replaced by empty folders of the test, outside the project (divide writes recent folders
  at start, and a search inside the project would find them).
- Trust is never inherited: a test that needs a trust decision makes it through the UI.
- ``DIVIDE_ACCEPTANCE_RUN`` marks every process the test starts, and every process those start
  (children inherit the environment). :mod:`.processes` finds them by that mark.
"""
from __future__ import annotations

import os
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
EXAMPLES = REPO / "examples"
MARK = "DIVIDE_ACCEPTANCE_RUN"


@dataclass
class Sandbox:
    root: Path      # the project divide opens
    home: Path      # settings and Div setup of this test only
    run_id: str     # the value of MARK in every process of this test

    def env(self, base: dict | None = None) -> dict:
        env = dict(os.environ if base is None else base)
        env.update({
            "XDG_CONFIG_HOME": str(self.home / "config"),
            "DIV_HOME": str(self.home / "div"),
            MARK: self.run_id,
        })
        return env

    def apply(self, monkeypatch) -> None:
        """The same, for a divide that runs in the test's own process (Pilot)."""
        for key, value in self.env({}).items():
            monkeypatch.setenv(key, value)


def sandbox(tmp_path: Path, name: str = "project") -> Sandbox:
    home = tmp_path / "home"
    for sub in ("config", "div"):
        (home / sub).mkdir(parents=True)
    root = tmp_path / name
    root.mkdir()
    return Sandbox(root.resolve(), home.resolve(), uuid.uuid4().hex)


def copy_example(box: Sandbox, example: str) -> Path:
    """``examples/<example>`` into the sandbox's project, without what a run makes (build/, divide's
    run state under .div/runner/) and with the example's installed vendor/ linked, not copied."""
    source = EXAMPLES / example
    shutil.copytree(source, box.root, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("build", "vendor", "composer.lock", "runner", "function-tests",
                                                  "function-simulations", "simulation", "simulations"))
    vendor = source / "vendor"
    if vendor.is_dir():
        try:
            (box.root / "vendor").symlink_to(vendor, target_is_directory=True)
        except OSError:  # Windows without the right to make links
            shutil.copytree(vendor, box.root / "vendor")
    return box.root

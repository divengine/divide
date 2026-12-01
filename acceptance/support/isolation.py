"""Each test runs divide on a copy of a project, with settings of its own.

The sandbox is TurboFrame's (``turboframe.testing.terminal``): the user's settings, histories and recent lists
are replaced by empty folders of the test, outside the project, and ``DIVIDE_ACCEPTANCE_RUN`` marks every
process the test starts (children inherit it). divide adds its Div setup (``DIV_HOME``) and its examples.
Trust is never inherited: a test that needs a trust decision makes it through the UI.
"""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # not imported before pytest registers it as a plugin
    from turboframe.testing.terminal import Sandbox

REPO = Path(__file__).resolve().parents[2]
EXAMPLES = REPO / "examples"
MARK = "DIVIDE_ACCEPTANCE_RUN"


def with_div_home(box: Sandbox) -> Sandbox:
    """divide's own Div setup folder, empty, in the test's settings."""
    div = box.home / "div"
    div.mkdir(exist_ok=True)
    box.extra["DIV_HOME"] = str(div)
    return box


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

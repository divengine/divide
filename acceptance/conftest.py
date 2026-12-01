"""Fixtures of the acceptance tests (acceptance/journeys and acceptance/terminal).

Not collected by the unit and integration suite (``testpaths = ["tests"]``): this folder runs only
when it is named, ``pytest acceptance/journeys`` or ``pytest acceptance/terminal``.

The fixtures are TurboFrame's pytest plugin (``turboframe.testing.terminal``), with the prefix ``DIVIDE``
(``turboframe_acceptance_prefix`` in pyproject.toml): ``evidence``, ``checkpoint``, ``box``,
``no_process_left`` and ``terminal``. On a failure, the test's evidence (the screen, the terminal's trace, the
processes left) is kept in ``$DIVIDE_ACCEPTANCE_ARTIFACTS/<test>/`` when that variable is set (CI uploads that
folder); a scenario's checkpoints (its screens at meaningful moments) are kept whatever the outcome in
``$DIVIDE_ACCEPTANCE_CHECKPOINTS/<test>/``. divide adds its Div setup to the sandbox and its own preconditions.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from support.isolation import MARK, copy_example, with_div_home  # noqa: E402

# The plugin is imported by pytest, not here: a module imported before pytest registers it is not rewritten
# for its assertions (PytestAssertRewriteWarning). Its helpers are imported where they are used.
pytest_plugins = ["turboframe.testing.terminal"]

__all__ = ["copy_example", "need"]


def need(ok: bool, reason: str) -> None:
    """TurboFrame's: a precondition, skipped locally and failed in CI (DIVIDE_ACCEPTANCE_STRICT=1)."""
    from turboframe.testing.terminal import need as tf_need

    tf_need(ok, reason)


@pytest.fixture
def box(evidence, tmp_path):
    """TurboFrame's sandbox, with divide's own Div setup folder (DIV_HOME) of the test."""
    from turboframe.testing.terminal import sandbox

    return with_div_home(sandbox(tmp_path, MARK))


@pytest.fixture
def generator_project(box) -> Path:
    root = copy_example(box, "generator")
    runner = root / "vendor" / "divengine" / "runner" / "bin" / "run.php"
    need(bool(shutil.which("php")) and runner.is_file(), "needs php and composer install --working-dir examples/generator")
    return root


@pytest.fixture
def php():
    need(bool(shutil.which("php")), "needs php")

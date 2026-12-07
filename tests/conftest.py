import os

os.environ.setdefault("DIVIDE_LANGUAGE", "en")  # before divide makes its texts: the tests read them in English

import json

import pytest

pytest_plugins = ["turboframe.testing"]  # isolated_config (TurboFrame's public test helpers)


from turboframe.ui import progress  # run_with_progress reads its auto-close times there


# A test's time limit (pytest-timeout), so that a test that hangs fails with its tracebacks instead of silencing
# the CI job for 30 minutes (#30). The slowest test on main 43795f8 took about 30 s (test_composer's
# test_run_streams_and_stops on Windows; under 14 s on Linux, from the CI log's timestamps), so 120 s is four
# times that. A test that needs longer says so with its own @pytest.mark.timeout. acceptance/ is not under it.
TEST_TIMEOUT = 120


def pytest_collection_modifyitems(config, items):
    if not config.pluginmanager.hasplugin("timeout"):
        return
    for item in items:
        if item.get_closest_marker("timeout") is None:
            item.add_marker(pytest.mark.timeout(TEST_TIMEOUT))


def pytest_addoption(parser):
    # pyproject.toml's turboframe_acceptance_prefix is for acceptance/ (TurboFrame's plugin): known here too
    parser.addini("turboframe_acceptance_prefix", "the acceptance tests' variables' prefix (acceptance/)", default="DIVIDE")


@pytest.fixture(autouse=True)
def quick_progress(monkeypatch):
    """A successful job's progress box closes at once (the user would see it for a moment)."""
    monkeypatch.setattr(progress, "AUTO_CLOSE", 0.01)


@pytest.fixture(autouse=True)
def own_config(isolated_config):
    """Never the user's settings or caches (TurboFrame's ``isolated_config``: XDG and, on Windows, APPDATA and
    LOCALAPPDATA point at temporary folders), and no language server (one the user installed would join in).
    Tests that need other settings write them in that folder, or point XDG_CONFIG_HOME elsewhere themselves."""
    (isolated_config / "divide").mkdir()
    (isolated_config / "divide" / "config.json").write_text(json.dumps({"lsp": {"php": "off"}}), encoding="utf-8")


@pytest.fixture(autouse=True)
def own_div_home(tmp_path_factory, monkeypatch):
    """Never the user's ~/.div/setup.json: an empty Div home of the tests' own."""
    monkeypatch.setenv("DIV_HOME", str(tmp_path_factory.mktemp("div-home")))

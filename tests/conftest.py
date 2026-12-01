import os

os.environ.setdefault("DIVIDE_LANGUAGE", "en")  # before divide makes its texts: the tests read them in English

import json

import pytest


from turboframe.ui import progress  # run_with_progress reads its auto-close times there


def pytest_addoption(parser):
    # pyproject.toml's turboframe_acceptance_prefix is for acceptance/ (TurboFrame's plugin): known here too
    parser.addini("turboframe_acceptance_prefix", "the acceptance tests' variables' prefix (acceptance/)", default="DIVIDE")


@pytest.fixture(autouse=True)
def quick_progress(monkeypatch):
    """A successful job's progress box closes at once (the user would see it for a moment)."""
    monkeypatch.setattr(progress, "AUTO_CLOSE", 0.01)


@pytest.fixture(autouse=True)
def own_config(tmp_path_factory, monkeypatch):
    """Never the user's settings (a language server they installed would join in);
    tests that need settings point XDG_CONFIG_HOME elsewhere themselves."""
    home = tmp_path_factory.mktemp("config")
    (home / "divide").mkdir()
    (home / "divide" / "config.json").write_text(json.dumps({"lsp": {"php": "off"}}), encoding="utf-8")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home))


@pytest.fixture(autouse=True)
def own_div_home(tmp_path_factory, monkeypatch):
    """Never the user's ~/.div/setup.json: an empty Div home of the tests' own."""
    monkeypatch.setenv("DIV_HOME", str(tmp_path_factory.mktemp("div-home")))

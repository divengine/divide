"""divide's web mode: ``divide --web`` hands the command line to TurboFrame's ``web.launch`` before divide reads
its own options (the browser scenarios themselves are acceptance/web)."""

import pytest

from divide import app as app_module


def test_web_hands_over_to_turboframe_and_runs_nothing_else(monkeypatch):
    given = []
    monkeypatch.setattr(app_module.web, "launch", lambda argv, title=None: given.append((argv, title)) or True)
    monkeypatch.setattr(app_module, "Divide", lambda *a, **k: pytest.fail("the terminal interface started"))
    app_module.main(["--web", "127.0.0.1:9090", "--res", "120x40", "."])
    assert given == [(["divide", "--web", "127.0.0.1:9090", "--res", "120x40", "."], "divide")]


def test_without_web_divide_reads_its_options_as_always(monkeypatch, tmp_path):
    started = []
    monkeypatch.setattr(app_module.web, "launch", lambda argv, title=None: False)
    monkeypatch.setattr(app_module, "Divide", lambda root, files, **k: started.append((root, files, k)) or _Run())
    app_module.main([str(tmp_path), "--palette", "turbo-c"])
    assert started == [(tmp_path.resolve(), [], {"palette": "turbo-c", "colors": None})]


class _Run:
    def run(self) -> None:
        pass


def test_mcp_does_not_go_with_web(capsys):
    with pytest.raises(SystemExit) as stop:
        app_module.main(["--mcp", ".", "--web", "127.0.0.1:9090"])
    assert stop.value.code == 2 and "--mcp" in capsys.readouterr().err


def test_the_help_names_web_and_res(capsys):
    with pytest.raises(SystemExit):
        app_module.main(["--help"])
    out = capsys.readouterr().out
    assert "--web [HOST:]PORT" in out and "--res COLSxROWS|auto" in out and "127.0.0.1:8000" in out

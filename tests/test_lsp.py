import json
import sys
from pathlib import Path

import pytest

from divide import lsp
from divide.app import Divide
from divide.ui.lsp import clean_hover

FAKE = Path(__file__).with_name("fake_lsp_server.py")

SRC = """<?php
class Shop {
    public function total(): float { return 1.0; }
}
$shop = new Shop();
echo $shop->
"""


async def settle(pilot, n=8):
    for _ in range(n):
        await pilot.pause()


async def until(pilot, pred, tries=200):
    for _ in range(tries):
        if pred():
            return True
        await pilot.pause(0.05)
    return False


def test_a_hover_loses_php_open_tags():
    assert clean_hover("```php\n<?php class A\n```\n\n\n\nDoc") == "class A\n\nDoc"


def test_find_command(tmp_path):
    server = lsp.spec("phpactor")
    assert lsp.find_command(server, tmp_path, [sys.executable, str(FAKE)]) == [sys.executable, str(FAKE)]
    (tmp_path / "vendor" / "bin").mkdir(parents=True)
    (tmp_path / "vendor" / "bin" / "phpactor").write_text("", encoding="utf-8")
    assert lsp.find_command(server, tmp_path) == [str(tmp_path / "vendor/bin/phpactor"), "language-server"]
    assert lsp.find_command(server, tmp_path, ["/nowhere/phpactor"]) is None


@pytest.fixture
def fake_server(tmp_path, monkeypatch):
    home = tmp_path / "config"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home))
    (home / "divide").mkdir(parents=True)
    (home / "divide" / "config.json").write_text(json.dumps({
        "lsp": {"php": "phpactor"},
        "lsp_commands": {"phpactor": [sys.executable, str(FAKE)]},
    }), encoding="utf-8")


async def test_language_server_in_the_editor(tmp_path, fake_server):
    project = tmp_path / "p"
    project.mkdir()
    (project / "a.php").write_text(SRC, encoding="utf-8")
    app = Divide(project, [project / "a.php"])
    async with app.run_test(size=(120, 36)) as pilot:
        await settle(pilot)
        win = app.active_editor()
        ed = win.editor
        assert await until(pilot, lambda: app.lsp_session(ed) is not None), app.lsp_status(ed)
        assert app.lsp_status(ed) == "phpactor"

        # the server's diagnostics join PHP's in the editor
        ed.move_cursor((4, 0))
        ed.insert("// BAD\n")
        assert await until(pilot, lambda: any("BAD is not allowed" in d.message for d in ed.diagnostics))
        assert [d.severity for d in ed.diagnostics if "BAD" in d.message] == ["warning"]

        # completion after ->, filtered as you type, snippets with the caret inside
        ed.move_cursor((6, len("echo $shop->")))
        await pilot.press("t")
        assert await until(pilot, lambda: ed.completing)
        assert [c.label for c in ed._popup.items] == ["total", "taxes", "Tpl (Engine)"]
        await pilot.press("o")
        assert await until(pilot, lambda: ed.completing and [c.label for c in ed._popup.items] == ["total"])
        await pilot.press("enter")
        await settle(pilot)
        assert ed.document.get_line(6) == "echo $shop->total()" and ed.cursor_location == (6, len("echo $shop->total("))

        # Ctrl+F1: the server's hover, in a box under the cursor (any key closes it)
        ed.move_cursor((5, 14))
        await pilot.press("ctrl+f1")
        assert await until(pilot, lambda: ed.hover_shown)
        await pilot.press("escape")
        await settle(pilot)
        assert not ed.hover_shown

        # Ctrl+Enter on a symbol: its definition
        ed.move_cursor((5, 14))
        await pilot.press("ctrl+enter")
        assert await until(pilot, lambda: ed.selection.start == (1, 6))
        assert ed.selection.end == (1, 10)

        # the documentation of the selected completion, beside the list
        ed.move_cursor((6, len("echo $shop->total()")))
        ed.insert(";\n$shop->")
        await pilot.press("t", "o")
        assert await until(pilot, lambda: ed.completing and ed._doc is not None and ed._doc.display)
        assert ed._doc.lines == ["float", "", "Shop::total", "", "Adds it all up."]  # its detail, then its documentation
        await pilot.press("escape")
        await settle(pilot)
        assert not ed._doc.display

        # the signature over the line while typing the arguments, the parameter marked
        ed.insert("tal(")
        assert await until(pilot, lambda: ed.signature_shown)
        lines, mark = ed._signature.lines, ed._signature.mark
        assert lines[0] == "total(int $a, string $b): float" and lines[0][mark[1]:mark[2]] == "int $a"
        assert "Adds it all up." in lines
        await pilot.press("1", ",")
        assert await until(pilot, lambda: ed.signature_shown and ed._signature.lines[0][ed._signature.mark[1]:ed._signature.mark[2]] == "string $b")
        await pilot.press(")")
        assert await until(pilot, lambda: not ed.signature_shown)
        ed.insert(";")

        # a class: inserted by its name, with the `use` line the server sends
        ed.move_cursor((ed.document.line_count - 1, 0))
        ed.insert("$t = new ")
        await pilot.press("T", "p")
        assert await until(pilot, lambda: ed.completing and [c.label for c in ed._popup.items] == ["Tpl (Engine)"])
        await pilot.press("enter")
        await settle(pilot)
        assert ed.text.startswith("<?php\n\nuse Engine\\Tpl;\nclass Shop {")  # the edits in the server's order
        assert ed.document.get_line(ed.cursor_location[0]) == "$t = new Tpl" and ed.cursor_location[1] == len("$t = new Tpl")

        await app.lsp_shutdown()


async def test_without_a_server_the_status_says_so(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PATH", "/nonexistent")
    project = tmp_path / "p"
    project.mkdir()
    (project / "a.php").write_text("<?php\n", encoding="utf-8")
    app = Divide(project, [project / "a.php"])
    async with app.run_test(size=(120, 36)) as pilot:
        await settle(pilot)
        ed = app.active_editor().editor
        assert app.lsp_session(ed) is None
        assert "install phpactor or intelephense" in app.lsp_status(ed)

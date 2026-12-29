"""Debug > Divengine: what the Divengine libraries hold where the program stopped (divide.run.libs).

The program's ``divengine\\ways`` is a stand-in with Ways' shapes: the real library is not a test
dependency. Needs php and Xdebug (php.ini or DIVIDE_XDEBUG), skipped otherwise."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from divide.run import dbgp, libs

PHP = shutil.which("php")
XDEBUG = os.environ.get("DIVIDE_XDEBUG")


def _xdebug() -> bool:
    if PHP is None:
        return False
    if XDEBUG and Path(XDEBUG).is_file():
        return True
    return "xdebug" in subprocess.run([PHP, "-m"], capture_output=True, text=True).stdout.lower().split()


needs_xdebug = pytest.mark.skipif(not _xdebug(), reason="needs php and Xdebug")

MODERN = """<?php
namespace divengine;
class ways
{
    public static function getRegistry(): array
    {
        return [
            'version' => '2.6.0',
            'listen' => [
                ['way' => 'hello/{name}', 'method' => 'GET', 'controller' => 'hello'],
                ['way' => 'contact/', 'method' => 'GET', 'controller' => 'home@Contact'],
            ],
            'controllers' => [
                'hello' => ['id' => 'hello', 'class_name' => null, 'path' => null, 'is_closure' => true,
                            'properties' => [], 'name' => 'closure', 'file' => __FILE__, 'line' => 30],
                'home' => ['id' => 'home', 'class_name' => 'Home', 'path' => 'Home.php', 'is_closure' => false,
                           'properties' => []],
            ],
            'hooks' => [['controller' => 'hello', 'moment' => 'before run', 'name' => 'closure', 'file' => __FILE__, 'line' => 31]],
            'rules' => ['open' => ['name' => 'open', 'file' => __FILE__, 'line' => 32]],
            'state' => ['current_way' => 'hello/Ada', 'executions' => 1, 'done' => ['w1' => ['hello' => true]]],
        ];
    }
}
"""
LEGACY = """<?php
namespace divengine;
class ways
{
    public static $__listen = ['home/' => ['GET' => ['home']]];
    public static $__controllers = ['home' => ['class_name' => 'Home', 'path' => 'Home.php', 'prop' => [],
                                               'is_closure' => false, 'closure' => null]];
}
"""
HOME = "<?php\nclass Home\n{\n    public static function Run() {}\n\n    public static function Contact() {}\n}\n"
MAIN = "<?php\n{require}\n$x = 1;\necho 'ok';\n"


async def paused_at_echo(tmp_path: Path, library: str | None):
    (tmp_path / "Home.php").write_text(HOME)
    if library is not None:
        (tmp_path / "ways.php").write_text(library)
    script = tmp_path / "main.php"
    script.write_text(MAIN.replace("{require}", "require __DIR__ . '/ways.php';" if library else "// no Ways"))
    ini = await dbgp.xdebug_ini(extension=XDEBUG)
    session = dbgp.DebugSession(script, [], ini=ini)
    await session.start()
    await session.set_breakpoint(script, 4)
    await session.resume("run")
    return session, script


@needs_xdebug
async def test_ways_2_6_through_its_registry(tmp_path):
    session, script = await paused_at_echo(tmp_path, MODERN)
    try:
        found = await libs.ways_runtime(session, script.parent)
        assert session.state == "break"
        # the session's own limit is given back
        assert (await session.evaluate("str_repeat('a', 3000)")).value.count("a") < 3000
    finally:
        await session.stop()
    assert found is not None and found.version == "2.6.0" and not found.legacy
    assert (found.current_way, found.executions, found.done) == ("hello/Ada", 1, ["hello"])
    hello, contact = found.ways
    assert (hello.method, hello.way, hello.controller) == ("GET", "hello/{name}", "hello")
    assert (hello.code.file.name, hello.code.line) == ("ways.php", 30)  # the closure
    assert contact.code == libs.Place(tmp_path / "Home.php", 6)  # Home::Contact
    assert [(h.controller, h.moment, h.code.line) for h in found.hooks] == [("hello", "before run", 31)]
    assert [(r.name, r.code.line) for r in found.rules] == [("open", 32)]


@needs_xdebug
async def test_an_older_ways_through_its_public_arrays(tmp_path):
    session, script = await paused_at_echo(tmp_path, LEGACY)
    try:
        found = await libs.ways_runtime(session, script.parent)
    finally:
        await session.stop()
    assert found is not None and found.legacy and found.version is None
    (home,) = found.ways
    assert (home.method, home.way, home.controller) == ("GET", "home/", "home")
    assert home.code == libs.Place(tmp_path / "Home.php", 4)  # Home::Run
    assert not found.hooks and not found.rules


@needs_xdebug
async def test_no_ways_loaded(tmp_path):
    session, script = await paused_at_echo(tmp_path, None)
    try:
        assert await libs.ways_runtime(session, script.parent) is None
    finally:
        await session.stop()


def test_the_rows_of_the_window(tmp_path):
    from divide.ui.libsview import ways_rows

    found = libs.parse_ways(json.loads(json.dumps({
        "version": "2.6.0",
        "listen": [{"way": "hello/{name}", "method": "GET", "controller": "hello"}],
        "controllers": {"hello": {"is_closure": True, "file": str(tmp_path / "index.php"), "line": 9}},
        "hooks": [], "rules": {"open": {"file": str(tmp_path / "index.php"), "line": 20}},
        "state": {"current_way": "hello/Ada", "executions": 1, "done": {"w": {"hello": True}}},
    })), tmp_path)
    assert [text for text, _place in ways_rows(found, tmp_path)] == [
        "── Ways 2.6.0 ──",
        "current way: hello/Ada",
        "executions: 1   done: hello",
        "GET    hello/{name}  -> hello  index.php:9",
        "rule open  index.php:20",
    ]


@pytest.fixture
def xdebug_settings(isolated_config):
    settings = {"lsp": {"php": "off"}}
    if XDEBUG:
        settings["xdebug"] = XDEBUG
    (isolated_config / "divide").mkdir(exist_ok=True)
    (isolated_config / "divide" / "config.json").write_text(json.dumps(settings), encoding="utf-8")


@needs_xdebug
async def test_the_divengine_window_while_paused(tmp_path, xdebug_settings):
    from divide.app import Divide
    from divide.ui.libsview import DivengineWindow
    from waiting import until

    (tmp_path / "Home.php").write_text(HOME)
    (tmp_path / "ways.php").write_text(MODERN)
    script = tmp_path / "main.php"
    script.write_text(MAIN.replace("{require}", "require __DIR__ . '/ways.php';"))
    app = Divide(tmp_path, [script])
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        app.show_divengine()
        await until(pilot, lambda: isinstance(app.divengine_window(), DivengineWindow), what="the window")
        window = app.divengine_window()
        await until(pilot, lambda: window.lines == ["(not running)"], what=lambda: f"not running: {window.lines}")
        app.breakpoints = {script.resolve(): {4}}
        app.raise_window(app.window_for(script.resolve()))
        await pilot.press("ctrl+f9")
        await until(pilot, lambda: app.paused, tries=300, what="paused at the breakpoint")
        await until(pilot, lambda: window.lines[:2] == ["── Ways 2.6.0 ──", "current way: hello/Ada"],
                    what=lambda: f"the Ways section: {window.lines}")
        index = next(i for i, line in enumerate(window.lines) if "home@Contact" in line)
        window.activate(index)
        await until(pilot, lambda: app.active_editor() is not None and app.active_editor().path == (tmp_path / "Home.php").resolve(),
                    what="Home.php opened")
        assert app.active_editor().editor.cursor_location[0] == 5
        await pilot.press("ctrl+f2")
        await until(pilot, lambda: app.session is None, what="the program reset")
        await until(pilot, lambda: window.lines == ["(not running)"], what="the window emptied")

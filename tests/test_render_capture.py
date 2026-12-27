"""The Div renders a Function test made (divide.run.rendercap, H7): what each ``new div(...)`` was
given, read by Xdebug at Div's constructor, and traced again with that data.

The decoding and the report need nothing; the harness's helper needs php; the capture needs Xdebug
(php.ini or DIVIDE_XDEBUG=path/xdebug.so) and ``composer install --working-dir examples/generator``;
the dialog is driven with the capture replaced, so it needs php and the example only.
"""

import asyncio
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from divide.run import functest as ft
from divide.run import rendercap as rc

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "generator"
VENDOR = EXAMPLE / "vendor"
XDEBUG = os.environ.get("DIVIDE_XDEBUG")
needs_php = pytest.mark.skipif(not shutil.which("php"), reason="needs php")
needs_example = pytest.mark.skipif(
    not (shutil.which("php") and (VENDOR / "divengine" / "runner" / "src" / "runner.php").is_file()),
    reason="needs php and composer install --working-dir examples/generator")


def _xdebug() -> bool:
    if not shutil.which("php"):
        return False
    if XDEBUG and Path(XDEBUG).is_file():
        return True
    return "xdebug" in subprocess.run(["php", "-m"], capture_output=True, text=True).stdout.lower().split()


@pytest.fixture
def project(tmp_path) -> Path:
    root = tmp_path / "generator"
    shutil.copytree(EXAMPLE, root, ignore=shutil.ignore_patterns("build", "vendor", "composer.lock"))
    try:
        (root / "vendor").symlink_to(VENDOR, target_is_directory=True)
    except OSError:  # Windows without the right to make links
        shutil.copytree(VENDOR, root / "vendor")
    return root.resolve()


# ------------------------------------------------------------------ decoding, no php
def test_the_harness_markers_are_unwrapped_as_div_reads_the_data_and_said_approximate():
    assert rc.plain({"a": 1, "b": [1, "x"]}) == ({"a": 1, "b": [1, "x"]}, False)
    obj = {"__divide": "object", "class": "Dto", "properties": {"name": "n", "inner": {"__divide": "closure"}}}
    assert rc.plain({"dto": obj}) == ({"dto": {"name": "n", "inner": None}}, True)
    assert rc.plain({"__divide": "object", "class": "J", "json": {"k": 2}}) == ({"k": 2}, True)
    assert rc.plain({"list": {"0": 1, "__divide_truncated": 9000}}) == ({"list": {"0": 1}}, True)
    assert rc.plain({"f": {"__divide": "float", "value": "NAN"}}) == ({"f": "NAN"}, True)


def test_a_render_is_read_from_what_the_helper_returned(tmp_path):
    tpl = tmp_path / "page.tpl"
    text = json.dumps({"template": str(tpl), "source": None, "data_file": None,
                       "items": {"title": "T", "rows": [1, 2]}, "items_type": "array"})
    r = rc.parse(1, text, tmp_path / "lib.php", 12)
    assert (r.template, r.data, r.approximate, r.caller, r.line) == (tpl, {"title": "T", "rows": [1, 2]}, False, tmp_path / "lib.php", 12)
    assert json.loads(r.data_text()) == {"title": "T", "rows": [1, 2]}
    inline = rc.parse(2, json.dumps({"template": None, "source": "Hi {$name}", "data_file": None, "items": None,
                                     "items_type": "null"}), None, 0)
    assert inline.source == "Hi {$name}" and inline.data_text() is None  # no data: Div's convention
    data = tmp_path / "page.json"
    data.write_text('{"title": "F"}')
    from_file = rc.parse(3, json.dumps({"template": str(tpl), "data_file": str(data), "items": None, "items_type": "string"}), None, 0)
    assert from_file.data_text() == '{"title": "F"}'
    assert rc.parse(4, '{"error": "json"}', None, 0).error == "json"
    assert rc.parse(5, "{cut", None, 0).cut  # over max_data, Xdebug cut the string


def test_divs_own_sub_engines_are_not_the_functions_renders(tmp_path):
    div, lib, sub = tmp_path / "div.php", tmp_path / "lib.php", tmp_path / "MyTpl.php"
    frame = lambda where, file: SimpleNamespace(where=where, file=file, line=1)  # noqa: E731
    ctor = frame("divengine\\div->__construct", div)
    assert not rc._internal([ctor, frame("generator\\render", lib)])
    assert rc._internal([ctor, frame("divengine\\div->parseList", div)])
    assert rc._internal([ctor, frame("MyTpl::__construct", sub), frame("divengine\\div->parseList", div)])
    assert not rc._internal([ctor, frame("MyTpl::__construct", sub), frame("generator\\render", lib)])


def test_the_report_lists_each_render_with_its_data_and_caller(tmp_path):
    result = ft.TestResult(SimpleNamespace(qualified="render:php_class"), "returned")
    renders = [rc.Render(1, template=tmp_path / "templates/dto.tpl", data={"a": 1, "b": 2}, data_type="array",
                         caller=tmp_path / "lib/generator.php", line=95),
               rc.Render(2, source="x" * 7, data_type="null", caller=tmp_path / "f.php", line=3, approximate=True),
               rc.Render(3, cut=True)]
    text = rc.report(rc.Capture(result, renders, skipped=2), tmp_path)
    assert "Renders (5), in the order they ran:" in text
    assert "1. templates/dto.tpl · data: 2 key(s) · called at lib/generator.php:95" in text
    assert "2. a template in a string (7 characters) · no data" in text and "(approximate" in text
    assert "data over 5 MB: not kept" in text and "2 more not read (at most 100)." in text
    assert "none" in rc.report(rc.Capture(result), tmp_path)


# ------------------------------------------------------------------ the harness's helper, php only
@needs_php
def test_the_helper_says_what_divs_constructor_was_given(tmp_path):
    source = ft.HARNESS.read_text(encoding="utf-8")
    start = source.index("function __divide_functest_value(")
    end = source.index("/** The context without what divide")
    (tmp_path / "page.tpl").write_text("{$title}")
    (tmp_path / "data.json").write_text('{"title": "F"}')
    script = tmp_path / "probe.php"
    script.write_text("<?php\n" + source[start:end] + r"""
class Dto { public $name = 'n'; private $hidden = 1; }
echo __divide_functest_render('page.tpl', ['title' => 'T', 'dto' => new Dto()]), "\n";
echo __divide_functest_render('page', 'data'), "\n";
echo __divide_functest_render("Hi {\$name}\n", null), "\n";
""")
    out = subprocess.run(["php", str(script)], cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    first, second, third = (json.loads(line) for line in out.stdout.splitlines())
    assert Path(first["template"]) == (tmp_path / "page.tpl").resolve() and first["source"] is None
    assert first["items"] == {"title": "T", "dto": {"__divide": "object", "class": "Dto", "properties": {"name": "n"}}}
    assert Path(second["template"]).name == "page.tpl" and Path(second["data_file"]).name == "data.json"  # Div's .tpl and .json
    assert second["items"] is None and second["items_type"] == "string"
    assert (third["template"], third["source"], third["items_type"]) == (None, "Hi {$name}\n", "null")


# ------------------------------------------------------------------ the capture, Xdebug
@needs_example
@pytest.mark.skipif(not _xdebug(), reason="needs Xdebug (php.ini or DIVIDE_XDEBUG=path/xdebug.so)")
def test_render_php_class_is_captured_with_the_data_template_data_gave_and_traces_to_the_same_class(project):
    from divide.run import flowfunctions as ff
    from divide.run import flowmodel as fm
    from divide.run.render import find_engine
    from divide.run.trace import trace_render

    functions = fm.functions_for(project, "", {}, ff.load_settings(project))
    model = {"model": "model/package_info.json", "output": "build"}
    loaded = asyncio.run(ft.run_test(ft.request_for(project, functions, None, "load_model", model)))
    request = ft.request_for(project, functions, "render", "php_class", loaded.after)
    found = asyncio.run(rc.capture(request, xdebug=XDEBUG))
    assert (found.result.status, found.result.returned) == ("returned", "src/PackageInfo.php"), found.result.stderr
    assert len(found.renders) == 1 and found.skipped == 0  # Div's sub-engines (the fields' list) left out
    render = found.renders[0]
    assert render.template == project / "templates/dto.tpl"
    assert render.caller == project / "lib/generator.php"
    line = next(n for n, text in enumerate((project / "lib/generator.php").read_text().split("\n"), 1) if "new div(" in text)
    assert render.line == line and not render.approximate
    provided = subprocess.run(["php", "tools/template-data.php"], cwd=project, capture_output=True, text=True, timeout=60)
    assert render.data == json.loads(provided.stdout)  # what the data provider prints: the same data
    assert "1. templates/dto.tpl · data: " in rc.report(found, project)

    engine = find_engine([project])
    trace = asyncio.run(trace_render(engine, render.template, render.template.read_text(), render.data_text(), cwd=project))
    assert not trace.result.fatal
    assert trace.result.output == (project / "build/src/PackageInfo.php").read_text()  # the class the Step wrote


# ------------------------------------------------------------------ the dialog, capture replaced
@needs_example
async def test_renders_runs_the_capture_reports_and_traces_the_chosen_render(project, monkeypatch):
    import waiting
    from divide.app import Divide
    from divide.ui.functest import FunctionTestDialog, RendersDialog
    from divide.ui.tracer import TraceWindow

    template = project / "templates/readme.tpl"
    seen = {}

    async def fake_capture(request, **kwargs):
        seen["request"] = request
        result = ft.TestResult(request, "returned", 0, returned="README.md", before=request.context, after=request.context)
        data = {"namespace": "App", "class": "PackageInfo", "description": "d", "fields": []}
        return rc.Capture(result, [rc.Render(1, template=template, data=data, data_type="array",
                                             caller=project / "lib/generator.php", line=95)])

    monkeypatch.setattr(rc, "capture", fake_capture)
    from divide.app import CM_FLOW_FUNCTIONS
    from divide.ui.flowfunctions import FunctionsWindow

    app = Divide(project, [project / "flows/generate_php_dto.yml"])
    async with app.run_test(size=(120, 34)) as pilot:
        await pilot.pause(0.3)
        app.run_command(CM_FLOW_FUNCTIONS)
        await waiting.wait(pilot, lambda: isinstance(app.active_window(), FunctionsWindow) and app.active_window().catalog,
                           "no Functions window", 300)
        win = app.active_window()
        node = next(n for n in win.fn_tree._tree_nodes.values()
                    if n.data is not None and (n.data.kind, n.data.module, n.data.name) == ("function", "render", "readme"))
        win.fn_tree.focus()
        win.fn_tree.move_cursor(node)
        await waiting.wait(pilot, lambda: app.focused is win.fn_tree and win.fn_tree.cursor_node is node, "not selected", 300)
        await pilot.press("ctrl+f9")
        await waiting.wait(pilot, lambda: isinstance(getattr(app.screen, "dialog", None), FunctionTestDialog), "no dialog", 300)
        app.screen.dialog.context_input.data = "{}"
        await pilot.press("alt+n")  # Renders
        await waiting.wait(pilot, lambda: isinstance(getattr(app.screen, "dialog", None), RendersDialog), "no renders dialog", 300)
        text = app.output_window().view.text
        assert "Renders (1), in the order they ran:" in text and "1. templates/readme.tpl · data: 4 key(s)" in text
        assert seen["request"].qualified == "render:readme"
        await pilot.press("enter")  # Trace the render
        await waiting.wait(pilot, lambda: any(isinstance(w, TraceWindow) and w.trace is not None for w in app.windows()),
                           "no trace", 400)
        trace = next(w for w in app.windows() if isinstance(w, TraceWindow))
        assert re.search(r"PackageInfo", trace.trace.result.output)

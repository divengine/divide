"""Runner Flows from divide, through the real Runner installed by Composer (examples/runner).

Each test copies examples/runner (its vendor/ with divengine/runner, installed by
``composer install --working-dir examples/runner``) into a folder of its own and
runs Flows with Runner's own bootstrap, as divide does: nothing of the SFM
runtime is imitated here. Without php or that installation, the tests skip.
"""

import asyncio
import json
import os
import shutil
import sys
import time
from pathlib import Path

import pytest

from turboframe import process as children
from divide.run.flow import (Runner, can_trace, check_context_file, check_context_text, find_runner, is_flow, read_saved,
                             remove_resume_traces, run_flow, trace_file, trace_files, version_tuple)
from divide.run.script import ScriptError
from waiting import wait

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "runner"
BOOTSTRAP = EXAMPLE / "vendor" / "divengine" / "runner" / "bin" / "run.php"
needs_runner = pytest.mark.skipif(not (shutil.which("php") and BOOTSTRAP.is_file()),
                                  reason="needs php and composer install --working-dir examples/runner")


@pytest.fixture
def project(tmp_path) -> Path:
    root = tmp_path / "runner"
    shutil.copytree(EXAMPLE, root, ignore=shutil.ignore_patterns("*.context.json", "*.state.json", ".div"))
    return root


def runner_of(root: Path) -> Runner:
    runner = find_runner(root)
    assert runner.usable, runner.problem
    return runner


def write(root: Path, name: str, text: str) -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def function(root: Path, name: str, body: str) -> None:
    write(root, f"functions/{name}.php", f"<?php\n\ndeclare(strict_types=1);\n\n{body}\n")


def php_children(pid: int) -> list[str]:
    found = []
    for entry in Path("/proc").iterdir():
        try:
            if entry.name.isdigit() and int((entry / "stat").read_text().rsplit(")", 1)[1].split()[1]) == pid:
                found.append((entry / "cmdline").read_bytes().split(b"\0")[0].decode())
        except (OSError, IndexError, ValueError):
            continue
    return [c for c in found if Path(c).name.startswith("php")]


# ------------------------------------------------------------------ recognising and finding
def test_a_flow_is_a_yaml_file_with_blocks():
    assert is_flow(Path("flows/a.yml"), "id: a\nblocks:\n  main:\n    steps: {}\n")
    assert is_flow(Path("a.yaml"), "# comment\nblocks:   # the Blocks\n")
    assert not is_flow(Path("a.yml"), "services:\n  blocks:\n")  # not at the root
    assert not is_flow(Path("a.json"), "blocks:\n")
    assert not is_flow(None, "blocks:\n")
    assert version_tuple("v0.2.0") == (0, 2, 0) and version_tuple("0.10.3") == (0, 10, 3)
    assert version_tuple("0.3.x-dev") == (0, 3, 0) and version_tuple("dev-main") is None


def test_runner_missing_or_too_old(tmp_path):
    missing = find_runner(tmp_path)
    assert not missing.usable and "composer require divengine/runner" in missing.problem
    old = tmp_path / "old"
    write(old, "vendor/divengine/runner/bin/run.php", "<?php\n")
    write(old, "vendor/composer/installed.json", json.dumps({"packages": [{"name": "divengine/runner", "version": "v0.1.4"}]}))
    found = find_runner(old)
    assert not found.usable and "0.1.4" in found.problem and "0.2.0" in found.problem
    custom = tmp_path / "custom"  # composer.json's config.vendor-dir
    write(custom, "composer.json", '{"config": {"vendor-dir": "lib/vendor"}}')
    write(custom, "lib/vendor/divengine/runner/bin/run.php", "<?php\n")
    write(custom, "lib/vendor/composer/installed.json", json.dumps({"packages": [{"name": "divengine/runner", "version": "v0.2.3"}]}))
    found = find_runner(custom)
    assert found.usable and found.version == "v0.2.3" and found.bootstrap == custom / "lib/vendor/divengine/runner/bin/run.php"


@needs_runner
def test_the_example_project_has_runner_installed():
    runner = find_runner(EXAMPLE)
    assert runner.usable and version_tuple(runner.version) >= (0, 2, 0)


def test_contexts_are_checked(tmp_path):
    assert check_context_text('{"a": 1}') is None
    assert "JSON object" in check_context_text("[1, 2]")
    assert "not JSON" in check_context_text("{a: 1}")
    assert "no such file" in check_context_file(tmp_path / "none.json")
    assert "not JSON" in check_context_file(write(tmp_path, "bad.json", "{"))
    assert check_context_file(write(tmp_path, "ok.json", "{}")) is None
    assert read_saved(tmp_path / "none.json").exists is False
    assert read_saved(write(tmp_path, "list.json", "[1]")).problem
    broken = read_saved(write(tmp_path, "p.json", '{"_runner_state": "paused"}'))
    assert not broken.resumable and "_flow_state" in broken.problem


# ------------------------------------------------------------------ running
@needs_runner
async def test_a_basic_flow_runs(project):
    run = await run_flow(runner_of(project), project / "flows/hello.yml", cwd=project,
                         context_text='{"name": "Rafa"}', functions=project / "functions")
    assert (run.state, run.exit_code) == ("done", 0)
    assert run.context["greet"] == "Hello Rafa" and run.context["greeted"] is True
    assert run.saved_to is None and run.logs and "Processed successfully" in run.result
    assert run.stdout.lstrip().startswith("{")  # --json: the context on stdout, alone


@needs_runner
async def test_pause_and_resume_across_processes_through_nested_calls(project):
    runner, flow, state = runner_of(project), project / "flows/order.yml", project / "order.state.json"
    first = await run_flow(runner, flow, cwd=project, context=project / "order.json", functions=project / "functions",
                           save_to=state)
    assert (first.state, first.exit_code, first.saved_to) == ("paused", 3, state)
    saved = json.loads(state.read_text(encoding="utf-8"))
    assert saved["_flow_state"] == {"block": "approval", "step_index": 1}  # main -> review -> approval.ask
    assert saved["_flow_stack"] == [{"block": "main", "step_index": 2}, {"block": "review", "step_index": 2}]
    assert saved["trail"] == ["total", "check"]
    info = read_saved(state)
    assert info.resumable and (info.block, info.step, info.calls) == ("approval", "ask", 2)
    second = await run_flow(runner, flow, cwd=project, context=state, save_to=state, resumed=True)  # a new PHP process
    assert (second.state, second.exit_code) == ("done", 0)
    assert second.context["trail"] == ["total", "check", "record", "receipt"]  # nothing ran twice
    assert second.context["receipt"] == "Total: 25.00 (approved)" and second.context["review_done"] is True
    assert second.context["_flow_stack"] == [] and not second.context["_flow_state"]
    assert read_saved(state).state == "done" and not read_saved(state).resumable



@needs_runner
async def test_a_run_and_its_resume_leave_traces_and_the_context_before_each_step(project):
    from divide.run import functest as ft
    runner, flow = runner_of(project), project / "flows/order.yml"
    assert can_trace(runner)
    save = project / ".div/runner/flows/order.yml.context.json"
    save.parent.mkdir(parents=True)
    first = await run_flow(runner, flow, cwd=project, context=project / "order.json", functions=project / "functions",
                           save_to=save, trace_to=trace_file(save))
    assert first.state == "paused" and first.traced_to == project / ".div/runner/flows/order.yml.trace.json"
    second = await run_flow(runner, flow, cwd=project, context=save, save_to=save, trace_to=trace_file(save, 2), resumed=True)
    assert second.state == "done" and second.traced_to.name == "order.yml.trace-2.json"
    assert trace_files(save) == [first.traced_to, second.traced_to]

    run = ft.read_run_trace(second.traced_to)  # either trace: the run's and its resume's, in order
    assert run.paths == [first.traced_to, second.traced_to] and not run.simulated and not run.truncated
    assert [(s.block, s.step, s.function, s.segment) for s in run.steps] == [
        ("main", "total", "compute_total", 1), ("review", "check", "mark_reviewed", 1),
        ("approval", "record", "record_approval", 2), ("main", "receipt", "format_receipt", 2)]
    assert run.matching("\\Format_Receipt") == 3 and run.matching("nowhere") == 0

    before = ft.context_before(run, run.steps[0])
    assert before.context == json.loads((project / "order.json").read_text(encoding="utf-8"))
    receipt = ft.context_before(run, run.steps[3])
    assert receipt.context["trail"] == ["total", "check", "record"] and receipt.context["approved"] is True
    assert "receipt" not in receipt.context and not any(k.startswith("_") for k in receipt.context)
    assert not receipt.approximate and receipt.markers == []
    text = ft.from_trace_text(receipt, project)
    assert text.startswith("The context before Step main.receipt (format_receipt), rebuilt from the trace "
                           ".div/runner/flows/order.yml.trace-2.json of a run: ")

    again = await run_flow(runner, flow, cwd=project, context=project / "order.json", functions=project / "functions",
                           save_to=save, trace_to=trace_file(save))
    assert again.traced_to is not None
    remove_resume_traces(save, project)  # a new run: the last run's resume traces go, its own stays
    assert trace_files(save) == [first.traced_to] and len(ft.read_run_trace(first.traced_to).steps) == 2

@needs_runner
async def test_module_qualified_functions(project):
    run = await run_flow(runner_of(project), project / "flows/invoice.yml", cwd=project, context=project / "order.json",
                         functions=project / "functions")
    assert run.state == "done"
    assert (run.context["lines"], run.context["shipping"], run.context["sum"]) == (25.0, 5.0, 30.0)  # billing:total, shipping:total


@needs_runner
async def test_relative_paths_are_the_projects(project):
    """Runner resolves relative paths from where it runs: the project, as divide runs it."""
    write(project, "ctx.json", '{"_root_folder": "functions", "name": "Ana"}')
    run = await run_flow(runner_of(project), project / "flows/hello.yml", cwd=project, context=project / "ctx.json")
    assert run.state == "done" and run.context["greet"] == "Hello Ana"


@needs_runner
async def test_invalid_yaml_context_and_execution_errors(project):
    runner = runner_of(project)
    write(project, "flows/broken.yml", "blocks:\n  main:\n    steps:\n      - activity: greet\n")  # a list: rejected
    broken = await run_flow(runner, project / "flows/broken.yml", cwd=project, functions=project / "functions")
    assert broken.state == "error" and broken.diagnostics
    bad = await run_flow(runner, project / "flows/hello.yml", cwd=project, context_text="[1]")
    assert bad.state == "invocation" and bad.exit_code == 2 and "JSON object" in bad.diagnostics[0] and bad.context is None
    missing = await run_flow(runner, project / "flows/hello.yml", cwd=project, context=project / "none.json")
    assert missing.state == "invocation" and "not found" in missing.diagnostics[0]
    function(project, "explode", 'return function (array &$context): void { throw new RuntimeException("no stock"); };')
    write(project, "flows/fail.yml", "blocks:\n  main:\n    steps:\n      a:\n        activity: explode\n")
    failed = await run_flow(runner, project / "flows/fail.yml", cwd=project, functions=project / "functions",
                            save_to=project / "fail.json")
    assert (failed.state, failed.exit_code) == ("error", 1)
    assert "no stock" in json.dumps(failed.context) and "no stock" in " ".join(failed.diagnostics)
    assert failed.saved_to == project / "fail.json" and read_saved(project / "fail.json").state == "error"


@needs_runner
async def test_a_context_that_cannot_be_saved_or_a_dying_php(project):
    runner = runner_of(project)
    state = write(project, "keep.json", '{"before": true}')
    function(project, "closure", 'return function (array &$context): void { $context["cb"] = fn () => 1; };')
    write(project, "flows/closure.yml", "blocks:\n  main:\n    steps:\n      a:\n        activity: closure\n")
    run = await run_flow(runner, project / "flows/closure.yml", cwd=project, functions=project / "functions", save_to=state)
    assert run.state == "unsaved" and run.saved_to is None and "Closure" in run.diagnostics[0]
    assert json.loads(state.read_text()) == {"before": True}  # the saved context is as it was
    function(project, "quit", 'return function (array &$context): void { exit(5); };')
    write(project, "flows/quit.yml", "blocks:\n  main:\n    steps:\n      a:\n        activity: quit\n")
    run = await run_flow(runner, project / "flows/quit.yml", cwd=project, functions=project / "functions", save_to=state)
    assert (run.state, run.exit_code) == ("crashed", 5) and json.loads(state.read_text()) == {"before": True}


def test_without_php(project, monkeypatch, tmp_path):
    empty = tmp_path / "bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    with pytest.raises(ScriptError, match="php not found"):
        asyncio.run(run_flow(Runner(project / "vendor/divengine/runner/bin/run.php", "v0.2.0"),
                             project / "flows/hello.yml", cwd=project))


def slow_project(project: Path) -> Path:
    """A Flow that pauses, then sleeps when resumed (long enough to be stopped)."""
    function(project, "nap", 'return function (array &$context): string { sleep(20); return "woke"; };')
    write(project, "flows/slow.yml", "blocks:\n  main:\n    steps:\n      first:\n        context:\n"
                                     "          started: true\n        pause: true\n      nap:\n        activity: nap\n")
    return project / "flows/slow.yml"


@needs_runner
async def test_a_stopped_run_keeps_the_checkpoint_and_leaves_no_php(project):
    runner, flow, state = runner_of(project), slow_project(project), project / "slow.json"
    paused = await run_flow(runner, flow, cwd=project, functions=project / "functions", save_to=state)
    assert paused.state == "paused"
    checkpoint = state.read_bytes()
    task = asyncio.ensure_future(run_flow(runner, flow, cwd=project, context=state, save_to=state, resumed=True))
    linux = sys.platform.startswith("linux")
    for _ in range(100):
        await asyncio.sleep(0.05)
        if not linux or php_children(os.getpid()):
            break
    await asyncio.sleep(0.5)
    started = time.monotonic()
    task.cancel()
    run = await task
    assert run.state == "cancelled" and run.saved_to is None and time.monotonic() - started < 5
    assert state.read_bytes() == checkpoint  # the paused checkpoint is untouched: it can still be resumed
    assert read_saved(state).resumable
    assert not list(project.glob(".slow.json.*"))
    if linux:
        assert php_children(os.getpid()) == []
    assert children.running() == []


# ------------------------------------------------------------------ the IDE
def test_checkpoints_are_one_per_flow_under_div_runner(tmp_path):
    from divide.run.flow import default_checkpoint, is_managed, prepare_checkpoint

    project = tmp_path / "p"
    yml, yaml = default_checkpoint(project / "flows/order.yml", project), default_checkpoint(project / "flows/order.yaml", project)
    assert yml == project / ".div/runner/flows/order.yml.context.json" and yml != yaml
    assert default_checkpoint(project / "order.yml", project) != yml
    a, b = default_checkpoint(tmp_path / "a/x.yml", project), default_checkpoint(tmp_path / "b/x.yml", project)
    assert a != b and is_managed(a, project) and is_managed(yml, project)
    assert not is_managed(project / "flows/order.context.json", project)
    prepare_checkpoint(yml, project)
    assert yml.parent.is_dir() and (project / ".div/runner/.gitignore").read_text(encoding="utf-8").endswith("*\n")
    other = project / "mine/state.json"
    prepare_checkpoint(other, project)
    assert not other.parent.exists()  # the user's own folders are theirs


def dialog_of(app, kind):
    return getattr(app.screen, "dialog", None) if isinstance(getattr(app.screen, "dialog", None), kind) else None


@needs_runner
async def test_run_pause_resume_in_the_ide(project):
    from divide import config
    from divide.app import Divide
    from divide.ui.dialogs import MessageBox
    from divide.ui.flow import FlowDialog

    flow = project / "flows/order.yml"
    app = Divide(project, [flow])
    async with app.run_test(size=(120, 36)) as pilot:
        await pilot.pause(0.3)
        await pilot.press("ctrl+f9")  # on a Flow: the Run Flow dialog
        await wait(pilot, lambda: dialog_of(app, FlowDialog), "no Run Flow dialog")
        dialog = dialog_of(app, FlowDialog)
        assert dialog.save_input.data == ".div/runner/flows/order.yml.context.json" and dialog.resume_button.disabled
        dialog.context_input.data = "order.json"
        dialog.root_input.data = "functions"
        await pilot.press("enter")  # Run
        output = lambda: app.output_window().view.text if app.output_window() else ""  # noqa: E731
        await wait(pilot, lambda: "State: paused at approval.ask" in output(), "the run did not pause")
        assert "Context saved to .div/runner/flows/order.yml.context.json" in output() and '"trail"' in output()
        saved = project / ".div/runner/flows/order.yml.context.json"
        assert read_saved(saved).resumable
        assert (project / ".div/runner/.gitignore").read_text(encoding="utf-8").splitlines()[-1] == "*"  # out of Git
        trace = project / ".div/runner/flows/order.yml.trace.json"  # the run's trace, beside its context
        assert trace.is_file() and "Trace of the run in .div/runner/flows/order.yml.trace.json" in output()
        assert config.load()["flows"][str(flow)] == {"context": "order.json", "root": "functions", "save": ".div/runner/flows/order.yml.context.json",
                                                     "output": "", "approved": ""}
        await pilot.press("escape")
        app.raise_window(app.window_for(flow))
        await pilot.pause(0.2)

        await pilot.press("ctrl+f9")  # Run again while a paused run is saved: asked, never silent
        await wait(pilot, lambda: dialog_of(app, FlowDialog), "no Run Flow dialog")
        dialog = dialog_of(app, FlowDialog)
        await wait(pilot, lambda: not dialog.resume_button.disabled, "Resume stays disabled")  # once the dialog has read the file
        assert dialog.resume_button.is_default and "Paused at approval.ask" in str(dialog.saved_line.render())
        await pilot.press("alt+r")
        await wait(pilot, lambda: dialog_of(app, MessageBox), "starting over was not asked")
        checkpoint = saved.read_bytes()
        await pilot.press("n")
        await pilot.pause(0.3)
        assert saved.read_bytes() == checkpoint

        app.raise_window(app.window_for(flow))
        await pilot.press("ctrl+f9")
        await wait(pilot, lambda: dialog_of(app, FlowDialog), "no Run Flow dialog")
        await pilot.press("enter")  # Resume, the default now
        await wait(pilot, lambda: "State: resumed, done" in output(), "the run did not resume")
        report = output()
        assert '"total",\n    "check",\n    "record",\n    "receipt"' in report and "Total: 25.00 (approved)" in report
        assert trace_files(saved) == [trace, trace.with_name("order.yml.trace-2.json")]  # and the resume's
        await pilot.press("escape")
        app.raise_window(app.window_for(flow))
        await pilot.pause(0.2)

        await pilot.press("ctrl+f9")  # a finished run in divide's checkpoint: Run replaces it, unasked
        await wait(pilot, lambda: dialog_of(app, FlowDialog), "no Run Flow dialog")
        assert "Run replaces it" in str(dialog_of(app, FlowDialog).saved_line.render())
        await pilot.press("alt+r")
        await wait(pilot, lambda: "State: paused at approval.ask" in output() or dialog_of(app, MessageBox), "the run did not start")
        assert dialog_of(app, MessageBox) is None and read_saved(saved).resumable
        assert trace_files(saved) == [trace]  # a new run: the last one's resume trace went
        await pilot.press("escape")


@needs_runner
async def test_ctrl_f9_in_the_output_of_a_run_runs_its_flow_again(project):
    """A run leaves the focus on its Output; Ctrl+F9 there runs the same Flow again, as from its own window,
    even once its code window is closed (#379). The Output of something else is not the Flow's."""
    from divide.app import Divide
    from divide.ui.flow import FlowDialog
    from divide.ui.windows import OutputWindow

    flow = project / "flows/order.yml"
    app = Divide(project, [flow])
    async with app.run_test(size=(120, 36)) as pilot:
        await pilot.pause(0.3)
        await pilot.press("ctrl+f9")
        await wait(pilot, lambda: dialog_of(app, FlowDialog), "no Run Flow dialog")
        dialog = dialog_of(app, FlowDialog)
        dialog.context_input.data = "order.json"
        dialog.root_input.data = "functions"
        await pilot.press("enter")  # Run
        output = lambda: app.output_window().view.text if app.output_window() else ""  # noqa: E731
        await wait(pilot, lambda: "State: paused at approval.ask" in output(), "the run did not pause")
        await wait(pilot, lambda: isinstance(app.active_window(), OutputWindow) and not app.dialog_open(),
                   "the Output is not the active window after the run")

        await pilot.press("ctrl+f9")  # in the Output: the same Flow's Run Flow dialog, with what it was run with
        await wait(pilot, lambda: dialog_of(app, FlowDialog), "Ctrl+F9 in the Output opened no Run Flow dialog")
        again = dialog_of(app, FlowDialog)
        await wait(pilot, lambda: not again.resume_button.disabled, "Resume stays disabled")  # once the dialog has read the file
        assert again.context_input.data == "order.json"
        await pilot.press("escape")
        await wait(pilot, lambda: not app.dialog_open(), "the dialog did not close")

        code = app.window_for(flow.resolve()) or app.window_for(flow)
        assert await app.close_window(code)  # the code window closed: Ctrl+F9 in the Output opens it again to run it
        await wait(pilot, lambda: app.window_for(flow.resolve()) is None and app.window_for(flow) is None, "the code window did not close")
        app.raise_window(app.output_window())
        await wait(pilot, lambda: isinstance(app.active_window(), OutputWindow), "the Output is not active")
        await pilot.press("ctrl+f9")
        await wait(pilot, lambda: dialog_of(app, FlowDialog), "Ctrl+F9 in the Output of a closed Flow opened no dialog")
        assert app.window_for(flow.resolve()) is not None or app.window_for(flow) is not None
        await pilot.press("escape")
        await wait(pilot, lambda: not app.dialog_open(), "the dialog did not close")

        app.output_window().show(project / "functions" / "nothing.tpl", "", "")  # the Output of another file
        app.raise_window(app.output_window())
        await wait(pilot, lambda: isinstance(app.active_window(), OutputWindow), "the Output is not active")
        assert app.output_flow() is None and not app.wants_flow()


GENERATE = """<?php

declare(strict_types=1);

return function (array &$context): string {
    $dir = getcwd() . '/build';
    file_put_contents("$dir/page.txt", "title\\nsecond version\\n");
    unlink("$dir/old.txt");
    @mkdir("$dir/sub");
    file_put_contents("$dir/sub/new.txt", "new\\n");
    return 'written';
};
"""


@needs_runner
async def test_a_run_shows_what_it_changed_in_the_output_folder(project):
    """H2: the output folder (.div/outputs.json's, or the dialog's) is looked at before and after the run; the
    Output lists what was added, changed and deleted there, and Shift+F5 shows how, in the Git viewer's diff
    window, with no Git. divide writes nothing there itself."""
    from divide import config
    from divide.app import Divide
    from divide.ui.flow import FlowDialog, OutputDiffWindow
    from divide.ui.progress import ProgressScreen

    function(project, "generate", GENERATE.split("declare(strict_types=1);\n\n", 1)[1])
    flow = write(project, "flows/gen.yml", "id: gen\nblocks:\n  main:\n    steps:\n      generate:\n        activity: generate\n")
    write(project, "build/page.txt", "title\nfirst version\n")
    write(project, "build/old.txt", "old\n")
    write(project, "build/same.txt", "same\n")
    write(project, ".div/outputs.json", '{"folder": "build"}')
    app = Divide(project, [flow])
    async with app.run_test(size=(120, 36)) as pilot:
        await pilot.pause(0.3)
        await pilot.press("shift+f5")  # nothing compared yet: said so, nothing opens
        await pilot.pause(0.2)
        assert not any(isinstance(w, OutputDiffWindow) for w in app.windows())

        await pilot.press("ctrl+f9")
        await wait(pilot, lambda: dialog_of(app, FlowDialog), "no Run Flow dialog")
        dialog = dialog_of(app, FlowDialog)
        assert dialog.default_output == "build" and dialog.output_folder_text() == "build"
        dialog.root_input.data = "functions"
        dialog.output_input.data = ".."  # outside the project: refused, the dialog stays
        await pilot.press("enter")
        await pilot.pause(0.3)
        assert dialog_of(app, FlowDialog) is dialog and (project / "build/old.txt").exists()
        dialog.output_input.data = ""  # the project's
        await pilot.press("enter")
        output = lambda: app.output_window().view.text if app.output_window() else ""  # noqa: E731
        await wait(pilot, lambda: "State: done" in output(), "the run did not end")
        report = output()
        assert "── output folder build ──" in report
        assert "1 new, 1 changed, 1 deleted, 1 unchanged" in report
        assert "+ build/sub/new.txt" in report and "M build/page.txt" in report and "- build/old.txt" in report
        assert config.load()["flows"][str(flow)]["output"] == ""

        # the run's progress box closes on a timer, after the Output is shown; until then any key only closes it
        await wait(pilot, lambda: not isinstance(app.screen, ProgressScreen), "the progress box stayed open")
        await pilot.press("shift+f5")
        await wait(pilot, lambda: isinstance(app.active_window(), OutputDiffWindow), "Shift+F5 opened no diff window")
        rows = "\n".join(app.active_window().view.rows_text())
        assert "build/page.txt" in rows and "second version" in rows and "first version" in rows
        assert "build/sub/new.txt" in rows and "build/old.txt" in rows
        # nothing in the folder was touched by divide: it is as the Flow left it
        assert sorted(p.relative_to(project / "build").as_posix() for p in (project / "build").rglob("*") if p.is_file()) == [
            "page.txt", "same.txt", "sub/new.txt"]

        app.raise_window(app.window_for(flow.resolve()) or app.window_for(flow))
        await pilot.pause(0.2)
        await pilot.press("ctrl+f9")  # again: the same files written, nothing changed
        await wait(pilot, lambda: dialog_of(app, FlowDialog), "no Run Flow dialog")
        write(project, "build/old.txt", "old\n")  # the Flow deletes it again
        await pilot.press("enter")
        await wait(pilot, lambda: "1 deleted, 3 unchanged" in output(), "the second run was not compared")
        windows = [w for w in app.windows() if isinstance(w, OutputDiffWindow)]
        assert len(windows) == 1


@needs_runner
async def test_a_run_compared_with_the_approved_output_and_accepted(project):
    """H3: after a run the output folder is compared with the approved one (.div/outputs.json's "approved", or
    the dialog's); Run > Approved differences shows how they differ, and Run > Accept output as approved,
    after a yes, makes the approved folder what the run wrote. Nothing is written there without it."""
    from divide import config
    from divide.app import CM_ACCEPT_OUTPUT, CM_APPROVED_DIFF, Divide
    from divide.ui.dialogs import MessageBox
    from divide.ui.flow import ApprovedDiffWindow, FlowDialog, OutputDiffWindow
    from divide.ui.progress import ProgressScreen

    function(project, "generate", GENERATE.split("declare(strict_types=1);\n\n", 1)[1])
    flow = write(project, "flows/gen.yml", "id: gen\nblocks:\n  main:\n    steps:\n      generate:\n        activity: generate\n")
    write(project, "build/page.txt", "title\nfirst version\n")
    write(project, "build/old.txt", "old\n")
    write(project, "approved/page.txt", "title\nfirst version\n")
    write(project, "approved/old.txt", "old\n")
    write(project, ".div/outputs.json", '{"folder": "build", "approved": "approved"}')
    approved = lambda: sorted(p.relative_to(project / "approved").as_posix()  # noqa: E731
                              for p in (project / "approved").rglob("*") if p.is_file())
    app = Divide(project, [flow])
    async with app.run_test(size=(120, 36)) as pilot:
        await pilot.pause(0.3)
        app.run_command(CM_APPROVED_DIFF)  # nothing compared yet: said so, nothing opens
        await pilot.pause(0.2)
        assert not any(isinstance(w, ApprovedDiffWindow) for w in app.windows())

        await pilot.press("ctrl+f9")
        await wait(pilot, lambda: dialog_of(app, FlowDialog), "no Run Flow dialog")
        dialog = dialog_of(app, FlowDialog)
        assert dialog.default_approved == "approved" and dialog.approved_folder_text() == "approved"
        dialog.root_input.data = "functions"
        dialog.approved_input.data = "build/approved"  # inside the output folder: refused, the dialog stays
        await pilot.press("enter")
        await pilot.pause(0.3)
        assert dialog_of(app, FlowDialog) is dialog and (project / "build/old.txt").exists()
        dialog.approved_input.data = ""  # the project's
        await pilot.press("enter")
        output = lambda: app.output_window().view.text if app.output_window() else ""  # noqa: E731
        await wait(pilot, lambda: "State: done" in output(), "the run did not end")
        report = output()
        assert "── approved output approved ──" in report
        assert "1 not approved yet, 1 differ, 1 missing, 0 as approved" in report
        assert "+ build/sub/new.txt" in report and "M build/page.txt" in report and "- build/old.txt" in report
        assert config.load()["flows"][str(flow)]["approved"] == ""
        assert approved() == ["old.txt", "page.txt"]  # untouched by the run's comparison
        await wait(pilot, lambda: not isinstance(app.screen, ProgressScreen), "the progress box stayed open")

        app.run_command(CM_APPROVED_DIFF)
        await wait(pilot, lambda: isinstance(app.active_window(), ApprovedDiffWindow), "no approved differences window")
        rows = "\n".join(app.active_window().view.rows_text())
        assert "build/page.txt" in rows and "second version" in rows and "first version" in rows
        assert not any(type(w) is OutputDiffWindow for w in app.windows())  # its own window, not Output changes'

        app.run_command(CM_ACCEPT_OUTPUT)
        await wait(pilot, lambda: dialog_of(app, MessageBox), "accepting was not asked")
        assert "2 file(s) will be written there and 1 deleted" in str(dialog_of(app, MessageBox).query_one("Static").render())
        await pilot.press("n")  # no: nothing written
        await pilot.pause(0.3)
        assert approved() == ["old.txt", "page.txt"]
        app.run_command(CM_ACCEPT_OUTPUT)
        await wait(pilot, lambda: dialog_of(app, MessageBox), "accepting was not asked")
        await pilot.press("y")
        await wait(pilot, lambda: approved() == ["page.txt", "sub/new.txt"], "the output was not accepted")
        assert (project / "approved/page.txt").read_text(encoding="utf-8") == "title\nsecond version\n"
        await pilot.pause(0.2)
        assert app.approval is not None and not app.approval.changes.any

        app.raise_window(app.window_for(flow.resolve()) or app.window_for(flow))
        await pilot.pause(0.2)
        write(project, "build/old.txt", "old\n")  # the Flow deletes it again
        await pilot.press("ctrl+f9")
        await wait(pilot, lambda: dialog_of(app, FlowDialog), "no Run Flow dialog")
        await pilot.press("enter")
        await wait(pilot, lambda: "The output is the approved output (2 file(s))." in output(), "the second run was not compared")


STAMP = """return function (array &$context): string {
    $dir = getcwd() . '/build';
    file_put_contents("$dir/page.txt", "title\\n");
    if (WRITE_STAMP) { file_put_contents("$dir/stamp.txt", uniqid('', true)); }
    if (ESCAPE && @file_put_contents(getcwd() . '/escape.txt', 'x') === false) {
        throw new RuntimeException('escape.txt could not be written');
    }
    return 'written';
};"""


def stamp_function(project: Path, stamp: bool, escape: bool = False) -> None:
    body = f"const WRITE_STAMP = {'true' if stamp else 'false'};\nconst ESCAPE = {'true' if escape else 'false'};\n\n{STAMP}"
    function(project, "stamp", body)


@needs_runner
async def test_generate_twice_in_bubblewrap_and_compare(project):
    """F3b: Run > Generate twice and compare runs the Flow two times in bubblewrap, each run's output folder
    bound to a temporary folder; the Output compares the two outputs, a window shows how they differ, and the
    project's output folder, its checkpoint and its files are left as they were."""
    from test_sandbox import usable
    if not usable():
        pytest.skip("needs bubblewrap (Linux, user namespaces)")
    from divide.app import CM_GENERATE_TWICE, Divide
    from divide.ui.flow import FlowDialog, TwiceDiffWindow
    from divide.ui.progress import ProgressScreen

    stamp_function(project, stamp=True)
    flow = write(project, "flows/gen.yml", "id: gen\nblocks:\n  main:\n    steps:\n      stamp:\n        activity: stamp\n")
    write(project, "build/mine.txt", "the project's own\n")
    files = lambda: sorted(p.relative_to(project).as_posix() for p in project.rglob("*")  # noqa: E731
                           if p.is_file() and "vendor" not in p.parts and ".div" not in p.parts)
    before = files()
    app = Divide(project, [flow])
    async with app.run_test(size=(120, 36)) as pilot:
        await pilot.pause(0.3)
        output = lambda: app.output_window().view.text if app.output_window() else ""  # noqa: E731

        app.run_command(CM_GENERATE_TWICE)
        await wait(pilot, lambda: dialog_of(app, FlowDialog), "no Generate Twice dialog")
        dialog = dialog_of(app, FlowDialog)
        assert dialog.twice and dialog.resume_button.disabled
        dialog.root_input.data = "functions"
        await pilot.press("enter")  # no output folder: refused, the dialog stays
        await pilot.pause(0.3)
        assert dialog_of(app, FlowDialog) is dialog
        dialog.output_input.data = "missing"  # one that does not exist: refused too
        await pilot.press("enter")
        await pilot.pause(0.3)
        assert dialog_of(app, FlowDialog) is dialog
        dialog.output_input.data = "build"
        await pilot.press("enter")
        await wait(pilot, lambda: "State: generated twice" in output(), "the two runs did not end", tries=800)
        report = output()
        assert "State: generated twice (done / done)" in report and "Sandbox: bubblewrap" in report
        assert "Each run started from an empty output folder" in report
        assert "0 only in the second run, 1 differ, 0 only in the first, 1 the same" in report
        assert "M build/stamp.txt" in report
        await wait(pilot, lambda: isinstance(app.active_window(), TwiceDiffWindow), "no differences window")
        assert "build/stamp.txt" in "\n".join(app.active_window().view.rows_text())
        assert files() == before  # nothing written in the project, its output folder included
        assert not (project / ".div" / "runner").exists()  # nothing saved
        await wait(pilot, lambda: not isinstance(app.screen, ProgressScreen), "the progress box stayed open")

        stamp_function(project, stamp=False)  # the same each time
        app.raise_window(app.output_window())  # from the Output of the last run, as Ctrl+F9
        app.run_command(CM_GENERATE_TWICE)
        await wait(pilot, lambda: dialog_of(app, FlowDialog), "no Generate Twice dialog")
        await pilot.press("enter")
        await wait(pilot, lambda: "Both runs wrote the same output (1 file(s))." in output(), "not the same output", tries=800)
        assert "not proof that it is right" in output()
        await wait(pilot, lambda: not isinstance(app.screen, ProgressScreen), "the progress box stayed open")

        stamp_function(project, stamp=False, escape=True)  # writes outside its output folder: fails there
        app.run_command(CM_GENERATE_TWICE)
        await wait(pilot, lambda: dialog_of(app, FlowDialog), "no Generate Twice dialog")
        await pilot.press("enter")
        await wait(pilot, lambda: "In the sandbox the project is read-only" in output(), "the failure was not explained",
                   tries=800)
        assert "State: generated twice (error / error)" in output() and "── first run: error ──" in output()
        assert not (project / "escape.txt").exists()
        await wait(pilot, lambda: not isinstance(app.screen, ProgressScreen), "the progress box stayed open")
    assert children.running() == []


@needs_runner
async def test_resume_needs_a_paused_context(project):
    from divide.app import Divide
    from divide.ui.dialogs import MessageBox
    from divide.ui.flow import FlowDialog

    flow = project / "flows/order.yml"
    app = Divide(project, [flow])
    async with app.run_test(size=(120, 36)) as pilot:
        await pilot.pause(0.3)
        await pilot.press("ctrl+f9")
        await wait(pilot, lambda: dialog_of(app, FlowDialog), "no Run Flow dialog")
        dialog = dialog_of(app, FlowDialog)
        await wait(pilot, lambda: "Nothing saved yet" in str(dialog.saved_line.render()), "the dialog has not read the file")
        assert dialog.resume_button.disabled
        assert not dialog._check("resume")  # a missing context is not a reason to start over
        assert not (project / ".div").exists()  # nothing made before a run
        write(project, "flows/order.context.json", '{"_runner_state": "done", "_flow_state": []}')
        dialog.save_input.data = "flows/order.context.json"  # a file the user chose, finished
        dialog.show_saved()
        assert dialog.resume_button.disabled and "asks before replacing a file of yours" in str(dialog.saved_line.render())
        await pilot.press("alt+r")
        await wait(pilot, lambda: dialog_of(app, MessageBox), "replacing a file of the user's was not asked")
        await pilot.press("n")
        await pilot.pause(0.3)
    assert (project / "flows/order.context.json").read_text(encoding="utf-8") == '{"_runner_state": "done", "_flow_state": []}'
    assert not (project / ".div").exists()


@needs_runner
async def test_esc_stops_a_run_in_the_ide(project):
    from divide.app import Divide
    from divide.ui.flow import FlowDialog
    from divide.ui.progress import ProgressScreen

    flow = slow_project(project)
    state = project / ".div/runner/flows/slow.yml.context.json"
    state.parent.mkdir(parents=True)
    assert (await run_flow(runner_of(project), flow, cwd=project, functions=project / "functions", save_to=state)).state == "paused"
    checkpoint = state.read_bytes()
    app = Divide(project, [flow])
    async with app.run_test(size=(120, 36)) as pilot:
        await pilot.pause(0.3)
        await pilot.press("ctrl+f9")
        await wait(pilot, lambda: dialog_of(app, FlowDialog), "no Run Flow dialog")
        await pilot.press("enter")  # Resume: it sleeps
        await wait(pilot, lambda: isinstance(app.screen, ProgressScreen), "no progress box")
        await pilot.pause(1.0)
        await pilot.press("escape")  # stop PHP
        await wait(pilot, lambda: app.output_window() is not None and "State: stopped" in app.output_window().view.text,
                   "the run was not stopped")
        assert "slow.yml.context.json is as it was" in app.output_window().view.text
    assert state.read_bytes() == checkpoint and children.running() == []


async def test_without_runner_the_ide_says_how_to_install_it(tmp_path):
    from divide.app import Divide
    from divide.ui.dialogs import MessageBox

    if not shutil.which("php"):
        pytest.skip("needs php")
    flow = write(tmp_path, "flows/a.yml", "blocks:\n  main:\n    steps:\n      a:\n        context:\n          x: 1\n")
    app = Divide(tmp_path, [flow])
    async with app.run_test(size=(120, 36)) as pilot:
        await pilot.pause(0.3)
        await pilot.press("ctrl+f9")
        await wait(pilot, lambda: dialog_of(app, MessageBox), "nothing said")
        assert "composer require divengine/runner" in dialog_of(app, MessageBox)._text


async def test_ctrl_f9_on_other_yaml_is_not_a_flow(tmp_path):
    from divide.app import Divide

    other = write(tmp_path, "config.yml", "services:\n  web: {}\n")
    app = Divide(tmp_path, [other])
    async with app.run_test(size=(120, 36)) as pilot:
        await pilot.pause(0.3)
        assert not app.wants_flow()
        script = write(tmp_path, "a.php", "<?php echo 1;")
        await app.open_file(script)
        await pilot.pause(0.3)
        assert app.wants_run() and not app.wants_flow()  # Ctrl+F9 on PHP runs the script, as before

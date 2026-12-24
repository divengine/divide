"""Run > Run (Ctrl+F9) on a Runner Flow: run it, pause, resume, through Runner's own command line.

``FlowMixin`` is part of the app. On a YAML Flow (a ``blocks`` root), Ctrl+F9
opens the Run Flow dialog: the initial context (a JSON file, or JSON typed
there), the function root (``--root``) and the file the context is saved to
(``--save-context``, by default one per Flow under the project's ``.div/runner/``,
kept out of Git), remembered per Flow. **Run** starts the Flow, **Resume**
continues the paused run saved in that file. The run goes on in a progress
box (Esc stops PHP); the Output window shows how it ended (done, paused,
error, not saved, stopped), Runner's log, the resulting context and what
the Flow printed; Runner's diagnostics and PHP's errors go to Messages.

An output folder (the dialog's, else ``.div/outputs.json``'s) is looked at
before and after the run (:mod:`divide.run.outputs`): the Output lists the
files the run added, changed and deleted there, and Run > Output changes
(Shift+F5) shows how, in the Git viewer's diff window. Git is not needed,
and nothing in the folder is written, reverted or deleted.

What divide decides, and nothing more: which file is run, with which
context, saved where; that a paused run is never restarted, nor its saved
context replaced, without the user saying so; that a stopped run leaves
the saved context as it was. Runner runs the Flow (:mod:`divide.run.flow`).
"""

from __future__ import annotations

from divide.i18n import _

import asyncio
import json
import shutil
import tempfile
from pathlib import Path

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Static
from textual_vision.button import Button
from textual_vision.constants import Command
from textual_vision.input_line import InputLine
from textual_vision.label import Label

from divide import config, themes
from divide.run import outputs, sandbox
from divide.run.flowfunctions import load_settings, run_options
from divide.run.flow import (FlowRun, Runner, Saved, check_context_file, check_context_text, default_checkpoint, find_runner,
                             can_trace, is_managed, prepare_checkpoint, read_saved, remove_resume_traces, run_flow,
                             trace_file, trace_files)
from divide.run.script import ScriptError, ScriptMessage, size_text
from divide.ui.dialogs import TVDialog, browse_into, confirm, information
from divide.ui.git import DiffWindow
from divide.ui.progress import ProgressDialog, run_with_progress
from divide.ui.windows import EditorWindow, MessageItem

CM_FLOW_RESUME = Command.USER + 204
CM_FLOW_BROWSE = Command.USER + 205
HIDDEN_KEYS = ("_runner_logs",)  # shown apart, as the log
REAL_RUN = _("REAL RUN: the Flow's Functions run, with their side effects (files, databases, network). "
             "To try it without them: Run > Simulate Flow with doubles (Shift+F9).")
TWICE_RUN = _("TWICE, IN BUBBLEWRAP: two runs, the project read-only and no network; each one's output goes to a "
              "temporary folder, compared, then deleted. Nothing is saved.")

VERDICTS = {  # state -> (verdict word, ok)
    "done": (_("Done"), True),
    "paused": (_("Paused"), True),
    "error": (_("Error"), False),
    "invocation": (_("Not run"), False),
    "unsaved": (_("Context not saved"), False),
    "crashed": (_("PHP ended"), False),
    "cancelled": (_("Stopped"), False),
}


def flow_settings(flow: Path) -> dict:
    saved = config.load().get("flows")
    here = saved.get(str(flow)) if isinstance(saved, dict) else None
    here = here if isinstance(here, dict) else {}
    return {"context": str(here.get("context") or ""), "root": str(here.get("root") or ""),
            "save": str(here.get("save") or ""), "output": str(here.get("output") or ""),
            "approved": str(here.get("approved") or "")}


def flow_context(given: str, project: Path) -> dict:
    """The initial context of the Run Flow dialog (a JSON object typed there, or a JSON file), as data;
    {} when there is none or it cannot be read."""
    given = given.strip()
    context: object = {}
    try:
        if given.startswith("{"):
            context = json.loads(given)
        elif given:
            path = Path(given).expanduser()
            path = path if path.is_absolute() else project / path
            if path.is_file():
                context = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        context = {}
    return context if isinstance(context, dict) else {}


def save_flow_settings(flow: Path, values: dict) -> None:
    settings = config.load()
    saved = settings.get("flows") if isinstance(settings.get("flows"), dict) else {}
    saved[str(flow)] = {key: values.get(key, "") for key in ("context", "root", "save", "output", "approved")}
    settings["flows"] = saved
    config.save(settings)


def default_save(flow: Path, project: Path) -> str:
    """``flows/order.yml`` -> ``.div/runner/flows/order.yml.context.json`` (relative to the project)."""
    target = default_checkpoint(flow, project)
    try:
        return target.relative_to(project).as_posix()
    except ValueError:
        return str(target)


def saved_text(saved: Saved | None, managed: bool = True) -> str:
    """The context file's state, as the dialog says it."""
    if saved is None:
        return _('Not saved: a paused run cannot be resumed.')
    if not saved.exists:
        return _('Nothing saved yet: Run saves the context there.')
    if saved.problem is not None:
        return _('The file there {problem}: Resume cannot use it.').format(problem=saved.problem)
    if saved.state == "paused":
        where = f"{saved.block}.{saved.step}" if saved.block and saved.step else (saved.block or "?")
        calls = _(' (inside {n} call(s))').format(n=saved.calls) if saved.calls else ""
        return _('Paused at {where}{calls}: Resume continues there.').format(where=where, calls=calls)
    if saved.state in ("done", "error") and managed:
        return _('The last run ended {state}: Run replaces it when it ends.').format(state=saved.state)
    if saved.state in ("done", "error"):
        return _('The last run ended {state}: Run asks before replacing a file of yours.').format(state=saved.state)
    return _('The file there is not a context saved by Runner.')


class FlowDialog(TVDialog):
    """The initial context, function root and saved context of a Flow; Run or Resume."""

    DEFAULT_CSS = """
    FlowDialog { width: 78; height: 23; }
    FlowDialog InputLine { width: 1fr; }
    FlowDialog .flow-about { color: $text; background: $surface; height: 1; }
    FlowDialog .flow-saved { color: $text; background: $surface; height: 2; margin-top: 1; }
    FlowDialog .flow-real { height: 2; margin-top: 1; }
    """

    def __init__(self, flow: Path, project: Path, runner: Runner, settings: dict, default_root: str = "",
                 default_output: str = "", default_approved: str = "", twice: bool = False) -> None:
        super().__init__(title=_('Generate Twice') if twice else _('Run Flow'))
        self.flow, self.project, self.runner = flow, project, runner
        self.twice = twice  # Run > Generate twice and compare: two sandboxed runs, nothing resumed or saved
        self.default_root = default_root  # the project's .div/runner.json root
        self.default_output = default_output  # the project's .div/outputs.json folder
        self.default_approved = default_approved  # and its approved folder
        self.context_input = InputLine(max_len=4096)
        self.context_input.data = settings["context"]
        self.root_input = InputLine(max_len=1024)
        self.root_input.data = settings["root"]
        self.save_input = InputLine(max_len=1024)
        self.save_input.data = settings["save"] or default_save(flow, project)
        self.output_input = InputLine(max_len=1024)
        self.output_input.data = settings.get("output", "")
        self.approved_input = InputLine(max_len=1024)
        self.approved_input.data = settings.get("approved", "")
        self.saved_line = Static("", classes="flow-saved", markup=False)
        self.run_button = Button(_('~R~un'), Command.OK, id="run")
        self.resume_button = Button(_('Res~u~me'), CM_FLOW_RESUME, id="resume")
        self.resume_button.disabled = True  # until show_saved() (on mount) finds a paused run to resume
        self._browse_for: InputLine = self.context_input
        self.choice: str | None = None  # "run" | "resume"
        self.values: dict = {}

    def compose_content(self) -> ComposeResult:
        shown = self._rel(self.flow)
        yield Static(_('Flow {flow} · Runner {version}').format(flow=shown, version=self.runner.version or "?"),
                     classes="flow-about", markup=False)
        yield Label(_('~I~nitial context: a JSON file, or a JSON object typed here (optional)'), link=self.context_input)
        yield self.context_input
        about = (_('~F~unction root, --root (empty: {root}, from .div/runner.json)').format(root=self.default_root)
                 if self.default_root else _('~F~unction root, --root (optional; relative to the project)'))
        yield Label(about, link=self.root_input)
        yield self.root_input
        yield Label(_('~S~ave context to, --save-context (empty: not saved)'), link=self.save_input)
        yield self.save_input
        yield self.saved_line
        about = (_('~O~utput folder to compare before and after (empty: {folder}, from .div/outputs.json)').format(
                 folder=self.default_output) if self.default_output
                 else _('~O~utput folder to compare before and after (optional; relative to the project)'))
        yield Label(about, link=self.output_input)
        yield self.output_input
        about = (_('~A~pproved output to compare it with (empty: {folder}, from .div/outputs.json)').format(
                 folder=self.default_approved) if self.default_approved
                 else _('~A~pproved output to compare it with (optional; relative to the project)'))
        yield Label(about, link=self.approved_input)
        yield self.approved_input
        yield Static(Text(TWICE_RUN if self.twice else REAL_RUN, style=themes.current().token_styles()["diag.warning"]), classes="flow-real")
        with Horizontal(classes="dlg-buttons"):
            yield self.run_button
            yield self.resume_button
            yield Button(_('~B~rowse...'), CM_FLOW_BROWSE, id="browse")
            yield Button(_('Cancel'), Command.CANCEL, id="cancel")

    def on_mount(self) -> None:
        self.show_saved()
        self.call_after_refresh(self.context_input.select_all)

    def _rel(self, path: Path) -> str:
        try:
            return path.relative_to(self.project).as_posix()
        except ValueError:
            return str(path)

    def path_of(self, text: str) -> Path | None:
        text = text.strip()
        if not text:
            return None
        path = Path(text).expanduser()
        return (path if path.is_absolute() else self.project / path).resolve()

    def saved(self) -> Saved | None:
        target = self.path_of(self.save_input.data)
        return read_saved(target) if target is not None else None

    def show_saved(self) -> None:
        saved = self.saved()
        self.saved_line.update(_('Saved context: ') + saved_text(saved, saved is None or is_managed(saved.path, self.project)))
        resumable = saved is not None and saved.resumable and not self.twice
        self.resume_button.disabled = not resumable
        self.resume_button.is_default = resumable
        self.run_button.is_default = not resumable

    def on_input_line_changed(self, event) -> None:  # the save file typed: its state follows
        self.show_saved()

    def on_descendant_focus(self, event) -> None:
        if isinstance(event.widget, InputLine):
            self._browse_for = event.widget

    def on_command_message(self, message) -> None:
        if message.command == CM_FLOW_BROWSE:
            message.stop()
            message.prevent_default()
            self.run_worker(self._browse(), exclusive=True)
        elif message.command == CM_FLOW_RESUME:
            message.stop()
            message.prevent_default()
            if self._check("resume"):
                self.choice = "resume"
                super().end_modal(Command.OK)

    async def _browse(self) -> None:
        line = self._browse_for
        if line is self.root_input:
            ok = await browse_into(self, line, _('Function root'), "*", self.project, folders=True)
        elif line is self.output_input:
            ok = await browse_into(self, line, _('Output folder'), "*", self.project, folders=True)
        elif line is self.approved_input:
            ok = await browse_into(self, line, _('Approved output'), "*", self.project, folders=True)
        elif line is self.save_input:
            target = self.path_of(line.data)
            start = target.parent if target is not None and target.parent.is_dir() else self.project
            ok = await browse_into(self, line, _('Save context to'), "*.json", start)
        else:
            ok = await browse_into(self, line, _('Initial context'), "*.json", self.project)
        if ok:
            self.show_saved()
            line.focus()

    def _check(self, choice: str) -> bool:
        problem = None
        context = self.context_input.data.strip()
        root = self.path_of(self.root_input.data)
        save = self.path_of(self.save_input.data)
        if choice == "run" and context:
            if context.startswith("{"):
                problem = check_context_text(context)
            else:
                path = self.path_of(context)
                problem = check_context_file(path) if path is not None else None
        if problem is None and root is not None and not root.is_dir():
            problem = _('The function root is not a folder: {path}').format(path=self._rel(root))
        if problem is None and save is not None and not save.parent.is_dir() and not is_managed(save, self.project):
            problem = _('No such folder for the saved context: {path}').format(path=self._rel(save.parent))
        if problem is None:
            output, problem = outputs.check_folder(self.project, self.output_folder_text())
            if problem is None:
                problem = outputs.check_approved(self.project, self.approved_folder_text(), output)[1]
            if problem is None and self.twice:
                if output is None:
                    problem = _("Generating twice needs an output folder: each run's output goes to a temporary "
                                "folder in its place")
                elif not output.is_dir():
                    problem = _('The output folder does not exist yet: run the Flow once first (generating twice '
                                'binds a temporary folder there)')
        if problem is None and choice == "resume":
            saved = read_saved(save) if save is not None else None
            if saved is None or not saved.resumable:
                problem = _('Nothing to resume: ') + saved_text(saved)
        if problem is not None:
            self.app.notify(problem, severity="error", timeout=6)
            return False
        self.values = {"context": self.context_input.data.strip(), "root": self.root_input.data.strip(),
                       "save": self.save_input.data.strip(), "output": self.output_input.data.strip(),
                       "approved": self.approved_input.data.strip()}
        return True

    def output_folder_text(self) -> str:
        """The output folder to compare: the one typed, else the project's (``.div/outputs.json``)."""
        return self.output_input.data.strip() or self.default_output

    def approved_folder_text(self) -> str:
        """The approved folder to compare the output with: the one typed, else the project's."""
        return self.approved_input.data.strip() or self.default_approved

    def valid(self, command: Command) -> bool:
        if command != Command.OK:
            return True
        if self.choice == "resume":
            return True
        if not self._check("run"):
            return False
        self.choice = "run"
        return True


class FlowMixin:
    """Runner Flows (mixed into the Divide app, beside RunMixin)."""

    def _flow_init(self) -> None:
        self.last_flow: Path | None = None
        self.flow_messages: list[MessageItem] = []
        self.output_changes: outputs.Changes | None = None  # the last run's, for Run > Output changes
        self.approval: outputs.Approval | None = None  # the last run's output against the approved one

    def wants_flow(self) -> bool:
        """Ctrl+F9 runs a Flow: the active editor is a YAML Flow, or the Output of its last run (and no PHP
        script is being debugged)."""
        if self.debugging:  # type: ignore[attr-defined]
            return False
        return self.flow_source() is not None or self.output_flow() is not None  # type: ignore[attr-defined]

    def output_flow(self) -> Path | None:
        """The Flow whose run the active window shows, when it is the Output of the last Flow run (#379): the
        run leaves the focus there, and Ctrl+F9 runs that Flow again, as from its own window."""
        from divide.ui.windows import OutputWindow
        active = self.active_window()  # type: ignore[attr-defined]
        if not isinstance(active, OutputWindow) or active.template is None or active.template != self.last_flow:
            return None
        return active.template if active.template.is_file() else None

    async def _flow_window(self) -> EditorWindow | None:
        """The code window of the Flow to run: the active one's, else that of the Output's Flow, opened
        again if it was closed."""
        win = self.flow_source()  # type: ignore[attr-defined]
        if win is not None:
            return win
        flow = self.output_flow()
        if flow is None:
            return None
        win = next((w for w in self.editor_windows() if w.path is not None and w.path.resolve() == flow), None)  # type: ignore[attr-defined]
        return win if win is not None else await self.open_file(flow)  # type: ignore[attr-defined]

    async def flow_command(self, twice: bool = False) -> None:
        """Ctrl+F9 (or Run > Parameters) on a Flow (its code, its Flow window or the Output of its last run): the
        Run Flow dialog, then the run. ``twice``: Run > Generate twice and compare, the same dialog, then two
        runs in bubblewrap, compared."""
        win = await self._flow_window()
        if win is None:
            if twice:
                self.notify(_('Generate twice runs a Flow: open one (a YAML file with blocks) first'), timeout=5)  # type: ignore[attr-defined]
            return
        if win.path is None:
            await self.run_dialog(information(_('Run Flow'), _('Save the Flow first (F2): Runner runs files.')))  # type: ignore[attr-defined]
            return
        if win.dirty and not await self.save(win):  # type: ignore[attr-defined]
            return
        flow = win.path.resolve()
        project = self.root  # type: ignore[attr-defined]
        if not shutil.which("php"):
            await self.run_dialog(information(_('Run Flow'), _('php was not found in the PATH: Runner is PHP.')))  # type: ignore[attr-defined]
            return
        runner = find_runner(project)
        if not runner.usable:
            await self.run_dialog(information(_('Run Flow'), runner.problem or ""))  # type: ignore[attr-defined]
            return
        if twice and (problem := await asyncio.to_thread(sandbox.problem)) is not None:
            await self.run_dialog(information(_('Generate Twice'), problem))  # type: ignore[attr-defined]
            return
        dialog = FlowDialog(flow, project, runner, flow_settings(flow), load_settings(project).root,
                            outputs.project_default(project), outputs.project_default(project, "approved"), twice=twice)
        if await self.run_dialog(dialog) != Command.OK or dialog.choice is None:  # type: ignore[attr-defined]
            return
        save_flow_settings(flow, dialog.values)
        if twice:
            await self.twice_run(flow, project, runner, dialog)
            return
        save = dialog.path_of(dialog.values["save"])
        if dialog.choice == "run" and save is not None:
            saved = read_saved(save)
            finished = saved.problem is None and saved.state in ("done", "error")
            if saved.exists and not (finished and is_managed(save, project)):
                why = (_('{name} holds a paused run (Resume continues it).') if saved.resumable
                       else _('{name} holds a finished run, in a file you chose.') if finished
                       else _('{name} is not a context of a finished run.')).format(name=save.name)
                answer = await self.run_dialog(confirm(_('Run Flow'), why + " " + _(  # type: ignore[attr-defined]
                    'Start the Flow over? The file is replaced when the new run ends.')))
                if answer != Command.YES:
                    return
        await self.flow_run(flow, project, runner, dialog, save)

    def _run_inputs(self, project: Path, dialog: FlowDialog, save: Path | None,
                    resume: bool) -> tuple[Path | None, str | None, Path | None, str]:
        """The context file, the typed context, the function root and how the context is shown, from the
        dialog and the project's .div/runner.json."""
        typed = dialog.values["context"] if not resume and dialog.values["context"].startswith("{") else None
        context = save if resume else (dialog.path_of(dialog.values["context"]) if dialog.values["context"] and typed is None else None)
        functions = dialog.path_of(dialog.values["root"])
        shown = (_('saved, {name}').format(name=save.name) if resume and save is not None
                 else _('typed') if typed is not None else (context.name if context is not None else _('(none)')))
        # the project's .div/runner.json: its root when neither the Flow nor the context gives one, its
        # Modules where the context does not map them (added to the context Runner reads, which is
        # left as it is when it cannot be read here)
        given = typed if typed is not None else (str(context) if context is not None else "")
        data = flow_context(given, project)
        root, extra = run_options(load_settings(project), dialog.values["root"], data)
        if functions is None and root:
            functions = dialog.path_of(root)
        if extra and (data or not given):
            mapped = data.get("_modules") if isinstance(data.get("_modules"), dict) else {}
            data["_modules"] = {**{k: str(dialog.path_of(v)) for k, v in extra.items()}, **mapped}
            typed, context = json.dumps(data), None
        return context, typed, functions, shown

    async def flow_run(self, flow: Path, project: Path, runner: Runner, dialog: FlowDialog, save: Path | None) -> FlowRun | None:
        resume = dialog.choice == "resume"
        context, typed, functions, shown = self._run_inputs(project, dialog, save, resume)
        trace = None  # beside a checkpoint divide manages: the run's trace, then one per resume
        if save is not None and is_managed(save, project) and can_trace(runner):
            trace = trace_file(save, len(trace_files(save)) + 1 if resume else 1)
        rows = [(_('Flow'), dialog._rel(flow)), (_('Context'), shown),
                (_('Save to'), dialog._rel(save) if save is not None else _('(not saved)'))]
        if trace is not None:
            rows.append((_('Trace'), dialog._rel(trace)))
        box = ProgressDialog(_('Resuming Flow') if resume else _('Running Flow'), [*rows, (_('Printed'), size_text(b""))],
                             width=60)

        def progress(out: bytes, err: bytes) -> None:
            box.set(_('Printed'), size_text(err))  # what the Flow printed and Runner said: stderr

        def verdict(run: FlowRun) -> tuple[str, bool, list[tuple[str, str]]]:
            word, ok = VERDICTS.get(run.state, (run.state, False))
            rows = [(_('Exit code'), str(run.exit_code))]
            if run.saved_to is not None:
                rows.append((_('Saved to'), run.saved_to.name))
            if run.traced_to is not None:
                rows.append((_('Trace'), run.traced_to.name))
            return word, ok, rows

        if save is not None:
            prepare_checkpoint(save, project)
        shown_output = dialog.output_folder_text()
        folder = outputs.check_folder(project, shown_output)[0]
        shown_approved = dialog.approved_folder_text()
        approved = outputs.check_approved(project, shown_approved, folder)[0]
        before = await asyncio.to_thread(outputs.snapshot, folder) if folder is not None else None
        job = run_flow(runner, flow, cwd=project, context=context, context_text=typed, functions=functions,
                       save_to=save, trace_to=trace, resumed=resume, on_data=progress)
        try:
            run = await run_with_progress(self, box, job, verdict)
        except ScriptError as exc:
            await self.run_dialog(information(_('Run Flow'), str(exc)))  # type: ignore[attr-defined]
            return None
        if run is None:
            return None
        if run.traced_to is not None and not resume and save is not None:
            remove_resume_traces(save, project)  # they followed the last run's trace, now replaced
        changes = approval = None
        if folder is not None and before is not None:
            after = await asyncio.to_thread(outputs.snapshot, folder)
            changes = outputs.compare(before, after, shown_output)
            if approved is not None:
                look = await asyncio.to_thread(outputs.snapshot, approved)
                approval = outputs.Approval(approved, shown_approved, outputs.compare(look, after, shown_output))
        self.output_changes = changes
        self.approval = approval
        self.show_flow_result(run, project, save, changes, approval)
        return run

    async def twice_run(self, flow: Path, project: Path, runner: Runner, dialog: FlowDialog) -> outputs.Changes | None:
        """Run > Generate twice and compare: the Flow runs two times in bubblewrap (``divide.run.sandbox``), each
        run's output folder bound to a temporary folder; the two outputs are compared, then deleted. The
        project, its output folder and the saved context are left as they were."""
        context, typed, functions, shown = self._run_inputs(project, dialog, None, False)
        shown_output = dialog.output_folder_text()
        folder = outputs.check_folder(project, shown_output)[0]
        assert folder is not None and runner.bootstrap is not None  # the dialog checked it
        box = ProgressDialog(_('Generating Twice'), [
            (_('Flow'), dialog._rel(flow)),
            (_('Context'), shown),
            (_('Run'), "1 / 2"),
            (_('Printed'), size_text(b"")),
        ], width=60)

        def progress(out: bytes, err: bytes) -> None:
            box.set(_('Printed'), size_text(err))

        work = Path(tempfile.mkdtemp(prefix="divide-twice-"))
        given = typed if typed is not None else (str(context) if context is not None else "")
        data = flow_context(given, project)
        modules = data.get("_modules") if isinstance(data.get("_modules"), dict) else {}
        named = [data.get("_root_folder"), *modules.values()]  # absolute ones under /tmp must be seen in the sandbox
        visible = [runner.bootstrap, flow, *(Path(p) for p in named if isinstance(p, str) and Path(p).is_absolute())]
        visible += [p for p in (context, functions) if p is not None]

        async def both() -> tuple[list[FlowRun], list[outputs.Snapshot]]:
            given_context = context
            if typed is not None:
                given_context = work / "context.json"
                given_context.write_text(typed, encoding="utf-8")
                visible.append(given_context)
            runs: list[FlowRun] = []
            looks: list[outputs.Snapshot] = []
            for n in (1, 2):
                box.set(_('Run'), f"{n} / 2")
                target = work / f"run{n}"
                target.mkdir()
                run = await run_flow(runner, flow, cwd=project, context=given_context, functions=functions,
                                     on_data=progress, wrapper=sandbox.arguments(project, folder, target, visible))
                runs.append(run)
                if run.state == "cancelled":
                    break
                looks.append(await asyncio.to_thread(outputs.snapshot, target))
            return runs, looks

        def verdict(result: tuple[list[FlowRun], list[outputs.Snapshot]]) -> tuple[str, bool, list[tuple[str, str]]]:
            runs, looks = result
            rows = [(_('First run') if n == 0 else _('Second run'), VERDICTS.get(r.state, (r.state, False))[0])
                    for n, r in enumerate(runs)]
            failed = next((r for r in runs if r.state != "done"), None)
            if failed is not None:
                return VERDICTS.get(failed.state, (failed.state, False))[0], False, rows
            same = len(looks) == 2 and not outputs.compare(looks[0], looks[1], shown_output).any
            return (_('Same output') if same else _('Different output')), same, rows

        try:
            result = await run_with_progress(self, box, both(), verdict)
        except ScriptError as exc:
            await self.run_dialog(information(_('Generate Twice'), str(exc)))  # type: ignore[attr-defined]
            return None
        finally:
            shutil.rmtree(work, ignore_errors=True)
        if result is None:
            return None
        runs, looks = result
        changes = None
        if len(looks) == 2:
            changes = outputs.compare(looks[0], looks[1], shown_output)
            changes.folder = folder
        self.show_twice_result(flow, runs, changes)
        if changes is not None and changes.any:
            try:
                prefix = folder.relative_to(project.resolve()).as_posix()
            except ValueError:
                prefix = shown_output
            title = _('Generated twice: first run -> second run ({folder})').format(folder=shown_output)
            self._show_output_diff(TwiceDiffWindow, title, outputs.diff_text(changes, prefix))
        return changes

    def show_twice_result(self, flow: Path, runs: list[FlowRun], changes: outputs.Changes | None) -> None:
        """The Output window's text for Generate twice: each run's state, the comparison, and what a failed run
        said."""
        from divide.ui.windows import OutputWindow

        self.last_flow = flow
        text = "\n".join(twice_lines(runs, changes)) + "\n"
        states = " / ".join(_state_line(r) for r in runs)
        summary = f"{flow.name} · {_('generated twice')} · {states} · {sum(r.seconds for r in runs):.2f}s"
        output = self.output_window()  # type: ignore[attr-defined]
        first = output is None
        if output is None:
            output = OutputWindow(number=self.free_number())  # type: ignore[attr-defined]
            self.insert_window(output)  # type: ignore[attr-defined]
        output.show(flow, text, summary)
        if first:
            self._render_layout(flow, output, None)  # type: ignore[attr-defined]
        self.raise_window(output)  # type: ignore[attr-defined]
        same = changes is not None and not changes.any and all(r.state == "done" for r in runs)
        word = _('the same output twice') if same else _('the two runs differ') if changes is not None else _('not compared')
        self.notify(f"{flow.name}: {word}", timeout=4, severity="information" if same else "error")  # type: ignore[attr-defined]
        self.update_status()  # type: ignore[attr-defined]

    # ---------------------------------------------------------- results
    def flow_report(self, run: FlowRun, project: Path, save: Path | None, changes: outputs.Changes | None = None,
                    approval: outputs.Approval | None = None) -> str:
        """The Output window's text: how the run ended, Runner's log, the context, what the Flow printed."""
        def rel(path: Path) -> str:
            try:
                return path.relative_to(project).as_posix()
            except ValueError:
                return str(path)

        lines = [_('State: {state}').format(state=_state_line(run))]
        if run.result:
            lines.append(_('Result: {result}').format(result=run.result))
        error = (run.context or {}).get("_runner_error")
        if error:
            lines.append(_('Error: {error}').format(error=error))
        if run.state == "cancelled":
            lines.append(_('Stopped by you: PHP was killed; nothing was saved{kept}.').format(
                kept=_(', {name} is as it was').format(name=rel(save)) if save is not None and save.exists() else ""))
        elif run.saved_to is not None:
            lines.append(_('Context saved to {path}').format(path=rel(run.saved_to)))
        elif run.state in ("unsaved", "invocation", "crashed"):
            lines.append(_('Nothing was saved{kept}.').format(
                kept=_(', {name} is as it was').format(name=rel(save)) if save is not None and save.exists() else ""))
        elif save is None and run.state == "paused":
            lines.append(_('The context was not saved: give a file in Save context to resume this run.'))
        if run.traced_to is not None:
            lines.append(_('Trace of the run in {path}: Test Function\'s From a run... takes the context before a '
                           'Step from it (values capped, secrets redacted).').format(path=rel(run.traced_to)))
        if run.state == "paused" and run.saved_to is not None:
            lines.append(_('Ctrl+F9, Resume: continues the Flow from the saved context.'))
        for diagnostic in run.diagnostics:
            lines.append("runner: " + diagnostic)
        if changes is not None:
            lines += ["", _('── output folder {folder} ──').format(folder=changes.shown)]
            lines += output_lines(changes)
        if approval is not None:
            lines += ["", _('── approved output {folder} ──').format(folder=approval.shown)]
            lines += approval_lines(approval)
        if run.logs:
            lines += ["", _('── log ──')]
            for entry in run.logs:
                message = str(entry.get("message", "")).replace("[divengine.runner] ", "")
                lines.append(f"{str(entry.get('level', '')):<5} {message}")
        if run.context is not None:
            shown = {k: v for k, v in run.context.items() if k not in HIDDEN_KEYS}
            lines += ["", _('── context ──'), json.dumps(shown, indent=2, ensure_ascii=False)]
        if run.stderr.strip():
            lines += ["", _('── stderr ──'), run.stderr.rstrip()]
        return "\n".join(lines) + "\n"

    def show_flow_result(self, run: FlowRun, project: Path, save: Path | None, changes: outputs.Changes | None = None,
                         approval: outputs.Approval | None = None) -> None:
        from divide.ui.runner import message_items
        from divide.ui.windows import OutputWindow

        self.last_flow = run.flow
        summary = f"{run.flow.name} · {_state_line(run)} · {run.seconds:.2f}s"
        problems = [ScriptMessage("error", d, run.flow) for d in run.diagnostics] + list(run.messages)
        self.flow_messages = ([MessageItem(_('── Flow {name}: {state} ──').format(name=run.flow.name, state=_state_line(run))),
                               *message_items(problems, self._text_of)] if problems else [])  # type: ignore[attr-defined]
        output = self.output_window()  # type: ignore[attr-defined]
        first = output is None
        if output is None:
            output = OutputWindow(number=self.free_number())  # type: ignore[attr-defined]
            self.insert_window(output)  # type: ignore[attr-defined]
        output.show(run.flow, self.flow_report(run, project, save, changes, approval), summary)
        messages = self.messages_window()  # type: ignore[attr-defined]
        if problems and messages is None:
            messages = self._open_messages_window(layout=False)  # type: ignore[attr-defined]
        self.refresh_messages()  # type: ignore[attr-defined]
        if first:
            self._render_layout(run.flow, output, messages if problems else None)  # type: ignore[attr-defined]
        self.raise_window(output)  # type: ignore[attr-defined]
        if problems and messages is not None:
            self.raise_window(messages)  # type: ignore[attr-defined]
        word, ok = VERDICTS.get(run.state, (run.state, False))
        hint = _(' · Ctrl+F9, Resume continues it') if run.state == "paused" and run.saved_to is not None else ""
        self.notify(f"{run.flow.name}: {word}{hint}", timeout=4, severity="information" if ok else "error")  # type: ignore[attr-defined]
        self.update_status()  # type: ignore[attr-defined]

    def show_output_changes(self) -> None:
        """Run > Output changes (Shift+F5): how the last Flow run changed its output folder, in a diff window."""
        changes = self.output_changes
        if changes is None:
            self.notify(_('No output folder was compared: name one in the Run Flow dialog (Ctrl+F9) or in '  # type: ignore[attr-defined]
                          '.div/outputs.json, then run the Flow'), timeout=5)
            return
        if not changes.any:
            self.notify(_('The last run changed nothing in {folder}').format(folder=changes.shown), timeout=4)  # type: ignore[attr-defined]
            return
        project = self.root  # type: ignore[attr-defined]
        try:
            prefix = changes.folder.relative_to(project.resolve()).as_posix()
        except ValueError:
            prefix = changes.shown
        title = _('Output changes: {folder}').format(folder=changes.shown)
        self._show_output_diff(OutputDiffWindow, title, outputs.diff_text(changes, prefix))

    def _show_output_diff(self, kind: type, title: str, text: str) -> None:
        """One window of ``kind``: a later run's differences replace the earlier ones."""
        project = self.root  # type: ignore[attr-defined]
        window = next((w for w in self.windows() if type(w) is kind), None)  # type: ignore[attr-defined]
        if window is not None:
            window.key = window.title = title
            window.root = project
            window.view.show(text)
        else:
            window = kind(title, text, project, number=self.free_number())  # type: ignore[attr-defined]
            self.insert_window(window)  # type: ignore[attr-defined]
        self.raise_window(window)  # type: ignore[attr-defined]

    def _approval_or_say(self) -> outputs.Approval | None:
        approval = self.approval
        if approval is None:
            self.notify(_('No approved output was compared: name one in the Run Flow dialog (Ctrl+F9) or in '  # type: ignore[attr-defined]
                          '.div/outputs.json, with an output folder, then run the Flow'), timeout=5)
            return None
        if not approval.changes.any:
            self.notify(_('The output of the last run is the approved output in {folder}').format(folder=approval.shown), timeout=4)  # type: ignore[attr-defined]
            return None
        return approval

    def show_approved_differences(self) -> None:
        """Run > Approved differences: how the last run's output differs from the approved one, as a diff
        from the approved folder to the output (Enter opens the output's file)."""
        approval = self._approval_or_say()
        if approval is None:
            return
        changes = approval.changes
        try:
            prefix = changes.folder.relative_to(self.root.resolve()).as_posix()  # type: ignore[attr-defined]
        except ValueError:
            prefix = changes.shown
        title = _('Approved differences: {approved} -> {output}').format(approved=approval.shown, output=changes.shown)
        self._show_output_diff(ApprovedDiffWindow, title, outputs.diff_text(changes, prefix))

    async def accept_output(self) -> None:
        """Run > Accept output as approved: after a confirmation, the approved folder becomes what the last
        run wrote (the only time divide writes there)."""
        approval = self._approval_or_say()
        if approval is None:
            return
        c = approval.changes
        text = _('Make the output of the last run, {output}, the approved output in {approved}?\n\n'
                 '{written} file(s) will be written there and {deleted} deleted.').format(
                     output=c.shown, approved=approval.shown, written=len(c.added) + len(c.changed), deleted=len(c.deleted))
        if await self.run_dialog(confirm(_('Accept output'), text)) != Command.YES:  # type: ignore[attr-defined]
            return
        try:
            written, deleted = await asyncio.to_thread(outputs.accept, approval)
        except (outputs.AcceptError, OSError) as exc:
            await self.run_dialog(information(_('Accept output'), str(exc)))  # type: ignore[attr-defined]
            return
        look = await asyncio.to_thread(outputs.snapshot, approval.approved)
        self.approval = outputs.Approval(approval.approved, approval.shown, outputs.compare(look, c.after, c.shown))  # type: ignore[arg-type]
        for window in [w for w in self.windows() if type(w) is ApprovedDiffWindow]:  # type: ignore[attr-defined]
            window.view.show("")
        self.notify(_('Accepted: {written} file(s) written and {deleted} deleted in {approved}').format(  # type: ignore[attr-defined]
            written=written, deleted=deleted, approved=approval.shown), timeout=5)

    def flow_items(self, path: Path | None) -> list[MessageItem]:
        """The last Flow run's messages, for the Messages window of ``path`` (or of nothing)."""
        if self.flow_messages and (path is None or path == self.last_flow):
            return list(self.flow_messages)
        return []


class OutputDiffWindow(DiffWindow):
    """Run > Output changes: the Git viewer's diff window, on what a run changed in its output folder (no Git
    behind it). Enter opens the file at that line, from the project (the paths are the project's)."""

    def __init__(self, title: str, text: str, root: Path, number: int = 0) -> None:
        super().__init__(title, text, number=number)
        self.root = root

    def on_diff_view_line_chosen(self, message) -> None:
        message.stop()
        file = self.root / message.path
        if not file.is_file():
            self.app.notify(_('{file} is not there (deleted)').format(file=message.path), timeout=3)
            return
        self.app.run_worker(self._open(file, message.line), group="output-diff-open")

    async def _open(self, file: Path, line: int) -> None:
        win = await self.app.open_file(file)  # type: ignore[attr-defined]
        if win is not None:
            win.editor.go_to(max(0, line - 1))


class ApprovedDiffWindow(OutputDiffWindow):
    """Run > Approved differences: from the approved folder to the last run's output; Enter opens the
    output's file."""


class TwiceDiffWindow(OutputDiffWindow):
    """Run > Generate twice and compare: from the first run's output to the second's; Enter opens the file of
    the project's output folder (neither run wrote there)."""


def twice_lines(runs: list[FlowRun], changes: outputs.Changes | None) -> list[str]:
    """The Output's text for Generate twice."""
    lines = [_('State: generated twice ({states})').format(states=" / ".join(_state_line(r) for r in runs)),
             _('Sandbox: {what}').format(what=sandbox.DESCRIPTION),
             _('Each run started from an empty output folder, and nothing was saved.')]
    if changes is not None:
        lines += ["", _('── generated twice: output folder {folder} ──').format(folder=changes.shown)]
        if not changes.any:
            lines.append(_('Both runs wrote the same output ({n} file(s)).').format(n=changes.unchanged))
            lines.append(_('The same output twice is not proof that it is right: compare it with an approved output '
                           'for that.'))
        else:
            lines.append(outputs.twice_summary(changes))
            lines += [f"{mark} {changes.shown.rstrip('/')}/{path}" for mark, path in changes.paths()]
            lines.append(_('The window Generated twice shows how, from the first run to the second.'))
        if not changes.complete:
            lines.append(_('Only the first {n} files were looked at.').format(n=outputs.MAX_FILES))
        lines.append(_("The project's {folder} was not touched: both outputs were in temporary folders, now "
                       "deleted.").format(folder=changes.shown))
    elif runs and runs[-1].state == "cancelled":
        lines.append(_('Stopped by you: PHP was killed; nothing was compared.'))
    if any(r.state not in ("done", "cancelled") for r in runs):
        lines += ["", _('In the sandbox the project is read-only and there is no network: a Flow that writes '
                        'outside its output folder, or needs a database or a server, fails there.')]
    for n, run in enumerate(runs):
        if run.state == "done" and not run.stderr.strip():
            continue
        name = _('first run') if n == 0 else _('second run')
        lines += ["", _('── {run}: {state} ──').format(run=name, state=_state_line(run))]
        error = (run.context or {}).get("_runner_error")
        if error:
            lines.append(_('Error: {error}').format(error=error))
        lines += ["runner: " + d for d in run.diagnostics]
        if run.stderr.strip():
            lines.append(run.stderr.rstrip())
    return lines


def approval_lines(approval: outputs.Approval) -> list[str]:
    """The Output's lines on the approved output: as approved, or the counts and each file with its mark."""
    changes = approval.changes
    if not changes.any:
        lines = [_('The output is the approved output ({n} file(s)).').format(n=changes.unchanged)]
    else:
        lines = [outputs.approval_summary(approval)]
        lines += [f"{mark} {changes.shown.rstrip('/')}/{path}" for mark, path in changes.paths()]
        lines.append(_('Run > Approved differences shows how; Run > Accept output as approved makes it the approved one.'))
    if not changes.complete:
        lines.append(_('Only the first {n} files were looked at.').format(n=outputs.MAX_FILES))
    return lines


def output_lines(changes: outputs.Changes) -> list[str]:
    """The Output's lines on an output folder: the counts, then each file with its mark."""
    if not changes.any:
        lines = [_('Nothing changed there ({n} file(s) looked at).').format(n=changes.unchanged)]
    else:
        lines = [outputs.summary(changes) + _(' (before and after the run; not which program wrote them)')]
        lines += [f"{mark} {changes.shown.rstrip('/')}/{path}" for mark, path in changes.paths()]
        lines.append(_('Run > Output changes (Shift+F5) shows how they changed.'))
    if not changes.complete:
        lines.append(_('Only the first {n} files were looked at.').format(n=outputs.MAX_FILES))
    return lines


def _state_line(run: FlowRun) -> str:
    if run.state == "paused" and run.context is not None:
        state = run.context.get("_flow_state")
        block = state.get("block") if isinstance(state, dict) else None
        step = run.context.get("_current_step_id")
        stack = run.context.get("_flow_stack")
        calls = len(stack) if isinstance(stack, list) else 0
        where = f"{block}.{step}" if block and step else (block or "?")
        inside = _(' (inside {n} call(s))').format(n=calls) if calls else ""
        return _('paused at {where}{inside}').format(where=where, inside=inside)
    words = {"done": _('done'), "error": _('error'), "invocation": _('not run (invocation error)'),
             "unsaved": _('ran, but the context was not saved'), "crashed": _('PHP ended (exit code {code})'),
             "cancelled": _('stopped')}
    return (_('resumed, ') if run.resumed and run.state != "cancelled" else "") + words.get(run.state, run.state).format(code=run.exit_code)

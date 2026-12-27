"""The Div renders a Function makes while Test Function runs it (H7, UI-independent).

A Flow's Step renders a template inside its Function, with data the Function builds (in the example
generator, ``template_data()`` of the Step's context). divide's render trace and preview work on a
template and its data file or provider; this module gives them what a real call gave Div instead.

:func:`capture` runs the same test as :func:`divide.run.functest.run_test` (the same harness,
``functest.php``, the same limits) under divide's Xdebug client with one breakpoint on the call of
``divengine\\div::__construct``. Each stop reads, in that frame, what the constructor was given: the
template (a file, else its text) and the data (an array or object, a data file, or none), with the
file and line that called it. Then the run goes on. Nothing is written back and Div itself is not
changed: Xdebug only watches. Div's own sub-engines (it builds engines of its own for lists,
conditions and includes) are not renders of the Function and are left out (their caller is Div).

The real PHP runs, as in any Function test: a capture is not a sandbox and does not make the test
safer. It needs Xdebug, like the debugger.

Bounds: :data:`MAX_RENDERS` renders are kept (later ones are counted, not read), :data:`MAX_DATA`
bytes of each one's data (past it, the render is kept without its data, marked cut); values the
harness cannot hold in JSON (objects, closures, resources, very deep or long arrays) come back with
a marker, and such data is marked approximate. The time limit is the test's.
"""

from __future__ import annotations

from divide.i18n import _

import asyncio
import json
import shutil
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Callable

from divide.run import functest as ft
from divide.run.dbgp import NS, DebugError, DebugSession, _text, xdebug_ini

CONSTRUCTOR = "divengine\\div::__construct"
MAX_RENDERS = 100
MAX_DATA = 5_000_000
NO_XDEBUG = _('Capturing renders needs Xdebug, as the debugger does: install it, or set its extension file in Options.')


@dataclass
class Render:
    """One ``new div(...)`` the Function made (or code it called), in the order it ran."""

    seq: int
    template: Path | None = None  # the template's file, when the constructor was given one
    source: str | None = None  # the template's text, when it was given text
    data_file: Path | None = None  # the data's file, when it was given one
    data: object = None  # the data, decoded (markers unwrapped), when it was given an array or object
    data_type: str = "null"  # PHP's type of what it was given as data
    caller: Path | None = None
    line: int = 0
    approximate: bool = False  # the harness put a marker in place of a value
    cut: bool = False  # over MAX_DATA: no data kept
    error: str = ""  # why this render could not be read

    def label(self, project: Path) -> str:
        what = shown(self.template, project) if self.template else _('a template in a string ({n} characters)').format(
            n=len(self.source or ""))
        return f"{self.seq}. {what}"

    def data_text(self) -> str | None:
        """The data as the render trace takes it (JSON text), None when there is none to give."""
        if self.data_file is not None:
            try:
                return self.data_file.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                return None
        if self.cut or self.error or self.data_type == "null":
            return None
        return json.dumps(self.data, ensure_ascii=False, indent=2)


@dataclass
class Capture:
    result: ft.TestResult
    renders: list[Render] = field(default_factory=list)
    skipped: int = 0  # renders past MAX_RENDERS: counted, not read


def shown(path: Path | None, project: Path) -> str:
    if path is None:
        return ""
    try:
        return path.resolve().relative_to(project.resolve()).as_posix()
    except ValueError:
        return str(path)


def plain(value: object) -> tuple[object, bool]:
    """``value`` with the harness's markers unwrapped as Div would read it: an object as its
    properties (or what it serializes to), anything JSON cannot hold as null. True when a marker
    was found: the data is then approximate."""
    if isinstance(value, list):
        items = [plain(v) for v in value]
        return [v for v, _a in items], any(a for _v, a in items)
    if not isinstance(value, dict):
        return value, False
    marker = value.get("__divide")
    if marker == "object":
        inner, _a = plain(value.get("json") if "json" in value else value.get("properties") or {})
        return inner, True
    if marker == "float":
        return value.get("value"), True
    if marker is not None:  # closure, resource, binary, depth
        return None, True
    approximate = "__divide_truncated" in value
    out = {}
    for key, item in value.items():
        if key == "__divide_truncated":
            continue
        out[key], deep = plain(item)
        approximate = approximate or deep
    return out, approximate


def parse(seq: int, text: str, caller: Path | None, line: int) -> Render:
    """A render from what ``__divide_functest_render`` returned (JSON)."""
    render = Render(seq, caller=caller, line=line)
    try:
        data = json.loads(text)
    except ValueError:
        render.cut = True
        return render
    if not isinstance(data, dict) or "error" in data:
        render.error = str(data.get("error") if isinstance(data, dict) else "protocol")
        return render
    render.template = Path(data["template"]) if data.get("template") else None
    render.source = data.get("source") if isinstance(data.get("source"), str) else None
    render.data_file = Path(data["data_file"]) if data.get("data_file") else None
    render.data_type = str(data.get("items_type") or "null")
    if render.data_file is None:
        render.data, render.approximate = plain(data.get("items"))
    return render


def _internal(stack: list) -> bool:
    """True when Div built this engine itself: its caller is Div's file (directly, or through the
    constructor of a subclass of Div)."""
    div = stack[0].file.resolve() if stack and stack[0].file is not None else None
    if div is None or len(stack) < 2:
        return len(stack) < 2

    def is_div(frame) -> bool:
        return frame.file is not None and frame.file.resolve() == div

    if is_div(stack[1]):
        return True
    return len(stack) > 2 and stack[1].where.endswith("::__construct") and is_div(stack[2])


class _Catcher:
    """Lets the test run on a :class:`DebugSession`, reading each render at Div's constructor."""

    def __init__(self, session: DebugSession) -> None:
        self.session = session
        self.renders: list[Render] = []
        self.skipped = 0

    async def run(self) -> None:
        session = self.session
        await session.start()
        await session.command("feature_set", "-n", "max_data", "-v", str(MAX_DATA))
        await session.command("breakpoint_set", "-t", "call", "-m", CONSTRUCTOR)
        while True:
            location = await session.resume("run")
            if location is None:
                return
            stack = await session.stack()
            if _internal(stack):
                continue  # Div's own sub-engine (a list's item, a condition, an include)
            if len(self.renders) >= MAX_RENDERS:
                self.skipped += 1  # counted, not read
                continue
            seq = len(self.renders) + 1
            reply = await session.command("eval", "-d", "0", data="__divide_functest_render($src, $items)")
            prop = reply.find("d:property", NS)
            if prop is None or reply.find("d:error", NS) is not None:
                self.renders.append(Render(seq, caller=stack[1].file, line=stack[1].line, error="unavailable"))
                continue
            self.renders.append(parse(seq, _text(prop), stack[1].file, stack[1].line))


async def capture(request: ft.TestRequest, *, timeout: float = ft.TIMEOUT, php: str | None = None,
                  xdebug: str | None = None, on_data: Callable[[bytes, bytes], None] | None = None) -> Capture:
    """The test of ``request`` with the Div renders it made; :class:`divide.run.functest.TestError`
    when it cannot start (no php, no Xdebug). Cancelling the task kills PHP, then re-raises."""
    php = php or shutil.which("php")
    if not php:
        raise ft.TestError(_('php was not found in the PATH.'))
    loads = await xdebug_ini(php, xdebug)
    if loads is None:
        raise ft.TestError(NO_XDEBUG)
    work, result_file, args = ft.debug_request(request)
    started = time.monotonic()
    session: DebugSession | None = None
    try:
        session = DebugSession(ft.HARNESS, args, cwd=request.project, php=php, ini=[*loads, *ft.limits()],
                               limit=4 * 1024 * 1024,
                               on_data=(lambda: on_data(session._out, session._err)) if on_data else None)  # type: ignore[union-attr]
        catcher = _Catcher(session)
        status = None
        try:
            async with asyncio.timeout(timeout):  # not wait_for: see DebugSession.command
                await catcher.run()
        except TimeoutError:
            status = "timeout"
        except (DebugError, OSError, ET.ParseError):
            status = None if session.state == "stopped" else "crashed"
        finally:
            if session.state != "stopped":
                await session.stop()  # also when cancelled: PHP never outlives the test
        script = SimpleNamespace(exit_code=session.exit_code, seconds=time.monotonic() - started,
                                 output=session.output, errors=session.errors, stopped=False)
        result = ft.read_result(request, result_file, script, status)
        return Capture(result, catcher.renders, catcher.skipped)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def report(found: Capture, project: Path) -> str:
    """The renders, for the end of the test's report in Output."""
    renders = found.renders
    if not renders:
        return _('Renders: none (no new div(...) ran in this call).') + "\n"
    lines = [_('Renders ({n}), in the order they ran:').format(n=len(renders) + found.skipped)]
    for r in renders:
        where = f"{shown(r.caller, project)}:{r.line}" if r.caller else "?"
        if r.error:
            data = _('could not be read')
        elif r.cut:
            data = _('data over {mb} MB: not kept').format(mb=MAX_DATA // 1_000_000)
        elif r.data_file is not None:
            data = _('data from {path}').format(path=shown(r.data_file, project))
        elif r.data_type == "null":
            data = _('no data (Div\'s convention: the data file beside the template)')
        elif isinstance(r.data, dict):
            data = _('data: {n} key(s)').format(n=len(r.data))
        else:
            data = _('data: {type}').format(type=r.data_type)
        if r.approximate:
            data += " " + _('(approximate: some values could not be read as they were)')
        lines.append(f"  {r.label(project)} · {data} · {_('called at {where}').format(where=where)}")
    if found.skipped:
        lines.append("  " + _('{n} more not read (at most {max}).').format(n=found.skipped, max=MAX_RENDERS))
    return "\n".join(lines) + "\n"

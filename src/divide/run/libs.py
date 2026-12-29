"""The Divengine libraries a paused program uses, read through Xdebug (UI-independent).

divide's debugger is not only a PHP debugger: where the program stopped, it asks the Divengine
libraries that are loaded what they hold, and shows it in their own terms. Today that is Ways:

- with Ways 2.6 or newer, ``ways::getRegistry()``: the ways listened to, the controllers, the hooks,
  the rules and the state of the run (the current way, the executions), with each closure's file and
  line;
- with an older Ways, its public ``$__listen`` and ``$__controllers`` only (hooks and rules are
  private there).

The question is one ``eval`` in the paused frame, which only reads: ``getRegistry`` changes nothing
in Ways. A library that is not loaded at that point (``class_exists(..., false)``, so nothing is
autoloaded) is not shown.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from divide.run.dbgp import NS, DebugSession, _text

MAX_BYTES = 1024 * 1024  # one registry, as JSON
DEFAULT_MAX_DATA = "2048"  # DebugSession's own, given back after the question

# PHP: "" when Ways is not loaded; else its registry (or what an older Ways makes public) as JSON
WAYS_PROBE = (
    r"class_exists('divengine\\ways', false) ? json_encode(method_exists('divengine\\ways', 'getRegistry')"
    r" ? \divengine\ways::getRegistry()"
    r" : ['legacy' => true, 'listen' => \divengine\ways::$__listen, 'controllers' => \divengine\ways::$__controllers],"
    r" JSON_PARTIAL_OUTPUT_ON_ERROR | JSON_UNESCAPED_SLASHES) : ''"
)

_FUNCTION = re.compile(r"\bfunction\s+&?\s*([A-Za-z_]\w*)\s*\(", re.I)


@dataclass
class Place:
    file: Path
    line: int


@dataclass
class RuntimeWay:
    way: str
    method: str
    controller: str
    code: Place | None = None  # the closure, or the controller's method, when known


@dataclass
class RuntimeHook:
    controller: str
    moment: str
    code: Place | None = None


@dataclass
class RuntimeRule:
    name: str
    code: Place | None = None


@dataclass
class WaysRuntime:
    version: str | None
    legacy: bool  # an older Ways: no hooks, rules or state
    ways: list[RuntimeWay] = field(default_factory=list)
    hooks: list[RuntimeHook] = field(default_factory=list)
    rules: list[RuntimeRule] = field(default_factory=list)
    current_way: str | None = None
    executions: int | None = None
    done: list[str] = field(default_factory=list)  # the controllers run so far, in the main way


async def eval_json(session: DebugSession, expression: str, depth: int = 0, max_bytes: int = MAX_BYTES) -> object:
    """The value of ``expression`` (PHP that gives a JSON string) where the program stopped; None when
    it fails, gives no string, or its JSON was cut at ``max_bytes``."""
    await session.command("feature_set", "-n", "max_data", "-v", str(max_bytes))
    try:
        reply = await session.command("eval", "-d", str(depth), data=expression)
    finally:
        await session.command("feature_set", "-n", "max_data", "-v", DEFAULT_MAX_DATA)
    prop = reply.find("d:property", NS)
    if prop is None or reply.find("d:error", NS) is not None or prop.get("type") != "string":
        return None
    text = _text(prop)
    if not text:
        return ""
    try:
        return json.loads(text)
    except ValueError:
        return None


def _place(entry: object, base: Path) -> Place | None:
    if not isinstance(entry, dict) or not entry.get("file") or not entry.get("line"):
        return None
    path = Path(str(entry["file"]))
    return Place(path if path.is_absolute() else base / path, int(entry["line"]))


def method_line(path: Path, method: str) -> int | None:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    for number, line in enumerate(text.splitlines(), 1):
        for m in _FUNCTION.finditer(line):
            if m.group(1).lower() == method.lower():
                return number
    return None


def parse_ways(data: object, base: Path) -> WaysRuntime | None:
    """A registry (``ways::getRegistry()``, or an older Ways' public arrays) as a WaysRuntime; ``base``:
    the folder relative controller paths are read from (the script's)."""
    if not isinstance(data, dict):
        return None
    legacy = bool(data.get("legacy"))
    controllers = data.get("controllers") if isinstance(data.get("controllers"), dict) else {}
    rows: list[tuple[str, str, str]] = []
    if legacy:
        listen = data.get("listen") if isinstance(data.get("listen"), dict) else {}
        for way, methods in listen.items():
            if isinstance(methods, dict):
                for method, names in methods.items():
                    for name in names if isinstance(names, list) else []:
                        rows.append((str(way), str(method), name if isinstance(name, str) else "callable"))
    else:
        for entry in data.get("listen") or []:
            if isinstance(entry, dict):
                rows.append((str(entry.get("way", "")), str(entry.get("method", "")), str(entry.get("controller", ""))))
    out = WaysRuntime(version=data.get("version") if isinstance(data.get("version"), str) else None, legacy=legacy)
    for way, method, controller in rows:
        cid, _, action = controller.partition("@")
        found = controllers.get(cid) if isinstance(controllers, dict) else None
        code = None
        if isinstance(found, dict):
            if found.get("is_closure"):
                code = _place(found, base)
            elif found.get("path"):
                path = Path(str(found["path"]))
                path = path if path.is_absolute() else base / path
                code = Place(path, method_line(path, action or "Run") or 1)
        out.ways.append(RuntimeWay(way, method, controller, code))
    for entry in data.get("hooks") or []:
        if isinstance(entry, dict):
            out.hooks.append(RuntimeHook(str(entry.get("controller", "")), str(entry.get("moment", "")), _place(entry, base)))
    rules = data.get("rules") if isinstance(data.get("rules"), dict) else {}
    for name, entry in rules.items():
        out.rules.append(RuntimeRule(str(name), _place(entry, base)))
    state = data.get("state") if isinstance(data.get("state"), dict) else {}
    out.current_way = state.get("current_way") if isinstance(state.get("current_way"), str) else None
    out.executions = state.get("executions") if isinstance(state.get("executions"), int) else None
    done = state.get("done")
    if isinstance(done, dict):
        for controllers_done in done.values():
            if isinstance(controllers_done, dict):
                out.done += [str(k) for k in controllers_done]
    return out


async def ways_runtime(session: DebugSession, base: Path, depth: int = 0) -> WaysRuntime | None:
    """What Ways holds where the program stopped; None when Ways is not loaded or cannot be read."""
    data = await eval_json(session, WAYS_PROBE, depth)
    if not data:
        return None
    return parse_ways(data, base)

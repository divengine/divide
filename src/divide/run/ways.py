"""The ways of a project that uses Divengine Ways, read from its PHP files (never run): UI-independent.

Ways registers its control points when the program runs, so this is what the code says, not what a
run registers. It reads, with tree-sitter's PHP grammar:

- ``ways::listen(pattern, controller, properties)``: the pattern (``get://contact``, ``/home``,
  ``post-put://api/{id}``), the controller (``"home@About"``, a closure or a callable as written),
  the id and the rules given in the properties;
- ``ways::register(path)``, and the controllers whose files carry Ways' comment properties
  (``#id = home``, ``#listen = /home``, ``#listen@Contact = get://contact``, ``#rules@Contact =
  ...``), read as ``ways::getCodeProperties`` reads them;
- ``ways::hook(moment, controller, call)`` and ``ways::rule(name, rule)``.

The class is found as ``ways``, ``\\divengine\\ways`` or an alias given by ``use divengine\\ways as
W``. A pattern, a controller or a name computed at run time (``$prefix . "/x"``) cannot be known: it
is kept as written and marked ``dynamic``. What only a run can tell (the ways a loop registers, the
ways of a file included by a computed path) is for the debugger, which sees Ways' own registry.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

SKIP_DIRS = {"vendor", "node_modules", ".git", ".div", ".divide", "__pycache__"}
MOMENTS = {"DIV_WAYS_BEFORE_INCLUDE": "before include", "DIV_WAYS_BEFORE_RUN": "before run",
           "DIV_WAYS_BEFORE_OUTPUT": "before output", "DIV_WAYS_AFTER_RUN": "after run",
           "1": "before include", "2": "before run", "3": "before output", "4": "after run"}
_PROPERTY = re.compile(r"^#\s*([A-Za-z_][\w@.\-]*)\s*=(.*)$")
_FUNCTION = re.compile(r"\bfunction\s+&?\s*([A-Za-z_]\w*)\s*\(", re.I)
_NAMESPACE = re.compile(r"^\s*namespace\s+([^;{\s]+)", re.I | re.M)
ANY = "any"  # a pattern without a scheme: the method of the request it was registered in


@dataclass
class Way:
    """One pattern a controller listens to."""

    pattern: str  # as written (a dynamic one: the PHP expression)
    methods: list[str]  # GET, POST, CLI...; [ANY] without a scheme; ["*"] for the pattern "*"
    path: str  # the way, as Ways keys it: "contact", "api/{id}"
    controller: str  # "home@About", "home", "closure", or the expression
    file: str  # relative to the project, with "/"
    line: int  # 1-based, of the listen call or the #listen comment
    id: str | None = None
    rules: list[str] = field(default_factory=list)
    target_file: str | None = None  # where the controller's code is, when it is known
    target_line: int | None = None
    dynamic: bool = False  # the pattern is computed at run time
    source: str = "listen"  # "listen": a ways::listen call; "comment": a #listen property


@dataclass
class Controller:
    """A class registered through its comment properties (``#id``, ``#listen``)."""

    id: str
    class_name: str
    file: str
    line: int  # of the #id line, or of the first #listen
    properties: dict[str, str | list[str]] = field(default_factory=dict)
    registered: list[tuple[str, int]] = field(default_factory=list)  # ways::register calls naming it


@dataclass
class Hook:
    moment: str  # "before run"..., or the expression
    controller: str
    file: str
    line: int


@dataclass
class Rule:
    name: str
    file: str
    line: int


@dataclass
class Register:
    path: str
    file: str
    line: int
    dynamic: bool = False
    controller: str | None = None  # the id of the controller it registers, when found


@dataclass
class Index:
    ways: list[Way] = field(default_factory=list)
    controllers: list[Controller] = field(default_factory=list)
    hooks: list[Hook] = field(default_factory=list)
    rules: list[Rule] = field(default_factory=list)
    registers: list[Register] = field(default_factory=list)
    unreadable: list[str] = field(default_factory=list)  # files that could not be read

    @property
    def uses_ways(self) -> bool:
        return bool(self.ways or self.controllers or self.hooks or self.rules or self.registers)


def parse_pattern(pattern: str) -> tuple[list[str], str]:
    """``(methods, way)`` as ``ways::parseWay`` gives them (the way is ``host/path``, as Ways keys
    it), without a request to fill a missing scheme: that one is :data:`ANY`."""
    if pattern == "*":
        return ["*"], "/"
    scheme, sep, rest = pattern.partition("://")
    if sep:
        host, _, path = rest.partition("/")
    else:
        scheme, host, path = "", "", pattern
    methods = [m for m in scheme.upper().split("-") if m] or [ANY]
    return methods, host.lstrip("/") + "/" + path.lstrip("/")


def code_properties(text: str) -> tuple[dict[str, str | list[str]], dict[str, int], str | None]:
    """Ways' comment properties of a file (``#name = value``, repeated names become lists), the line
    each name first appears on, and the file's namespace, as ``ways::getCodeProperties`` reads them."""
    props: dict[str, str | list[str]] = {}
    lines: dict[str, int] = {}
    for number, raw in enumerate(text.splitlines(), 1):
        m = _PROPERTY.match(raw.strip())
        if not m:
            continue
        name, value = m.group(1), m.group(2).strip()
        lines.setdefault(name, number)
        if name in props:
            old = props[name]
            props[name] = (old if isinstance(old, list) else [old]) + [value]
        else:
            props[name] = value
    space = _NAMESPACE.search(text)
    return props, lines, space.group(1) if space else None


def _values(value: str | list[str] | None) -> list[str]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _method_lines(text: str) -> dict[str, int]:
    found: dict[str, int] = {}
    for number, line in enumerate(text.splitlines(), 1):
        for m in _FUNCTION.finditer(line):
            found.setdefault(m.group(1).lower(), number)
    return found


def php_files(root: Path):
    """The project's PHP files, without vendor/, node_modules/ and hidden folders."""
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
        for name in sorted(files):
            if name.lower().endswith(".php"):
                yield Path(folder) / name


def scan(root: Path | str, files=None) -> Index:
    """The ways of the project at ``root``: of ``files`` when given (paths), else of all its PHP files."""
    root = Path(root)
    index = Index()
    texts: dict[str, str] = {}
    for path in (files if files is not None else php_files(root)):
        path = Path(path)
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            index.unreadable.append(_rel(root, path))
            continue
        lowered = text.lower()
        if "ways" not in lowered and "#listen" not in lowered:
            continue
        rel = _rel(root, path)
        texts[rel] = text
        if "#listen" in lowered:
            _comment_controller(index, rel, text)
        if "ways" in lowered:
            _calls(index, rel, text)
    _link(index, root, texts)
    return index


def _rel(root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _comment_controller(index: Index, rel: str, text: str) -> None:
    props, lines, space = code_properties(text)
    listens = [k for k in props if k == "listen" or k.startswith("listen@")]
    if not listens:
        return
    class_name = Path(rel).stem
    if space:
        class_name = f"{space}\\{class_name}"
    ident = _values(props.get("id"))
    cid = ident[0] if ident else rel  # ways::register: the path when there is no #id
    first = lines.get("id") or min(lines[k] for k in listens)
    index.controllers.append(Controller(cid, class_name, rel, first, props))
    methods = _method_lines(text)
    for key in listens:
        method = key[7:].strip() if key.startswith("listen@") else "Run"
        controller = f"{cid}@{method}" if key.startswith("listen@") else cid
        rules = _values(props.get(f"rules@{method}") if key.startswith("listen@") else props.get("rules"))
        for pattern in _values(props[key]):
            ms, path = parse_pattern(pattern)
            index.ways.append(Way(pattern, ms, path, controller, rel, lines[key], id=cid, rules=list(rules),
                                  target_file=rel, target_line=methods.get(method.lower()), source="comment"))


# -- the calls, through tree-sitter ------------------------------------------------------------------

def _parser():
    from divide.lang import php as php_lang

    found = php_lang.grammar()
    if found is None:
        return None
    from tree_sitter import Parser

    return Parser(found[0])  # type: ignore[arg-type]


def _calls(index: Index, rel: str, text: str) -> None:
    parser = _parser()
    if parser is None:
        return
    source = text.encode("utf-8")
    tree = parser.parse(source)

    def txt(node) -> str:
        return source[node.start_byte:node.end_byte].decode("utf-8", "replace")

    names = {"ways", "divengine\\ways", "\\divengine\\ways"}

    def aliases(node) -> None:
        if node.type == "namespace_use_declaration":
            prefix = ""
            for child in node.named_children:
                if child.type == "namespace_name":
                    prefix = txt(child).strip("\\") + "\\"
                elif child.type in ("namespace_use_clause", "namespace_use_group"):
                    clauses = [child] if child.type == "namespace_use_clause" else \
                        [c for c in child.named_children if c.type == "namespace_use_clause"]
                    for clause in clauses:
                        parts = [c for c in clause.named_children if c.type in ("qualified_name", "name")]
                        if not parts:
                            continue
                        full = (prefix + txt(parts[0])).strip("\\").lower()
                        if full == "divengine\\ways":
                            names.add((txt(parts[1]) if len(parts) > 1 else "ways").lower())
            return
        for child in node.named_children:
            aliases(child)

    aliases(tree.root_node)

    def string(node) -> str | None:
        """The value of a literal string, or None when it is computed."""
        if node is None:
            return None
        if node.type == "argument":
            node = node.named_children[-1] if node.named_children else None
            return string(node)
        if node.type in ("string", "encapsed_string"):
            parts = node.named_children
            if all(p.type in ("string_content", "string_value", "escape_sequence") for p in parts):
                return "".join(txt(p) for p in parts)
        return None

    def value_of(arg) -> object:
        """A literal value: a string, a list of strings, an array as a dict; None when computed."""
        node = arg.named_children[-1] if arg.type == "argument" and arg.named_children else arg
        literal = string(node)
        if literal is not None:
            return literal
        if node.type == "array_creation_expression":
            items: dict = {}
            seq: list = []
            for element in node.named_children:
                if element.type != "array_element_initializer":
                    continue
                parts = element.named_children
                if len(parts) == 2:
                    key = string(parts[0])
                    if key is None and parts[0].type == "class_constant_access_expression":
                        key = txt(parts[0]).split("::")[-1]
                        key = {"PROPERTY_ID": "id", "PROPERTY_RULES": "rules"}.get(key, key)
                    items[key if key is not None else txt(parts[0])] = value_of(parts[1])
                elif len(parts) == 1:
                    seq.append(value_of(parts[0]))
            return items if items else seq
        return None

    def visit(node) -> None:
        if node.type == "scoped_call_expression":
            scope = node.child_by_field_name("scope")
            name = node.child_by_field_name("name")
            if scope is not None and name is not None and txt(scope).lower() in names:
                _call(txt(name).lower(), node)
        for child in node.named_children:
            visit(child)

    def _call(method: str, node) -> None:
        arguments = node.child_by_field_name("arguments")
        args = [a for a in arguments.named_children if a.type == "argument"] if arguments is not None else []
        line = node.start_point[0] + 1
        if method == "listen" and len(args) >= 2:
            literal = string(args[0])
            pattern = literal if literal is not None else txt(args[0])
            ms, path = parse_pattern(literal) if literal is not None else ([], "")
            target = args[1].named_children[-1] if args[1].named_children else args[1]
            controller = string(args[1])
            target_line = None
            if controller is None:
                if target.type in ("anonymous_function", "arrow_function", "anonymous_function_creation_expression"):
                    controller, target_line = "closure", target.start_point[0] + 1
                else:
                    controller = txt(args[1])
            way = Way(pattern, ms, path, controller, rel, line, dynamic=literal is None,
                      target_file=rel if target_line else None, target_line=target_line)
            if len(args) >= 3:
                props = value_of(args[2])
                if isinstance(props, str):
                    way.id = props
                elif isinstance(props, dict):
                    ident = props.get("id")
                    way.id = ident if isinstance(ident, str) else None
                    rules = props.get("rules")
                    way.rules = [rules] if isinstance(rules, str) else \
                        [r for r in rules if isinstance(r, str)] if isinstance(rules, list) else []
            index.ways.append(way)
        elif method == "register" and args:
            literal = string(args[0])
            index.registers.append(Register(literal if literal is not None else txt(args[0]), rel, line,
                                            dynamic=literal is None))
        elif method == "hook" and len(args) >= 2:
            moment = txt(args[0]).strip().lstrip("\\")
            controller = string(args[1])
            index.hooks.append(Hook(MOMENTS.get(moment, moment),
                                    controller if controller is not None else txt(args[1]), rel, line))
        elif method == "rule" and args:
            literal = string(args[0])
            index.rules.append(Rule(literal if literal is not None else txt(args[0]), rel, line))

    visit(tree.root_node)


def _link(index: Index, root: Path, texts: dict[str, str]) -> None:
    """Ties ``register`` calls to the controllers they name, and string controllers to their code."""
    by_file = {c.file: c for c in index.controllers}
    by_id = {c.id: c for c in index.controllers}
    for reg in index.registers:
        if reg.dynamic:
            continue
        candidates = [(Path(reg.file).parent / reg.path), root / reg.path]
        for candidate in candidates:
            rel = _rel(root, Path(os.path.normpath(candidate)))
            if rel in by_file:
                reg.controller = by_file[rel].id
                by_file[rel].registered.append((reg.file, reg.line))
                break
    lines_of: dict[str, dict[str, int]] = {}
    for way in index.ways:
        if way.target_file:
            continue
        cid, _, method = way.controller.partition("@")
        controller = by_id.get(cid)
        if controller is None:
            continue
        way.target_file = controller.file
        methods = lines_of.setdefault(controller.file, _method_lines(texts.get(controller.file, "")))
        way.target_line = methods.get((method or "Run").lower())

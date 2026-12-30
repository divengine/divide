"""Help with Divengine Nodes while writing PHP (UI-independent): checks and completion.

Read with tree-sitter's PHP grammar, in a file that names Nodes (``divengine\\nodes``, or a
``use`` of it). Nothing is run.

**Checks** (:func:`check`):

- a ``DIV_NODES_TRIGGER_BEFORE_ADD`` trigger whose function returns nothing: Nodes saves what a
  before-add trigger returns, and takes nothing (null) as a refusal, so every ``addNode`` is silently
  cancelled (``addNode`` returns ``DIV_NODES_ROLLBACK_TRANSACTION``);
- a ``where`` of ``getNodes``, ``getCount``, ``delNodes`` or ``getRecursiveNodes`` that is not PHP:
  Nodes replaces each ``{field}`` with the node's value and runs the text with ``eval()``.

**Completion** (:func:`complete`), inside a string:

- a schema, where Nodes takes one (``new nodes('...')``, ``addNode($node, $id, '...')``...): the schemas
  of the project's databases (:mod:`divide.run.nodesdb`);
- the keys of the parameters of ``getNodes``, ``getCount``, ``delNodes`` (``where``, ``order``,
  ``limit``...) and of ``addReference`` (``schema``, ``property``, ``foreign_schema``...);
- a field after ``{`` in a ``where``, or as the ``order``: the fields of the nodes stored in that
  schema (the call's own schema, or the one its ``nodes`` object was made with in this file).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from divide.i18n import _
from divide.lang.div.diagnostics import Diagnostic
from turboframe.ui.completion import Completion, CompletionResult

# the parameter that names the schema, by method (0 is the first argument)
SCHEMA_ARG = {
    "setSchema": 0, "addSchema": 0, "delSchema": 0, "existsSchema": 0, "getReferences": 0, "getIds": 0,
    "getStats": 0, "reStats": 0, "getSchemas": 0, "renameSchema": 1,
    "getNode": 1, "existsNode": 1, "delNode": 1, "getNodes": 1, "getCount": 1, "delNodes": 1, "forEachNode": 1,
    "setNode": 2, "putNode": 2, "addNode": 2, "renameNode": 2, "setNodeID": 2,
}
QUERY_METHODS = ("getNodes", "getCount", "delNodes", "getRecursiveNodes")
QUERY_KEYS = {
    "where": _("a PHP condition; {field} is the node's value, {id} its id"),
    "order": _("the field to sort by"),
    "order_asc": _("true: ascending (the default)"),
    "offset": _("how many to skip"),
    "limit": _("at most this many"),
    "fields": _("\"*\" (the default)"),
}
REFERENCE_KEYS = {
    "schema": _("the schema whose nodes point (default: the instance's)"),
    "property": _("the property that holds the other node's id"),
    "foreign_schema": _("the schema pointed to (default: the instance's)"),
    "update_cascade": _("true: a renamed id is followed (the default)"),
    "delete_cascade": _("true: deleting the node deletes those pointing to it (the default); false: their property becomes null"),
}
TRIGGERS = ("DIV_NODES_TRIGGER_BEFORE_ADD", "__trigger_before_add")
_PLACEHOLDER = re.compile(r"\{(\w+)\}")
_NAMES = re.compile(r"divengine\\{1,2}nodes\b|\bnodes\s*\(", re.I)


def uses_nodes(text: str) -> bool:
    return "nodes" in text and _NAMES.search(text) is not None


_PARSER = None


def _parser():
    global _PARSER
    if _PARSER is None:
        from divide.run.ways import _parser as ways_parser
        _PARSER = ways_parser() or False
    return _PARSER or None


@dataclass
class _Source:
    text: str
    data: bytes
    tree: object

    def char(self, byte: int) -> int:
        """A byte offset of ``data`` as a character offset of ``text``."""
        return len(self.data[:byte].decode("utf-8", "replace"))

    def byte(self, char: int) -> int:
        return len(self.text[:char].encode("utf-8"))

    def of(self, node) -> str:
        return self.data[node.start_byte:node.end_byte].decode("utf-8", "replace")


def _parse(text: str) -> _Source | None:
    parser = _parser()
    if parser is None:
        return None
    data = text.encode("utf-8")
    return _Source(text, data, parser.parse(data))


def _walk(node):
    yield node
    for child in node.children:
        yield from _walk(child)


def _args(call) -> list:
    arguments = call.child_by_field_name("arguments")
    if arguments is None:  # new nodes(...): not a field there
        arguments = next((c for c in call.named_children if c.type == "arguments"), None)
    if arguments is None:
        return []
    return [a for a in arguments.named_children if a.type == "argument"]


def _value(arg):
    """The expression of an argument (named arguments keep theirs last)."""
    return arg.named_children[-1] if arg.named_children else None


def _string(src: _Source, node) -> tuple[str, int, int] | None:
    """A literal string with no interpolation: (its text, start, end of the text inside the quotes, in bytes)."""
    if node is None or node.type not in ("string", "encapsed_string"):
        return None
    if node.type == "encapsed_string" and any(c.type not in ('"', "string_content", "string_value", "escape_sequence")
                                              for c in node.children):
        return None
    start, end = node.start_byte + 1, node.end_byte - 1
    if end < start:
        return None
    return src.data[start:end].decode("utf-8", "replace"), start, end


def _method(call) -> str | None:
    if call.type not in ("member_call_expression", "nullsafe_member_call_expression"):
        return None
    name = call.child_by_field_name("name")
    return name.text.decode() if name is not None and name.type == "name" else None


def _is_new_nodes(node) -> bool:
    if node.type != "object_creation_expression":
        return False
    for child in node.named_children:
        if child.type in ("name", "qualified_name"):
            return child.text.decode().lstrip("\\").lower() in ("nodes", "divengine\\nodes")
    return False


def _returns_value(body) -> bool:
    """Whether a function body returns a value somewhere (not counting functions inside it)."""
    for child in body.named_children:
        if child.type in ("anonymous_function", "arrow_function", "function_definition", "class_declaration"):
            continue
        if child.type == "return_statement" and child.named_children:
            return True
        if _returns_value(child):
            return True
    return False


def _where_problem(expression: str) -> str | None:
    """None when ``expression``, with its placeholders as Nodes puts them, is PHP."""
    code = _PLACEHOLDER.sub(lambda m: "$id" if m.group(1) == "id" else f'$vars["{m.group(1)}"]', expression)
    parser = _parser()
    if parser is None or not code.strip():
        return None if code.strip() else "empty"
    tree = parser.parse(f"<?php $r = {code};".encode("utf-8"))
    return "syntax" if tree.root_node.has_error else None


def check(text: str) -> list[Diagnostic]:
    """Nodes' own mistakes in a PHP file (see the module's text)."""
    if not uses_nodes(text):
        return []
    src = _parse(text)
    if src is None:
        return []
    found: list[Diagnostic] = []
    for node in _walk(src.tree.root_node):
        method = _method(node)
        if method == "addTrigger":
            args = _args(node)
            if len(args) >= 2:
                event, function = _value(args[0]), _value(args[1])
                event_text = src.of(event).strip("'\"") if event is not None else ""
                if event_text in TRIGGERS and function is not None and function.type == "anonymous_function":
                    body = function.child_by_field_name("body")
                    if body is not None and not _returns_value(body):
                        keyword = function.children[0]
                        found.append(Diagnostic(
                            src.char(keyword.start_byte), src.char(keyword.end_byte), "warning",
                            _("This before-add trigger returns nothing: Nodes takes that as a refusal and every "
                              "addNode is cancelled. Return the node (changed or not), or "
                              "DIV_NODES_ROLLBACK_TRANSACTION to refuse it.")))
        elif method in QUERY_METHODS:
            args = _args(node)
            params = _value(args[0]) if args else None
            if params is not None and params.type == "array_creation_expression":
                for key, value in _pairs(src, params):
                    if key != "where":
                        continue
                    literal = _string(src, value)
                    if literal is None:
                        continue
                    problem = _where_problem(literal[0])
                    if problem is not None:
                        found.append(Diagnostic(
                            src.char(value.start_byte), src.char(value.end_byte), "error",
                            _("This where is empty: Nodes runs it with eval().") if problem == "empty" else
                            _("This where is not valid PHP: Nodes replaces each {field} with the node's value "
                              "and runs it with eval().")))
    return found


def _pairs(src: _Source, array) -> list[tuple[str | None, object]]:
    """The (string key, value node) pairs of an array literal."""
    out = []
    for element in array.named_children:
        if element.type != "array_element_initializer":
            continue
        parts = element.named_children
        if len(parts) == 2:
            key = _string(src, parts[0])
            out.append((key[0] if key else None, parts[1]))
        elif len(parts) == 1:
            out.append((None, parts[0]))
    return out


@dataclass
class Context:
    """What the string under the cursor is, for Nodes."""

    kind: str  # schema, query-key, reference-key, field
    start: int  # where the completed word starts (characters)
    prefix: str
    schema: str | None = None  # for a field: the schema whose nodes have it


def context(text: str, offset: int) -> Context | None:
    """The Nodes context at ``offset`` (in a string), or None."""
    if not uses_nodes(text):
        return None
    src = _parse(text)
    if src is None:
        return None
    at = src.byte(offset)
    node = src.tree.root_node.descendant_for_byte_range(at, at)
    # up to the string that holds the cursor (its content, or a quote)
    while node is not None and node.type not in ("string", "encapsed_string"):
        if node.type in ("expression_statement", "compound_statement", "program"):
            return None
        node = node.parent
    literal = _string(src, node)
    if literal is None or not (literal[1] <= at <= literal[2]):
        return None
    inside = src.data[literal[1]:at].decode("utf-8", "replace")
    parent = node.parent
    # a key or a value of an array element
    if parent is not None and parent.type == "array_element_initializer":
        parts = parent.named_children
        array = parent.parent
        call = array.parent.parent.parent if array is not None and array.parent is not None and array.parent.parent is not None else None
        method = _method(call) if call is not None else None
        is_key = (len(parts) == 2 and parts[0] == node) or len(parts) == 1  # a key still without its value
        if method in QUERY_METHODS + ("addReference",) and is_key:
            kind = "reference-key" if method == "addReference" else "query-key"
            return Context(kind, offset - len(inside), inside)
        if method in QUERY_METHODS and len(parts) == 2 and parts[1] == node:
            key = _string(src, parts[0])
            schema = _call_schema(src, call)
            if key and key[0] == "where":
                brace = inside.rfind("{")
                if brace >= 0 and "}" not in inside[brace:]:
                    word = inside[brace + 1:]
                    return Context("field", offset - len(word), word, schema)
                return None
            if key and key[0] == "order":
                return Context("field", offset - len(inside), inside, schema)
        if method == "addReference" and len(parts) == 2 and parts[1] == node:
            key = _string(src, parts[0])
            if key and key[0] in ("schema", "foreign_schema"):
                return Context("schema", offset - len(inside), inside)
        return None
    # a schema argument
    if parent is not None and parent.type == "argument":
        arguments = parent.parent
        call = arguments.parent if arguments is not None else None
        if call is None:
            return None
        args = [a for a in arguments.named_children if a.type == "argument"]
        index = args.index(parent) if parent in args else -1
        if _is_new_nodes(call) and index == 0:
            return Context("schema", offset - len(inside), inside)
        method = _method(call)
        if method is not None and SCHEMA_ARG.get(method) == index:
            return Context("schema", offset - len(inside), inside)
    return None


def _call_schema(src: _Source, call) -> str | None:
    """The schema a query reads: its own schema argument, else what its object was made with in this file."""
    method = _method(call)
    args = _args(call)
    index = SCHEMA_ARG.get(method or "", -1)
    if 0 <= index < len(args):
        literal = _string(src, _value(args[index]))
        if literal is not None:
            return literal[0]
    target = call.child_by_field_name("object")
    if target is None or target.type != "variable_name":
        return None
    name = src.of(target)
    made = None
    for node in _walk(src.tree.root_node):
        if node.start_byte >= call.start_byte:
            break
        if node.type == "assignment_expression":
            left, right = node.child_by_field_name("left"), node.child_by_field_name("right")
            if left is not None and src.of(left) == name and right is not None and _is_new_nodes(right):
                ctor = _args(right)
                literal = _string(src, _value(ctor[0])) if ctor else None
                made = literal[0] if literal else None
        elif _method(node) == "setSchema":
            target2 = node.child_by_field_name("object")
            if target2 is not None and src.of(target2) == name:
                args2 = _args(node)
                literal = _string(src, _value(args2[0])) if args2 else None
                made = literal[0] if literal else made
    return made


def complete(text: str, offset: int, schemas: list[str], fields_of) -> CompletionResult | None:
    """Nodes' completion at ``offset``; ``schemas`` the project's schema paths, ``fields_of(schema)`` the
    fields of its stored nodes (``None`` schema: of all of them)."""
    found = context(text, offset)
    if found is None:
        return None
    if found.kind == "schema":
        names = [(s, _("schema")) for s in sorted(set(schemas))]
    elif found.kind == "query-key":
        names = list(QUERY_KEYS.items())
    elif found.kind == "reference-key":
        names = list(REFERENCE_KEYS.items())
    else:
        detail = _("field of {schema}").format(schema=found.schema) if found.schema else _("field")
        names = [(f, detail) for f in fields_of(found.schema)]
        if found.kind == "field" and "{" in text[max(0, found.start - 1):found.start]:
            names = [("id", _("the node's id"))] + names
    items = [Completion(name, name + ("}" if found.kind == "field" and text[found.start - 1:found.start] == "{" else ""),
                        detail) for name, detail in names if name.lower().startswith(found.prefix.lower())]
    return CompletionResult(found.start, found.prefix, items, "nodes")


def project_schemas(root: Path) -> list[str]:
    """The schema paths of the project's Nodes databases."""
    from divide.run import nodesdb

    return [path for db in nodesdb.find_databases(root) for path in project_schemas_of(db)]


def project_fields(root: Path, schema: str | None, sample: int = 50) -> list[str]:
    """The fields of the nodes stored in ``schema`` (every schema when None), from up to ``sample`` nodes each."""
    from divide.run import nodesdb, phpser

    names: dict[str, None] = {}
    for db in nodesdb.find_databases(root):
        folders = [schema] if schema else project_schemas_of(db)
        for path in folders:
            for node_id in nodesdb.node_ids(db / path)[:sample]:
                try:
                    value = nodesdb.read_node(db, path, node_id)
                except (OSError, nodesdb.NodesError, phpser.PhpSerializeError):
                    continue
                keys = value.keys() if isinstance(value, dict) else \
                    value.properties.keys() if isinstance(value, phpser.PhpObject) else ()
                for key in keys:
                    if "\0" not in key:
                        names.setdefault(key, None)
    return list(names)


def project_schemas_of(db: Path) -> list[str]:
    from divide.run import nodesdb

    out: list[str] = []
    stack = [nodesdb.schemas(db)]
    while stack:
        schema = stack.pop()
        if schema.path:
            out.append(schema.path)
        stack.extend(schema.children)
    return out

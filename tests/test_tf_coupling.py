"""divide on TurboFrame's public API (D2): no private name imported, no import *, and the private members divide
still uses from its subclasses of TurboFrame's classes are the known ones below, each waiting for a public way.

A new private dependency fails here. When TurboFrame offers a public way for one of KNOWN, divide moves to it and
the entry goes; an entry no longer used fails too, so the list stays true."""
from __future__ import annotations

import ast
import importlib
import inspect
import pkgutil
import textwrap
from functools import cache
from pathlib import Path

import divide

SRC = Path(divide.__file__).resolve().parent

# member -> what divide does with it, and the public way it waits for (docs/software-architecture.md,
# "TurboFrame's public API").
KNOWN = {
    # DivEditor: a Div template completes, colours and marks itself on CodeEditor's machinery
    "_path": "DivEditor keeps its path before it is in a window, as CodeEditor does (a public path setter that does "
             "not change the language)",
    "_caret_index": "DivEditor's Div completion: the caret's offset (a public caret offset)",
    "_typed": "DivEditor's Div completion follows typing (a public completion provider hook)",
    "_completion_pending": "DivEditor's Div completion follows typing (a public completion provider hook)",
    "_popup": "DivEditor's Div completion reads the list shown (a public completion provider hook)",
    "_schedule_completion": "DivEditor's Div completion follows typing (a public completion provider hook)",
    "_refresh_completion": "DivEditor's Div completion follows typing (a public completion provider hook)",
    "_diagnostic_spans": "DivEditor draws Div's diagnostics again after each lexing (a public redraw of marks and "
                         "diagnostics after the text changed)",
    "_mark_spans": "DivEditor draws its marks again after each lexing (the same public redraw)",
    "_spans": "DivEditor draws diagnostics and marks again after each lexing (the same public redraw)",
    # ForgeWindow: a GitWindow of its own (pull requests and issues)
    "_folded": "ForgeWindow opens its sections as the user left them, as GitWindow does (a public is_folded(key))",
    # the app
    "_show_editor": "open_file for a file not there yet: raise its window and focus the editor (a public show_editor)",
    "_git_remote": "a pull request pushes its branch first and waits for the push (a public awaitable push)",
}


def modules():
    for info in pkgutil.walk_packages([str(SRC)], "divide."):
        if info.name.endswith("__main__"):
            continue
        yield importlib.import_module(info.name)


def tf(cls) -> bool:
    return cls.__module__.split(".")[0] == "turboframe"


@cache
def privates_of(cls) -> frozenset[str]:
    """The private members a TurboFrame class defines: its methods and the ``self._x`` it assigns."""
    try:
        tree = ast.parse(textwrap.dedent(inspect.getsource(cls)))
    except (OSError, TypeError):
        return frozenset()
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("_"):
            names.add(node.name)
        elif (isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store) and isinstance(node.value, ast.Name)
              and node.value.id == "self" and node.attr.startswith("_")):
            names.add(node.attr)
    return frozenset(n for n in names if not n.startswith("__"))


def private_uses() -> dict[str, set[str]]:
    """TurboFrame private member -> where divide's code uses or overrides it (``self._x``, or a method of the same
    name), in a class that has the TurboFrame class defining it in its MRO; the app's mixins are read with the
    app's MRO. An override counts: a private method TurboFrame renames would silently stop being called."""
    from divide.app import Divide
    app_tf = {c for c in Divide.__mro__ if tf(c)}
    found: dict[str, set[str]] = {}
    seen = set()
    for module in modules():
        for _name, cls in inspect.getmembers(module, inspect.isclass):
            if cls in seen or not cls.__module__.startswith("divide"):
                continue
            seen.add(cls)
            bases = {c for c in cls.__mro__ if tf(c)} | (app_tf if cls in Divide.__mro__ else set())
            theirs = set().union(*(privates_of(c) for c in bases)) if bases else set()
            if not theirs:
                continue
            for name in set(vars(cls)) & theirs:  # overridden
                found.setdefault(name, set()).add(f"{cls.__module__}.{cls.__qualname__}")
            try:
                tree = ast.parse(textwrap.dedent(inspect.getsource(cls)))
            except (OSError, TypeError):
                continue
            for node in ast.walk(tree):
                if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "self"
                        and node.attr in theirs):
                    found.setdefault(node.attr, set()).add(f"{cls.__module__}.{cls.__qualname__}")
    return found


def test_no_private_name_is_imported_from_turboframe_and_nothing_with_a_star():
    problems = []
    for path in SRC.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "turboframe":
                if any(part.startswith("_") for part in node.module.split(".")):
                    problems.append(f"{path.name}:{node.lineno} from {node.module}")
                for alias in node.names:
                    if alias.name == "*" or alias.name.startswith("_"):
                        problems.append(f"{path.name}:{node.lineno} {alias.name} from {node.module}")
            elif isinstance(node, ast.Import):
                problems += [f"{path.name}:{node.lineno} import {a.name}" for a in node.names
                             if a.name.split(".")[0] == "turboframe" and any(p.startswith("_") for p in a.name.split("."))]
    assert problems == []


def test_the_private_members_divide_uses_are_the_known_ones_and_only_those():
    uses = private_uses()
    new = {name: sorted(where) for name, where in uses.items() if name not in KNOWN}
    assert new == {}, "a new dependency on TurboFrame's private members: use a public way, or ask TurboFrame for one"
    gone = sorted(set(KNOWN) - set(uses))
    assert gone == [], "no longer used: take it out of KNOWN"


def test_the_git_modules_name_what_they_give():
    """divide.run.git and divide.ui.git re-export TurboFrame's names one by one, and give all they say."""
    from divide.run import git
    from divide.ui import git as gitui
    for module in (git, gitui):
        assert module.__all__ and all(hasattr(module, name) for name in module.__all__)

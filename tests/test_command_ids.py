"""Every command divide can receive has a number of its own, across divide and TurboFrame.

A command is a number: two commands with the same number run each other, whichever window sends it
(the project window's Paste once had the number of Tools > Composer packages). Message boxes end on
textual-vision's standard commands (Yes, No, OK...), and divide names those for what a box asks
(``CM_FN_OPEN = Command.YES``): such names are aliases of one command, not two commands.
"""

import importlib
import pkgutil

import divide
import turboframe
from textual_vision.constants import Command

ENTRY_POINTS = (".__main__", ".http", ".stdio")  # modules that start something when imported, not commands
HOOKS = ".pyinstaller."  # TurboFrame's PyInstaller hooks, run inside a packaged binary


def _standard() -> set[int]:
    return {int(value) for name, value in vars(Command).items() if not name.startswith("_") and isinstance(value, int)}


def _commands() -> dict[int, set[str]]:
    standard = _standard()
    found: dict[int, set[str]] = {}
    for package in (divide, turboframe):
        for info in pkgutil.walk_packages(package.__path__, package.__name__ + "."):
            if info.name.endswith(ENTRY_POINTS) or HOOKS in info.name:
                continue
            try:
                module = importlib.import_module(info.name)
            except ImportError:  # an optional extra of TurboFrame divide does not install
                continue
            for name, value in vars(module).items():
                if name.startswith("CM_") and isinstance(value, int) and not isinstance(value, bool) \
                        and int(value) not in standard:
                    found.setdefault(int(value), set()).add(name)
    return found


def test_no_two_commands_share_a_number():
    # The same name re-exported by several modules is one command; two names on one number are two.
    shared = {number: sorted(names) for number, names in _commands().items() if len(names) > 1}
    assert shared == {}, shared


def test_the_scan_sees_divide_and_turboframe():
    numbers = _commands()
    names = set().union(*numbers.values())
    assert {"CM_DS_TRUST", "CM_LSP_BROWSE"} <= names  # divide's
    assert {"CM_TREE_PASTE", "CM_BROWSE"} <= names  # TurboFrame's

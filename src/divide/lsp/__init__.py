"""Language servers: completion, hover, definitions and diagnostics from tools
written for each language (phpactor, intelephense...), through the Language
Server Protocol.

The client is TurboFrame's (``turboframe.lsp.session``, on pygls; divide's
session is ``divide.lsp.client``); this module knows divide's servers
(``SERVERS``) and finds their commands, a ``.phar`` given as the program
running with php.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from turboframe.lsp import from_snippet, line_starts, plain_markup, to_offset, to_position  # noqa: F401  (the protocol's helpers)
from turboframe.lsp.session import ServerSpec
from turboframe.lsp.session import find_command as _find_command
from turboframe.ui.lsp import AUTO, OFF  # noqa: F401  (the settings' choices)

SERVERS: tuple[ServerSpec, ...] = (
    ServerSpec("phpactor", ("phpactor", "language-server"), language="php",
               project_bins=("vendor/bin/phpactor",), url="https://phpactor.readthedocs.io"),
    ServerSpec("intelephense", ("intelephense", "--stdio"), language="php",
               project_bins=("node_modules/.bin/intelephense",), url="https://intelephense.com"),
)


def servers_for(language: str) -> list[ServerSpec]:
    return [s for s in SERVERS if s.language == language]


def spec(name: str) -> ServerSpec | None:
    return next((s for s in SERVERS if s.name == name), None)


def phar_command(server: ServerSpec, override: list[str]) -> list[str] | None:
    """The user's command when its program is a ``.phar``: php runs it (None: no php, or no such file)."""
    program, rest = override[0], list(override[1:]) or list(server.command[1:])
    php = shutil.which("php")
    return [php, program, *rest] if php and Path(program).is_file() else None


def find_command(server: ServerSpec, root: Path, override: list[str] | None = None) -> list[str] | None:
    """The command line of ``server``: the user's, else the project's copy, else the PATH's (TurboFrame's
    ``find_command``). A ``.phar`` given as the program runs with php."""
    if override and override[0].endswith(".phar"):
        return phar_command(server, override)
    return _find_command(server, root, override)

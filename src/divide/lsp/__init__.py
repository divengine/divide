"""Language servers: completion, hover, definitions and diagnostics from tools
written for each language (phpactor, intelephense…), through the Language
Server Protocol.

divide is the client (``divide.lsp.client``, on pygls); this module knows the
servers (``SERVERS``), finds their commands and converts between the
protocol's positions and the editor's text offsets.
"""

from __future__ import annotations

from turboframe.lsp import from_snippet, line_starts, plain_markup, to_offset, to_position  # noqa: F401  (the protocol's helpers)

import shutil
from dataclasses import dataclass, field
from pathlib import Path

AUTO = "auto"
OFF = "off"


@dataclass(frozen=True)
class ServerSpec:
    name: str
    language: str  # divide.lang name
    command: tuple[str, ...]  # program and arguments; the program is looked for
    project_bins: tuple[str, ...] = ()  # where a project may carry it
    url: str = ""
    init_options: dict = field(default_factory=dict)


SERVERS: tuple[ServerSpec, ...] = (
    ServerSpec(
        "phpactor", "php", ("phpactor", "language-server"),
        project_bins=("vendor/bin/phpactor",),
        url="https://phpactor.readthedocs.io",
    ),
    ServerSpec(
        "intelephense", "php", ("intelephense", "--stdio"),
        project_bins=("node_modules/.bin/intelephense",),
        url="https://intelephense.com",
    ),
)


def servers_for(language: str) -> list[ServerSpec]:
    return [s for s in SERVERS if s.language == language]


def spec(name: str) -> ServerSpec | None:
    return next((s for s in SERVERS if s.name == name), None)


def find_command(server: ServerSpec, root: Path, override: list[str] | None = None) -> list[str] | None:
    """The command line of ``server``: the user's, else the project's copy, else the PATH's.

    A ``.phar`` given as the program runs with php."""
    if override:
        program, rest = override[0], list(override[1:]) or list(server.command[1:])
        if program.endswith(".phar"):
            php = shutil.which("php")
            return [php, program, *rest] if php and Path(program).is_file() else None
        found = program if Path(program).is_file() else shutil.which(program)
        return [found, *rest] if found else None
    for rel in server.project_bins:
        candidate = root / rel
        if candidate.is_file():
            return [str(candidate), *server.command[1:]]
    found = shutil.which(server.command[0])
    return [found, *server.command[1:]] if found else None

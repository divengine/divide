"""Language servers in the IDE: which one runs, its documents, its answers.

``LspMixin`` is TurboFrame's (``turboframe.ui.lsp``). A server starts when the
first file of its language opens (a spinner turns meanwhile) and learns about
every change; its diagnostics join the language's own checker in the editor
and the Messages window, its completions fill the completion list, Ctrl+F1
shows its hover in a box under the cursor and Ctrl+Enter goes to its
definitions. divide gives its servers (``divide.lsp.SERVERS``), where they work
(the project), the PHP call a signature is about, the PHP open tags a hover
drops, and what is said when there is no server.

``ServersDialog`` is Options > Language servers: automatic, a given server
or none, and the command to run it when it is not in the project or the PATH.
"""

from __future__ import annotations

from divide.i18n import _

import re
from pathlib import Path

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.widgets import Static
from textual_vision.button import Button
from textual_vision.cluster import RadioButtons
from textual_vision.constants import Command
from textual_vision.input_line import InputLine
from textual_vision.label import Label
from turboframe.lsp import clean_hover as _clean_hover
from turboframe.ui.lsp import LspMixin as _LspMixin

from divide import config, lsp
from divide.lang import php as php_lang
from divide.lsp.client import DivideSession
from divide.ui.dialogs import TVDialog, browse_into

CM_LSP_BROWSE = Command.USER + 101


def lsp_settings() -> tuple[dict[str, str], dict[str, list[str]]]:
    """(choice per language, command per server) from the config."""
    data = config.load()
    choice = data.get("lsp") if isinstance(data.get("lsp"), dict) else {}
    commands = data.get("lsp_commands") if isinstance(data.get("lsp_commands"), dict) else {}
    return dict(choice), {k: list(v) for k, v in commands.items() if isinstance(v, list) and v}


def clean_hover(text: str) -> str:
    """A hover as text: PHP open tags out (divide's), then TurboFrame's cleaning (fences, headings, rules,
    escapes, blank runs)."""
    return _clean_hover(re.sub(r"<\?php\s*", "", text))


class LspMixin(_LspMixin):
    """Language servers (mixed into the Divide app)."""

    LSP_SERVERS = lsp.SERVERS
    lsp_store = config
    lsp_session_class = DivideSession
    LSP_SIGILS = "$"  # a PHP variable's name starts with it
    LSP_TRIGGERS = "$>:\\"  # $, ->, ::, a namespace's \

    def lsp_settings(self) -> tuple[dict[str, str], dict[str, list[str]]]:
        """The config's choices; a ``.phar`` the user gave as a server's program runs with php."""
        choice, commands = super().lsp_settings()
        for name, command in list(commands.items()):
            server = lsp.spec(name)
            if server is not None and command[0].endswith(".phar"):
                found = lsp.phar_command(server, command)
                if found is None:
                    commands.pop(name)
                else:
                    commands[name] = found
        return choice, commands

    def lsp_root(self, editor) -> Path | None:
        return self.root  # type: ignore[attr-defined]  # the project, else the files' folder

    def lsp_in_call(self, editor) -> bool:
        offset = editor.document.get_index_from_location(editor.selection.end)
        return php_lang.in_parentheses(editor.text, offset)

    def lsp_clean(self, text: str) -> str:
        return clean_hover(text)

    def lsp_no_server_message(self, editor) -> str:
        choice, _commands = self.lsp_settings()
        if choice.get(editor.language or "") == lsp.OFF:
            return _('no language server (Options > Language servers)')
        names = " or ".join(s.name for s in self.lsp_servers_for(editor.language))
        return _('no language server: install {names}, or set one in Options > Language servers').format(names=names)

    def lsp_has_server(self, editor) -> bool:
        """A server would serve ``editor``'s file (installed, not turned off): Ctrl+F1 and Ctrl+Enter ask it."""
        return self.lsp_wants(editor) and self.lsp_server_for(editor) is not None

    async def choose_servers(self, language: str = "php") -> None:
        dialog = ServersDialog(language, self.root)  # type: ignore[attr-defined]
        if await self.run_dialog(dialog) != Command.OK:  # type: ignore[attr-defined]
            return
        data = config.load()
        choice = data.get("lsp") if isinstance(data.get("lsp"), dict) else {}
        commands = data.get("lsp_commands") if isinstance(data.get("lsp_commands"), dict) else {}
        choice[language] = dialog.choice
        if dialog.choice not in (lsp.AUTO, lsp.OFF):
            if dialog.command:
                commands[dialog.choice] = dialog.command
            else:
                commands.pop(dialog.choice, None)
        data["lsp"], data["lsp_commands"] = choice, commands
        config.save(data)
        await self.lsp_stop()
        for win in self.editor_windows():  # type: ignore[attr-defined]
            win.editor.set_diagnostics([])
            if win.editor.lang == language:
                self.lsp_changed(win)
        self.update_status()  # type: ignore[attr-defined]


class ServersDialog(TVDialog):
    """Options > Language servers: which server runs for a language."""

    DEFAULT_CSS = """
    ServersDialog { width: 70; height: 19; }
    ServersDialog InputLine { width: 1fr; }
    ServersDialog Cluster { width: 1fr; margin-bottom: 1; }
    ServersDialog .dlg-hint { color: $text-muted; background: $surface; height: auto; }
    """

    def __init__(self, language: str, root: Path) -> None:
        super().__init__(title=_('Language servers'))
        self.language = language
        self.root = root
        self.servers = lsp.servers_for(language)
        choice, commands = lsp_settings()
        self.commands = commands
        names = [lsp.AUTO] + [s.name for s in self.servers] + [lsp.OFF]
        labels = [_('~A~utomatic: the first one found')] + [f"~{s.name[0]}~{s.name[1:]}" for s in self.servers] + [_('~N~one')]
        self.names = names
        self.radio = RadioButtons(labels)
        current = choice.get(language, lsp.AUTO)
        self.radio.value = 1 << (names.index(current) if current in names else 0)
        self.input = InputLine(max_len=1024)
        chosen = names[self._index()]
        self.input.data = " ".join(commands.get(chosen, []))
        self.choice = current
        self.command: list[str] = []

    def _index(self) -> int:
        value = self.radio.value
        return max(0, value.bit_length() - 1)

    def _found(self) -> str:
        parts = []
        for server in self.servers:
            command = lsp.find_command(server, self.root, self.commands.get(server.name))
            parts.append(f"{server.name}: {command[0] if command else 'not found'}")
        return "\n".join(parts)

    def compose_content(self) -> ComposeResult:
        yield Label(_('Server for {upper} files').format(upper=self.language.upper()), link=self.radio)
        yield self.radio
        yield Label(_("~C~ommand of the server chosen (empty: the project's or the PATH's)"), link=self.input)
        yield self.input
        yield Static(self._found(), classes="dlg-hint", markup=False)
        with Horizontal(classes="dlg-buttons"):
            yield Button(_('O~K~'), Command.OK, is_default=True, id="ok")
            yield Button(_('~B~rowse...'), CM_LSP_BROWSE, id="browse")
            yield Button(_('Cancel'), Command.CANCEL, id="cancel")

    def on_command_message(self, message) -> None:
        if message.command == CM_LSP_BROWSE:
            message.stop()
            message.prevent_default()
            self.run_worker(browse_into(self, self.input, "Language server: browse", "*", self.root), exclusive=True)

    def valid(self, command: Command) -> bool:
        if command != Command.OK:
            return True
        self.choice = self.names[self._index()]
        self.command = self.input.data.split()
        return True

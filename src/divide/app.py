"""divide — an IDE for developing generators with the Divengine ecosystem.

A Turbo Vision desktop (menu bar, windows, status line) built on
textual-vision, with first-class support for Div templates
(dialect-aware highlighting).
"""

from __future__ import annotations

from divide import i18n
from divide.i18n import _, ngettext

from textual import events as _events
from textual._ansi_sequences import ANSI_SEQUENCES_KEYS
from textual._xterm_parser import XTermParser

# Alt+letter opens a menu or goes to a dialog's control, in every language. A
# terminal sends it as ESC and the letter, and Textual made two things of that:
# - ESC f and ESC b were iTerm's word moves (Ctrl+Right, Ctrl+Left), so Alt+F
#   (File) and Alt+B (Buscar) never arrived; without those entries they do;
# - the key came with its letter as its character, so the editor and the input
#   lines typed it before the menus saw it; without it no widget types it.
for _sequence in ("\x1bf", "\x1bb"):
    ANSI_SEQUENCES_KEYS.pop(_sequence, None)
_keys_of = XTermParser._sequence_to_key_events


def _alt_keys_type_nothing(self, sequence: str, alt: bool = False):
    for event in _keys_of(self, sequence, alt):
        if event.key.startswith("alt+") and len(event.key) == 5:
            event = _events.Key(event.key, None)
        yield event


XTermParser._sequence_to_key_events = _alt_keys_type_nothing

import argparse
import os
import re
import json
import shutil
from contextlib import contextmanager
from pathlib import Path

from textual import constants as textual_constants
from textual import events, on, work
from textual.binding import Binding
from textual_vision.app import Application
from textual_vision.constants import Command
from textual_vision.events import CommandMessage
from textual_vision.menus import Menu, MenuBar, MenuItem, Separator, SubMenu
from textual_vision.status_line import StatusDef, StatusItem, StatusLine
from textual.widgets.text_area import Selection
from textual.scrollbar import ScrollBar, ScrollBarRender


class CellScrollBarRender(ScrollBarRender):
    """Thumbs in whole cells, as Turbo Vision's: Textual's eighths (▁▂▃ ▉▊▋) are not CP437."""

    VERTICAL_BARS = [" "]
    HORIZONTAL_BARS = [" "]


ScrollBar.renderer = CellScrollBarRender  # the way Textual documents to change every scrollbar
from textual_vision.window import Window

from divide import __version__
from divide.editor.div_editor import DivEditor, is_div_file
from divide.editor.search import SearchError, SearchOptions, compile_pattern, expand, find, replace_all
from divide.ui.dialogs import (
    CM_CHANGE_ALL,
    DialogScreen,
    FileDialog,
    GotoLineDialog,
    SearchDialog,
    about_box,
    InputDialog,
    confirm,
    confirm_save,
    information,
    replace_prompt,
    shown_path,
)
from divide.ui.shadow import ShadowScreen
from divide import config, recent, themes
from divide.ui.welcome import WelcomeWindow
from divide.run.render import (
    DialectVerdict,
    IncludeTarget,
    RenderError,
    check_dialect,
    check_setup,
    render,
    load_dialect,
    resolve_includes,
    translate_template,
)
from divide.ui.explorer import TREE_HINT, ExplorerMixin
from divide.ui.help import HelpWindow
from divide.ui.helpsearch import HelpSearchDialog
from divide.ui.jsontree import JsonTreeWindow
from divide.ui.divsetup import DivSetupWindow, SetupSectionDialog, set_value as setup_set_value
from divide.ui.dialector import (
    CM_OPEN_TRANSLATION,
    CM_SAVE_TRANSLATION,
    DialectorWindow,
    SectionDialog,
    TransformDialog,
    TranslateDialog,
)
from divide.lang.div.dialect import Dialect, template_properties
from divide.lang.div import dialector as dx
from divide.lang.div.dialect import DEFAULT_TAGS
from divide import manual
from divide.lang import divjson
from divide import lang as languages
from divide.ui import icons as icons_mod
from divide.ui.lsp import LspMixin
from divide.ui.progress import ProgressDialog, ProgressScreen, run_with_progress
from divide.ui.runner import CallStackWindow, RunMixin, WatchesWindow
from divide.ui.tracer import TraceMixin, TraceWindow
from divide.ui.colors import ColorsMixin
from divide.ui.outline import OutlineMixin, OutlineWindow
from divide.ui.palette import PaletteMixin
from divide.ui.language import LanguageMixin
from divide.ui.findfiles import FindInFilesMixin, FindResultsWindow
from divide.ui.webserver import ServerLogWindow, WebMixin
from divide.ui.mcp import McpMixin
from divide.ui.flow import FlowMixin
from divide.ui.flowboard import FlowDesignWindow
from divide.ui.flowfunctions import FlowFunctionsMixin, FunctionsWindow
from divide.ui.functest import FunctionTestMixin
from divide.ui.simulate import SimulationMixin, SimulationWindow
from divide.ui.funcsim import FunctionPlaybackWindow, FunctionSimulationMixin
from divide.ui.dataprovider import CM_DATA_PROVIDER, CM_DATA_REFRESH, DataProviderMixin
from divide.ui.flowmodel import FlowModelMixin, FlowView, FlowWindow
from divide.ui.composer import ComposerLogWindow, ComposerMixin, ComposerWindow
from divide.ui.forge import CM_FORGE, ForgeMixin
from divide.ui.git import (
    CM_GIT_BLAME, CM_GIT_BRANCHES, CM_GIT_CHANGES, CM_GIT_COMMIT, CM_GIT_DIFF_FILE, CM_GIT_FETCH, CM_GIT_FILE_HISTORY,
    CM_GIT_HISTORY, CM_GIT_PULL, CM_GIT_PUSH, BlameWindow, DiffWindow, GitLogWindow, GitMixin, MessageView, _GitWindow,
)
from divide.run.script import size_text
from turboframe import process as children
from divide.run import datafiles
from divide.run import setup as div_setup
from divide.run import workbench
from divide import lsp
from divide.lang import php
from divide.lang.div.diagnostics import include_at, line_col
from divide.run.render import RenderMessage
from divide.ui.windows import EditorWindow, LocationsWindow, MessageItem, MessagesWindow, OutputWindow, ProjectTree, ProjectWindow

SAVE_FIRST = (
    _("Save the template first (F2). divide hands Div templates that live in a file: Div finds the includes and the data file from the template's folder.")
)

PALETTES = {name: p.label for name, p in themes.THEMES.items()}
DEFAULT_PALETTE = themes.DEFAULT

# Commands of our own, beyond the Turbo Vision standard set.
CM_PROJECT = Command.USER + 1
CM_ABOUT = Command.USER + 2
CM_SELECT_ALL = Command.USER + 3
CM_OPEN_FOLDER = Command.USER + 50
CM_CLOSE_FOLDER = Command.USER + 51
CM_WELCOME = Command.USER + 52
CM_COLORS = Command.USER + 4  # Options > Colors
CM_FIND = Command.USER + 5
CM_REPLACE = Command.USER + 6
CM_SEARCH_AGAIN = Command.USER + 7
CM_GOTO_LINE = Command.USER + 8
CM_RENDER = Command.USER + 9
CM_OUTPUT = Command.USER + 10
CM_DATA_FILE = Command.USER + 11
CM_EDIT_DATA = Command.USER + 12
CM_DATA_DEFAULT = Command.USER + 53  # Run > Data file: back to Div's convention
CM_DIV_ENGINE = Command.USER + 13
CM_DIV_SETUP = Command.USER + 34
CM_DS_EDIT = Command.USER + 35
CM_DS_RESTORE = Command.USER + 36
CM_DS_SCOPE = Command.USER + 37
CM_DS_JSON = Command.USER + 38
CM_DS_DIALECT = Command.USER + 39
CM_DS_TRUST = Command.USER + 46
CM_DS_CHECK = Command.USER + 47
CM_COMPOSER = Command.USER + 48
GIT_COMMANDS = (CM_GIT_CHANGES, CM_GIT_HISTORY, CM_GIT_BRANCHES, CM_GIT_COMMIT, CM_GIT_PULL, CM_GIT_PUSH,
                CM_GIT_FETCH, CM_GIT_DIFF_FILE, CM_GIT_FILE_HISTORY, CM_GIT_BLAME)
CM_DATA_TREE = Command.USER + 14
CM_FLOW_MODEL = Command.USER + 206  # Run > Flow structure: the Flow window (Ctrl+T on a Flow)
CM_FLOW_DESIGN = Command.USER + 207  # Run > Flow designer: the board (Ctrl+D in a Flow view)
CM_FLOW_FUNCTIONS = Command.USER + 220  # Run > Flow functions: the Modules and Functions (F on the board)
CM_FLOW_SIMULATE = Command.USER + 233  # Run > Simulate Flow with doubles (Shift+F9, S on the board)
CM_FUNCTION_SIMULATE = Command.USER + 244  # Run > Mock Simulation of a Function (Shift+T on the board)
CM_CHECK = Command.USER + 15
CM_NEXT_ERROR = Command.USER + 16
CM_PREV_ERROR = Command.USER + 17
CM_MESSAGES = Command.USER + 18
CM_COMPLETE = Command.USER + 19
CM_GOTO_INCLUDE = Command.USER + 20
CM_DIALECTOR = Command.USER + 21
CM_TRANSLATE = Command.USER + 22
CM_HELP = Command.USER + 23  # F1: help on what you are doing
CM_HELP_CONTENTS = Command.USER + 24
CM_HELP_INDEX = Command.USER + 25
CM_HELP_SEARCH = Command.USER + 26
CM_HELP_BACK = Command.USER + 27
CM_HELP_BOOKS = Command.USER + 28
CM_ICONS = Command.USER + 29  # info: icons mode
CM_LSP_SERVERS = Command.USER + 30
CM_RUN_ARGS = Command.USER + 31
CM_RUN_TERMINAL = Command.USER + 32
CM_WEB_SERVER = Command.USER + 33
# The debugger (Turbo Pascal's keys).
CM_TRACE = Command.USER + 80  # F7
CM_STEP = Command.USER + 81  # F8
CM_STEP_OUT = Command.USER + 82  # Shift+F8
CM_GOTO_CURSOR = Command.USER + 83  # F4
CM_RESET = Command.USER + 84  # Ctrl+F2
CM_BREAKPOINT = Command.USER + 85  # Ctrl+F8
CM_EVALUATE = Command.USER + 86  # Ctrl+F4
CM_ADD_WATCH = Command.USER + 87  # Ctrl+F7
CM_WATCHES = Command.USER + 88
CM_CALL_STACK = Command.USER + 89  # Ctrl+F3
CM_XDEBUG = Command.USER + 90
CM_MCP_SERVER = Command.USER + 203
CM_TRACE_RENDER = Command.USER + 91
CM_OUTLINE = Command.USER + 92  # Ctrl+O
CM_GOTO_FILE = Command.USER + 93  # Ctrl+P
CM_COMMANDS = Command.USER + 94  # Alt+P
CM_FIND_IN_FILES = Command.USER + 95  # Shift+F2
CM_HELP_FULLTEXT = Command.USER + 96  # Help > Search
CM_LANGUAGE = Command.USER + 97  # Options > Language
DEBUG_STEPS = {CM_TRACE: "step_into", CM_STEP: "step_over", CM_STEP_OUT: "step_out", CM_GOTO_CURSOR: "cursor"}
# the debugger's keys in the Simulation window: through the playback, never running anything
PLAYBACK_KEYS = {CM_TRACE: ("event", 1), CM_STEP: ("step", 1), CM_STEP_OUT: ("step", -1), CM_GOTO_CURSOR: ("goto", 0),
                 CM_RESET: ("reset", 0)}
# The dialector's local menu
CM_DX_EDIT = Command.USER + 70
CM_DX_RESTORE = Command.USER + 71
CM_DX_TRANSFORM = Command.USER + 72
CM_DX_ALL_DEFAULTS = Command.USER + 73
CM_DX_PHP = Command.USER + 74
CM_DX_EXAMPLE = Command.USER + 75
CM_DX_CHECK = Command.USER + 76
CM_DX_IMPORT = Command.USER + 77
CM_DX_TRANSLATE = Command.USER + 78
CM_DX_BASE = Command.USER + 79

# Names usable in bindings: action_command('SAVE'), action_command('FIND'), ...
COMMANDS: dict[str, int] = {
    **Command.__members__,
    "FIND": CM_FIND,
    "REPLACE": CM_REPLACE,
    "SEARCH_AGAIN": CM_SEARCH_AGAIN,
    "GOTO_LINE": CM_GOTO_LINE,
    "RENDER": CM_RENDER,
    "OUTPUT": CM_OUTPUT,
    "DATA_TREE": CM_DATA_TREE,
    "FLOW_MODEL": CM_FLOW_MODEL,
    "FLOW_FUNCTIONS": CM_FLOW_FUNCTIONS,
    "FLOW_SIMULATE": CM_FLOW_SIMULATE,
    "FUNCTION_SIMULATE": CM_FUNCTION_SIMULATE,
    "CHECK": CM_CHECK,
    "NEXT_ERROR": CM_NEXT_ERROR,
    "PREV_ERROR": CM_PREV_ERROR,
    "GOTO_INCLUDE": CM_GOTO_INCLUDE,
    "HELP": CM_HELP,
    "HELP_INDEX": CM_HELP_INDEX,
    "HELP_SEARCH": CM_HELP_SEARCH,
    "HELP_BACK": CM_HELP_BACK,
    "TRACE": CM_TRACE,
    "OUTLINE": CM_OUTLINE,
    "GOTO_FILE": CM_GOTO_FILE,
    "COMMANDS": CM_COMMANDS,
    "FIND_IN_FILES": CM_FIND_IN_FILES,
    "STEP": CM_STEP,
    "STEP_OUT": CM_STEP_OUT,
    "GOTO_CURSOR": CM_GOTO_CURSOR,
    "RESET": CM_RESET,
    "BREAKPOINT": CM_BREAKPOINT,
    "EVALUATE": CM_EVALUATE,
    "ADD_WATCH": CM_ADD_WATCH,
    "CALL_STACK": CM_CALL_STACK,
}
DEBUG_KEYS = {"TRACE", "STEP", "STEP_OUT", "GOTO_CURSOR"}  # theirs only in PHP (F7 traces a template's render)


class DropMenuBar(MenuBar):
    """F10 opens the first menu right away.

    textual-vision only highlights the bar, leaving keyboard focus in the editor,
    which then eats Enter and the arrows. With the drop-down open, focus is in
    the menu and Left/Right still walk the bar.
    """

    # Only F10 (or the status line) opens the first menu: Alt+letter activates the
    # bar and opens its own menu right after, and a box opened by activate() would
    # not be mounted yet when that second open tries to close it, staying behind.
    def open_first(self) -> None:
        if not self.active:
            self.activate()
        if self._menu_box is None:
            self._open_menu_box()

    def tv_handle_key(self, event: events.Key) -> bool:
        opening = event.key == "f10" and not self.active
        handled = super().tv_handle_key(event)
        if opening and self.active and self._menu_box is None:
            self._open_menu_box()
        return handled


SPINNER = "|/-\\"  # ASCII: the same in every terminal and font


class HintStatusLine(StatusLine):
    """Status line with a free-form hint on the right (language / dialect).

    While something runs in the background (a render, a language server
    starting) a spinner and what is running take the hint's place."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._plain = ""
        self._busy: dict[int, str] = {}  # token -> what runs
        self._next_token = 0
        self._frame = 0
        self._timer = None

    def hint(self, help_ctx: int) -> str:
        return self._shown()

    def _shown(self) -> str:
        if self._busy:
            label = list(self._busy.values())[-1]
            return f"{SPINNER[self._frame % len(SPINNER)]} {label}"
        return self._plain

    def _show(self) -> None:
        text = self._shown()
        if text != self._hint_text:
            self._hint_text = text
            self.refresh()

    def set_hint(self, text: str) -> None:
        self._plain = text
        self._show()

    def start_busy(self, label: str) -> int:
        self._next_token += 1
        self._busy[self._next_token] = label
        if self._timer is None:
            self._timer = self.set_interval(0.08, self._spin)
        self._show()
        return self._next_token

    def relabel_busy(self, token: int, label: str) -> None:
        if token in self._busy:
            self._busy[token] = label
            self._show()

    def stop_busy(self, token: int) -> None:
        self._busy.pop(token, None)
        if not self._busy and self._timer is not None:
            self._timer.stop()
            self._timer = None
        self._show()

    @property
    def busy_label(self) -> str | None:
        return list(self._busy.values())[-1] if self._busy else None

    def _spin(self) -> None:
        self._frame += 1
        self._show()


class Divide(ColorsMixin, ExplorerMixin, LspMixin, RunMixin, FlowMixin, FlowModelMixin, FlowFunctionsMixin, FunctionTestMixin, SimulationMixin, FunctionSimulationMixin, DataProviderMixin, WebMixin, McpMixin, ComposerMixin, GitMixin, ForgeMixin, TraceMixin, OutlineMixin, PaletteMixin, FindInFilesMixin, LanguageMixin, Application):
    TITLE = "divide"
    ENABLE_COMMAND_PALETTE = False  # Textual's, on Ctrl+P: divide has its own (divide.ui.palette)
    CSS = """
    MenuBox .menubox--hotkey { color: $menu-hotkey; }
    /* the item under the bar: the menus' own text, but on a monochrome theme dark on the bright bar */
    MenuBar .menubar--item-active, MenuBox .menubox--item-active { color: $divide-menu-active; }
    MenuBar .menubar--hotkey, MenuBox .menubox--hotkey, Button .button--hotkey, Button .button--hotkey-focused {
        text-style: $divide-hotkey-style;  /* none, but underlined on a monochrome theme */
    }
    /* Turbo Vision's desktop: 0x71, the ░ pattern blue on light gray (textual-vision draws it on blue) */
    Background { background: $divide-desktop; color: $divide-desktop-pattern; }
    """
    # Key handling lives in bindings; menu and status line entries only show the keys.
    BINDINGS = [
        Binding("f2,ctrl+s", "command('SAVE')", "Save", show=False),
        Binding("f3", "command('OPEN')", "Open", show=False),
        # priority: TextArea binds ctrl+w to delete-word-left (ctrl+backspace still does it)
        Binding("alt+f3,ctrl+w", "command('CLOSE')", "Close", show=False, priority=True),
        Binding("f5", "command('ZOOM')", "Zoom", show=False),
        # priority: TextArea binds f6 to select-line
        Binding("f6,ctrl+pagedown", "command('NEXT')", "Next", show=False, priority=True),
        Binding("shift+f6,ctrl+pageup", "command('PREV')", "Prev", show=False, priority=True),
        Binding("ctrl+b", "project", "Project", show=False),
        Binding("ctrl+f", "command('FIND')", "Find", show=False),
        Binding("ctrl+r", "command('REPLACE')", "Replace", show=False),
        Binding("ctrl+l", "command('SEARCH_AGAIN')", "Search again", show=False),
        Binding("ctrl+g", "command('GOTO_LINE')", "Go to line", show=False),
        Binding("ctrl+o", "command('OUTLINE')", "Outline", show=False, priority=True),
        Binding("ctrl+p", "command('GOTO_FILE')", "Go to file", show=False, priority=True),
        # Windows Terminal keeps Ctrl+Shift+P (its palette) and Ctrl+Shift+F (its find), and many
        # terminals send them as Ctrl+P / Ctrl+F: Alt+P (no menu has P) and Shift+F2, Borland
        # Pascal's Tools > Grep. VS Code's keys stay for the terminals that do pass them.
        Binding("alt+p,ctrl+shift+p", "command('COMMANDS')", "Commands", show=False, priority=True),
        Binding("shift+f2,ctrl+shift+f", "command('FIND_IN_FILES')", "Find in files", show=False, priority=True),
        Binding("ctrl+f9", "command('RENDER')", "Run", show=False, priority=True),
        Binding("shift+f9", "command('FLOW_SIMULATE')", "Simulate Flow", show=False, priority=True),
        # The debugger, as in Turbo Pascal.
        Binding("f7", "command('TRACE')", "Trace into", show=False, priority=True),
        Binding("f8", "command('STEP')", "Step over", show=False, priority=True),
        Binding("shift+f8", "command('STEP_OUT')", "Step out", show=False, priority=True),
        Binding("f4", "command('GOTO_CURSOR')", "Go to cursor", show=False, priority=True),
        Binding("ctrl+f2", "command('RESET')", "Program reset", show=False, priority=True),
        Binding("ctrl+f8", "command('BREAKPOINT')", "Breakpoint", show=False, priority=True),
        Binding("ctrl+f4", "command('EVALUATE')", "Evaluate", show=False, priority=True),
        Binding("ctrl+f7", "command('ADD_WATCH')", "Add watch", show=False, priority=True),
        Binding("ctrl+f3", "command('CALL_STACK')", "Call stack", show=False, priority=True),
        Binding("alt+f5", "command('OUTPUT')", "Output", show=False, priority=True),
        Binding("ctrl+t", "command('DATA_TREE')", "Data tree", show=False, priority=True),
        # Turbo Pascal: Alt+F9 compile, Alt+F8 / Alt+F7 next / previous message.
        Binding("alt+f9", "command('CHECK')", "Check", show=False, priority=True),
        Binding("alt+f8", "command('NEXT_ERROR')", "Next error", show=False, priority=True),
        Binding("alt+f7", "command('PREV_ERROR')", "Previous error", show=False, priority=True),
        # Borland's "open file at cursor"; terminals that send Ctrl+Enter as a newline give ctrl+j.
        Binding("ctrl+enter,ctrl+j", "command('GOTO_INCLUDE')", "Go to include", show=False, priority=True),
        Binding("alt+x,ctrl+q", "command('QUIT')", "Exit", show=False, priority=True),
        Binding("f1", "command('HELP')", "Help", show=False, priority=True),
        Binding("shift+f1", "command('HELP_INDEX')", "Help index", show=False, priority=True),
        Binding("ctrl+f1", "command('HELP_SEARCH')", "Topic search", show=False, priority=True),
        Binding("alt+f1", "command('HELP_BACK')", "Previous topic", show=False, priority=True),
    ] + [Binding(f"alt+{n}", f"window({n})", show=False) for n in range(1, 10)]

    def __init__(self, root: Path | None, files: list[Path], *, palette: str | None = None, colors: str | None = None) -> None:
        settings = config.load()
        palette = palette or settings.get("palette")
        palette = palette if palette in themes.THEMES else DEFAULT_PALETTE
        depth = colors or settings.get("colors", "auto")
        # Rich (and so Textual) sends the colours as deep as the terminal says it can, or as asked
        textual_constants.COLOR_SYSTEM = themes.DEPTHS.get(depth, "auto")
        themes.use(palette)
        super().__init__(theme=DEFAULT_PALETTE)  # textual-vision knows only its own themes
        themes.set_ansi16(self.console.color_system in ("standard", "windows"))
        for p in themes.THEMES.values():
            self.register_theme(p.textual_theme())  # textual-vision's, with divide's roles
        self.theme = palette
        self._lsp_init()
        self._run_init()
        self._web_init()
        self._mcp_init()
        self._flow_init()
        self._flowmodel_init()
        self._functest_init()
        self._simulation_init()
        self.folder: Path | None = root.resolve() if root is not None else None  # the open folder: the project
        self._loose_dir: Path | None = None  # without a folder: where the last file opened is
        self.initial_files = files
        self._untitled = 0
        self.search_query = ""
        self.search_replacement = ""
        self.search_options = SearchOptions()
        self.last_search: str | None = None  # "find" | "replace"
        self.data_files: dict[Path, Path] = {}  # template -> data file chosen in Run > Data file
        self.data_providers: dict = {}  # template -> its data provider (.div/data-files.json, H1b)
        self.provider_messages: dict = {}  # template -> its last refresh's diagnostics
        self.invalid_providers: dict = {}  # template -> why its provider entry is not valid
        self.last_template: Path | None = None
        self.render_messages: list[RenderMessage] = []  # of last_template's last render
        self._focused_template: EditorWindow | None = None  # last template window that had focus
        self._completion_cache: dict[Path, tuple[str, object]] = {}  # data file -> (text, value)
        self._include_timers: dict[object, object] = {}  # editor id -> pending include resolution
        self._trust_asked: set[str] = set()  # digests of untrusted PHP settings already asked about
        self.dialects_on_project = True  # Dialector, Translate: missing tags are the project's dialect's
        self._include_gen: dict[int, int] = {}  # editor id -> latest resolution asked

    # --------------------------------------------------------------- shell
    def watch_theme(self, name: str) -> None:
        """Options > Colors: the CSS follows by itself; what the code paints is painted again."""
        themes.use(name)
        for screen in self.screen_stack:
            for widget in screen.walk_children():
                widget.refresh()

    def get_default_screen(self) -> ShadowScreen:
        return ShadowScreen(id="_default")

    def init_menu_bar(self) -> Menu:
        return Menu(
            items=[
                SubMenu(
                    _('~F~ile'),
                    MenuItem(_('~N~ew'), Command.NEW),
                    MenuItem(_('~O~pen file...'), Command.OPEN, "F3"),
                    MenuItem(_('Open ~f~older...'), CM_OPEN_FOLDER),
                    MenuItem(_('Clos~e~ folder'), CM_CLOSE_FOLDER),
                    Separator(),
                    MenuItem(_('~S~ave'), Command.SAVE, "F2"),
                    MenuItem(_('Save ~a~s...'), Command.SAVE_AS),
                    MenuItem(_('Save a~l~l'), Command.SAVE_ALL),
                    Separator(),
                    MenuItem(_('E~x~it'), Command.QUIT, "Alt+X"),
                ),
                SubMenu(
                    _('~E~dit'),
                    MenuItem(_('~U~ndo'), Command.UNDO, "Ctrl+Z"),
                    MenuItem(_('~R~edo'), Command.REDO, "Ctrl+Y"),
                    Separator(),
                    MenuItem(_('Cu~t~'), Command.CUT, "Ctrl+X"),
                    MenuItem(_('~C~opy'), Command.COPY, "Ctrl+C"),
                    MenuItem(_('~P~aste'), Command.PASTE, "Ctrl+V"),
                    Separator(),
                    MenuItem(_('Select ~a~ll'), CM_SELECT_ALL, "Ctrl+A"),
                    MenuItem(_('Co~m~plete'), CM_COMPLETE, "Ctrl+Space"),
                ),
                SubMenu(
                    _('~S~earch'),
                    MenuItem(_('~F~ind...'), CM_FIND, "Ctrl+F"),
                    MenuItem(_('~R~eplace...'), CM_REPLACE, "Ctrl+R"),
                    MenuItem(_('~S~earch again'), CM_SEARCH_AGAIN, "Ctrl+L"),
                    MenuItem(_('Fin~d~ in files...'), CM_FIND_IN_FILES, "Shift+F2"),
                    Separator(),
                    MenuItem(_('~G~o to line number...'), CM_GOTO_LINE, "Ctrl+G"),
                    MenuItem(_('Go to ~i~ncluded template'), CM_GOTO_INCLUDE, "Ctrl+Enter"),
                    MenuItem(_('~O~utline'), CM_OUTLINE, "Ctrl+O"),
                    MenuItem(_('Go to fi~l~e...'), CM_GOTO_FILE, "Ctrl+P"),
                    MenuItem(_('~C~ommand palette...'), CM_COMMANDS, "Alt+P"),
                    Separator(),
                    MenuItem(_('~P~revious error'), CM_PREV_ERROR, "Alt+F7"),
                    MenuItem(_('~N~ext error'), CM_NEXT_ERROR, "Alt+F8"),
                ),
                SubMenu(
                    _('~R~un'),
                    MenuItem(_('~R~un'), CM_RENDER, "Ctrl+F9"),
                    MenuItem(_('~S~tep over'), CM_STEP, "F8"),
                    MenuItem(_('~T~race into'), CM_TRACE, "F7"),
                    MenuItem(_('Step o~u~t'), CM_STEP_OUT, "Shift+F8"),
                    MenuItem(_('~G~o to cursor'), CM_GOTO_CURSOR, "F4"),
                    MenuItem(_('Progra~m~ reset'), CM_RESET, "Ctrl+F2"),
                    MenuItem(_('~P~arameters...'), CM_RUN_ARGS),
                    MenuItem(_('Run in termi~n~al'), CM_RUN_TERMINAL),
                    MenuItem(_('~W~eb server...'), CM_WEB_SERVER),
                    Separator(),
                    MenuItem(_('~C~heck'), CM_CHECK, "Alt+F9"),
                    MenuItem(_('~O~utput'), CM_OUTPUT, "Alt+F5"),
                    Separator(),
                    MenuItem(_('~D~ata file...'), CM_DATA_FILE),
                    MenuItem(_('Refres~h~ template data'), CM_DATA_REFRESH),
                    MenuItem(_('Template data pro~v~ider...'), CM_DATA_PROVIDER),
                    MenuItem(_('~E~dit data'), CM_EDIT_DATA),
                    MenuItem(_('D~a~ta tree'), CM_DATA_TREE, "Ctrl+T"),
                    MenuItem(_('~F~low structure'), CM_FLOW_MODEL, "Ctrl+T"),
                    MenuItem(_('F~l~ow designer'), CM_FLOW_DESIGN, "Ctrl+D"),
                    MenuItem(_('Flow funct~i~ons'), CM_FLOW_FUNCTIONS),
                    MenuItem(_('Simulate Flow with dou~b~les...'), CM_FLOW_SIMULATE, "Shift+F9"),
                    MenuItem(_('Moc~k~ Simulation of a Function...'), CM_FUNCTION_SIMULATE),
                ),
                SubMenu(
                    _('~D~ebug'),
                    MenuItem(_('~E~valuate...'), CM_EVALUATE, "Ctrl+F4"),
                    MenuItem(_('~W~atches'), CM_WATCHES),
                    MenuItem(_('~C~all stack'), CM_CALL_STACK, "Ctrl+F3"),
                    Separator(),
                    MenuItem(_('~A~dd watch...'), CM_ADD_WATCH, "Ctrl+F7"),
                    MenuItem(_('Toggle ~b~reakpoint'), CM_BREAKPOINT, "Ctrl+F8"),
                    Separator(),
                    MenuItem(_('~R~ender trace'), CM_TRACE_RENDER, "F7"),
                ),
                SubMenu(
                    _('~G~it'),
                    MenuItem(_('~C~hanges'), CM_GIT_CHANGES),
                    MenuItem(_('~H~istory'), CM_GIT_HISTORY),
                    MenuItem(_('~B~ranches'), CM_GIT_BRANCHES),
                    Separator(),
                    MenuItem(_('C~o~mmit...'), CM_GIT_COMMIT),
                    MenuItem(_('~P~ull'), CM_GIT_PULL),
                    MenuItem(_('P~u~sh'), CM_GIT_PUSH),
                    MenuItem(_('~F~etch'), CM_GIT_FETCH),
                    Separator(),
                    MenuItem(_('~D~iff of the file'), CM_GIT_DIFF_FILE),
                    MenuItem(_('File h~i~story'), CM_GIT_FILE_HISTORY),
                    MenuItem(_('Bl~a~me'), CM_GIT_BLAME),
                    Separator(),
                    MenuItem(_('Pull ~r~equests and issues'), CM_FORGE),
                ),
                SubMenu(
                    _('~W~indow'),
                    MenuItem(_('~P~roject'), CM_PROJECT, "Ctrl+B"),
                    MenuItem(_('~M~essages'), CM_MESSAGES),
                    Separator(),
                    MenuItem(_('~T~ile'), Command.TILE),
                    MenuItem(_('C~a~scade'), Command.CASCADE),
                    Separator(),
                    MenuItem(_('~Z~oom'), Command.ZOOM, "F5"),
                    MenuItem(_('~N~ext'), Command.NEXT, "F6"),
                    MenuItem(_('Pre~v~ious'), Command.PREV, "Shift+F6"),
                    MenuItem(_('~C~lose'), Command.CLOSE, "Alt+F3"),
                    MenuItem(_('Close a~l~l'), Command.CLOSE_ALL),
                ),
                # Flat: textual-vision 0.0.1 does not move keyboard focus into nested sub-menus.
                SubMenu(
                    _('~T~ools'),
                    MenuItem(_('~D~ialector...'), CM_DIALECTOR),
                    MenuItem(_('~T~ranslate a template...'), CM_TRANSLATE),
                    Separator(),
                    MenuItem(_('~C~omposer packages...'), CM_COMPOSER),
                ),
                SubMenu(
                    _('~O~ptions'),
                    MenuItem(_('~C~olors...'), CM_COLORS),
                    Separator(),
                    MenuItem(_('Plain ~s~ymbols'), CM_ICONS, param=icons_mod.PLAIN),
                    MenuItem(_('~F~ile type marks'), CM_ICONS, param=icons_mod.MARKS),
                    Separator(),
                    MenuItem(_('~L~anguage servers...'), CM_LSP_SERVERS),
                    MenuItem(_('~D~iv engine...'), CM_DIV_ENGINE),
                    MenuItem(_('Div s~e~tup...'), CM_DIV_SETUP),
                    MenuItem(_('~X~debug...'), CM_XDEBUG),
                    MenuItem(_('~M~CP server...'), CM_MCP_SERVER),
                    Separator(),
                    MenuItem(_('Lan~g~uage...'), CM_LANGUAGE),
                ),
                SubMenu(
                    _('~H~elp'),
                    MenuItem(_('~C~ontents'), CM_HELP_CONTENTS),
                    MenuItem(_('~B~ooks'), CM_HELP_BOOKS),
                    MenuItem(_('~I~ndex'), CM_HELP_INDEX, "Shift+F1"),
                    MenuItem(_('~T~opic search'), CM_HELP_SEARCH, "Ctrl+F1"),
                    MenuItem(_('~S~earch...'), CM_HELP_FULLTEXT),
                    MenuItem(_('~P~revious topic'), CM_HELP_BACK, "Alt+F1"),
                    MenuItem(_('~U~sing help'), CM_HELP, "F1"),
                    Separator(),
                    MenuItem(_('~W~elcome'), CM_WELCOME),
                    MenuItem(_('~A~bout...'), CM_ABOUT),
                ),
            ]
        )

    def init_status_line(self) -> list[StatusDef]:
        # Empty key codes: the keys are bindings, the status line only shows them.
        items = [
            StatusItem(_('~F2~ Save'), "", Command.SAVE),
            StatusItem(_('~F3~ Open'), "", Command.OPEN),
            StatusItem(_('~Alt+F3~ Close'), "", Command.CLOSE),
            StatusItem(_('~F5~ Zoom'), "", Command.ZOOM),
            StatusItem(_('~F6~ Next'), "", Command.NEXT),
            StatusItem(_('~F10~ Menu'), "", Command.MENU),
            StatusItem(_('~Alt+X~ Exit'), "", Command.QUIT),
        ]
        return [StatusDef(0, 0xFFFF, items)]

    def compose(self):
        for widget in super().compose():
            if isinstance(widget, StatusLine) and not isinstance(widget, HintStatusLine):
                widget = HintStatusLine(defs=self.init_status_line())
                self._status_line = widget
            elif isinstance(widget, MenuBar) and not isinstance(widget, DropMenuBar):
                widget = DropMenuBar(menu=widget.menu)
                self._menu_bar = widget
            yield widget

    async def on_unmount(self) -> None:
        # however divide ends (Alt+X stops them politely first): nothing it started outlives it
        self.mcp_stop_now()
        # and its loop can close: nothing new starts, and what is starting finishes starting (#30)
        children.closing()
        await children.settle()
        children.kill_all()

    @property
    def root(self) -> Path:
        """The open folder; without one, the folder of the file being edited (or of the last one
        opened), else the home folder: where templates render, includes resolve, tools run."""
        if self.folder is not None:
            return self.folder
        editor = self.active_editor() if self.is_mounted else None
        if editor is not None and editor.path is not None:
            return editor.path.parent
        return self._loose_dir or Path.home()

    def on_mount(self) -> None:
        children.opening()  # a closed app may have run on this loop before
        self.apply_div_setup()
        self.load_data_files()
        if self.folder is not None:
            recent.add("folders", self.folder)
        if self.initial_files:
            for f in self.initial_files:
                self.open_file(f)
        elif self.folder is not None:
            self.call_after_refresh(self.toggle_project)
        else:
            self.call_after_refresh(self.show_welcome)
        self.call_after_refresh(self.update_status)
        self.call_after_refresh(self.start_git_watch)
        self.call_after_refresh(self.mcp_autostart)  # only when Options > MCP server says so

    # ----------------------------------------------------------- windows
    def windows(self) -> list[Window]:
        desktop = self.desktop
        return list(desktop._z_order) if desktop else []

    def editor_windows(self) -> list[EditorWindow]:
        return [w for w in self.windows() if isinstance(w, EditorWindow)]

    def active_window(self) -> Window | None:
        current = self.desktop.current if self.desktop else None
        return current if isinstance(current, Window) else None

    def active_editor(self) -> EditorWindow | None:
        win = self.active_window()
        return win if isinstance(win, EditorWindow) else None

    def project_window(self) -> ProjectWindow | None:
        return next((w for w in self.windows() if isinstance(w, ProjectWindow)), None)

    def _free_number(self) -> int:
        used = {w.number for w in self.windows()}
        return next((n for n in range(1, 10) if n not in used), 0)

    def _place(self, window: Window) -> None:
        """New windows fill the desktop, beside the project window if it is open."""
        project = self.project_window()
        if project is not None and project is not window and not project.zoomed:
            window.styles.offset = (ProjectWindow.WIDTH, 0)
            window.styles.width = max(20, (self.desktop.size.width or 80) - ProjectWindow.WIDTH)
        else:
            window.styles.offset = (0, 0)
            window.styles.width = "100%"
        window.styles.height = "100%"

    def _insert(self, window: Window) -> None:
        self._place(window)
        self.insert_window(window)

    def raise_window(self, window: Window) -> None:
        if self.desktop is not None:
            self.desktop.raise_window(window)

    def _relabel(self, win: EditorWindow) -> None:
        if win.path is None:
            win.title = win.display_name
            return
        if self.folder is None:
            win.title = win.path.name
            return
        try:
            win.title = win.path.relative_to(self.folder).as_posix()
        except ValueError:
            win.title = str(win.path)

    def open_file(self, path: Path) -> EditorWindow | None:
        path = path.expanduser().resolve()
        for win in self.editor_windows():
            if win.path == path:
                self.raise_window(win)
                return win
        try:
            text = path.read_text(encoding="utf-8") if path.exists() else ""
        except (OSError, UnicodeDecodeError) as exc:
            self.notify(_('Cannot open {name}: {exc}').format(name=path.name, exc=exc), severity="error")
            return None
        if self.folder is None:
            self._loose_dir = path.parent
        if path.is_file():
            recent.add("files", path)
        setup = self.apply_div_setup()
        win = EditorWindow(path, text, roots=self.template_roots(), number=self._free_number())
        win.editor.set_base_dialect(setup.dialect)
        self._relabel(win)
        self._close_welcome()
        self._insert(win)
        self.call_after_refresh(self.resolve_includes_of, win.editor)
        self.call_after_refresh(self.refresh_debug_marks)
        self.call_after_refresh(self.refresh_git_state)  # its gutter marks
        return win

    def new_file(self, text: str = "", *, plain: bool = False) -> EditorWindow:
        win = EditorWindow(None, text, roots=self.template_roots(), untitled=self._untitled, number=self._free_number())
        win.editor.set_base_dialect(self.div_setup().dialect)
        win.saved_text = ""  # generated text counts as unsaved
        if plain:
            win.editor.lang = None
        self._untitled += 1
        self._close_welcome()
        self._insert(win)
        return win

    def toggle_project(self) -> None:
        """Open the project window, raise it, or close it when it is on top."""
        project = self.project_window()
        if project is None and self.folder is None:
            self.run_worker(self.no_folder())
            return
        if project is None:
            project = ProjectWindow(self.folder, icons=self.icons)
            project.styles.offset = (0, 0)
            project.styles.width = ProjectWindow.WIDTH
            project.styles.height = "100%"
            self.insert_window(project)
            self.call_after_refresh(self.refresh_git_state)  # its border says the branch
        elif self.active_window() is project:
            self._remove_window(project)
        else:
            self.raise_window(project)

    # ------------------------------------------------------------- the folder
    async def no_folder(self) -> None:
        """Ctrl+B without a folder: offers to open one."""
        if await self.run_dialog(confirm(_('Project'), _('No folder is open. Open one now?'))) == Command.YES:
            await self.choose_folder()

    async def choose_folder(self) -> None:
        editor = self.active_editor()
        start = self.folder or (editor.path.parent if editor and editor.path else Path.home())
        dialog = FileDialog(_('Open a folder'), start, folders=True, ok_label=_('~O~K'))
        if await self.run_dialog(dialog) == Command.OK and dialog.chosen:
            await self.open_folder(dialog.chosen)

    async def open_folder(self, path: Path) -> bool:
        """``path`` becomes the project: the windows of the one before close (asking about unsaved
        changes), its language servers, debugger and web server stop, the project window opens."""
        path = path.expanduser().resolve()
        if not path.is_dir():
            self.notify(_('{path} is not a folder').format(path=shown_path(path)), severity="error")
            return False
        if path == self.folder:
            if self.project_window() is None:
                self.toggle_project()
            else:
                self.raise_window(self.project_window())
            return True
        serving = self.mcp_server is not None and self.mcp_server.running
        if not await self._leave_folder():
            return False
        self.folder = path
        self._loose_dir = None
        recent.add("folders", path)
        self.apply_div_setup()
        self.load_data_files()
        self.toggle_project()
        self.call_after_refresh(self.refresh_git_state)
        self.call_after_refresh(self.update_status)
        await self.mcp_follow_folder(serving)
        return True

    async def close_folder(self) -> None:
        """Back to no folder: every window closes (asking about unsaved changes); the Welcome window."""
        if not await self._leave_folder():
            return
        await self.mcp_stop()  # it serves a folder: none is open now
        self.folder = None
        self._loose_dir = None
        self.apply_div_setup()
        self.load_data_files()
        self.show_welcome()
        self.call_after_refresh(self.refresh_git_state)
        self.call_after_refresh(self.update_status)

    async def _leave_folder(self) -> bool:
        for win in self.editor_windows():
            if not await self.confirm_close(win):
                return False
        await self.lsp_stop_all()
        if self.session is not None:
            await self.session.stop()
        await self.web_stop()
        for win in list(self.windows()):
            self._remove_window(win)
        return True

    def welcome_window(self) -> WelcomeWindow | None:
        return next((w for w in self.windows() if isinstance(w, WelcomeWindow)), None)

    def show_welcome(self) -> None:
        win = self.welcome_window()
        if win is None:
            win = WelcomeWindow(number=self._free_number())
            size = self.desktop.size if self.desktop is not None else None
            win.place(size.width or 80, size.height or 24) if size is not None else self._place(win)
            self.insert_window(win)
        else:
            win.reload()
            self.raise_window(win)

    def _close_welcome(self) -> None:
        win = self.welcome_window()
        if win is not None:
            self._remove_window(win)

    def welcome_chosen(self, kind: str, item: object) -> None:
        """A row of the Welcome window: a Start action, a recent folder or file."""
        if kind == "folder":
            self.run_worker(self.open_folder(item))  # type: ignore[arg-type]
        elif kind == "file":
            self.open_file(item)  # type: ignore[arg-type]
        elif item == "new":
            self.new_file()
        elif item == "file":
            self.run_command(Command.OPEN)
        elif item == "folder":
            self.run_command(CM_OPEN_FOLDER)
        elif item == "help":
            self.run_command(CM_HELP_CONTENTS)

    def _remove_window(self, window: Window) -> None:
        if self.desktop is not None:
            # A data tree is a view of its code window: they close together.
            for view in self.tree_windows() + self.dialector_windows() + self.flow_windows():
                if view.source is window:
                    self.desktop.remove_window(view)
            self.desktop.remove_window(window)
        self.call_after_refresh(self.update_status)

    # ------------------------------------------------------------- files
    def _write(self, win: EditorWindow) -> bool:
        assert win.path is not None
        try:
            if div_setup.is_setup_file(win.path):
                win.path.parent.mkdir(parents=True, exist_ok=True)  # .div/ comes with its first setup
            win.path.write_text(win.editor.text, encoding="utf-8")
        except OSError as exc:
            self.notify(_('Save failed: {exc}').format(exc=exc), severity="error")
            return False
        win.saved_text = win.editor.text
        win.refresh_indicator()
        self.update_status()
        self.notify(_("Saved {name}").format(name=win.path.name), timeout=1.5)
        self.apply_div_setup()  # it may be a setup file, or a dialect file the setup names
        for view in self.setup_windows():  # Div sees the saved files: ask it again
            view.refresh_view()
            view.check_now()
        self.recheck_includes()  # a template may now exist
        self._rerender_after_save(win.path)
        self.lsp_saved(win.path, win.editor.lang)
        self.refresh_git_state()
        project = self.project_window()
        if project is not None:
            project.project_tree.refresh_members(win.path)  # an unfolded file shows its members as saved
        self.flow_functions_saved(win.path)
        return True

    async def save(self, win: EditorWindow, *, ask_name: bool = False) -> bool:
        if win.path is None or ask_name:
            start = win.path.parent if win.path else self.root
            dialog = FileDialog(_('Save file as'), start, name=win.path.name if win.path else "", ok_label=_('~O~K'))
            if await self.run_dialog(dialog) != Command.OK or dialog.chosen is None:
                return False
            win.path = dialog.chosen
            win.editor.set_path(dialog.chosen)
            self._relabel(win)
            if self._write(win):
                self.refresh_project()
                return True
            return False
        return self._write(win)

    def refresh_project(self) -> None:
        """Show files created outside the project window (Save as)."""
        project = self.project_window()
        if project is not None:
            project.project_tree.reload()

    async def confirm_close(self, win: EditorWindow) -> bool:
        """Ask about unsaved changes. True when the window may close."""
        if not win.dirty:
            return True
        self.raise_window(win)
        choice = await self.run_dialog(confirm_save(win.display_name))
        if choice == Command.YES:
            return await self.save(win)
        return choice == Command.NO

    async def run_dialog(self, dialog) -> Command:
        return await self.push_screen_wait(DialogScreen(dialog))

    @work(exclusive=True, group="close")
    async def close_window(self, window: Window) -> None:
        if isinstance(window, EditorWindow) and not await self.confirm_close(window):
            return
        if isinstance(window, EditorWindow):
            self.lsp_closed(window.path, window.editor.lang)
        self._remove_window(window)

    # ---------------------------------------------------------- commands
    def action_command(self, name: str) -> None:
        # Priority bindings fire even under a dialog; the dialog owns the keyboard then.
        if not isinstance(self.screen, (DialogScreen, ProgressScreen)):
            self.post_message(CommandMessage(COMMANDS[name]))  # type: ignore[arg-type]

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        # F7 / F8 / F4 / Shift+F8 are the debugger's in PHP; in a template F7 traces its render;
        # in the Simulation window they move through the playback; elsewhere the key goes on (the trace
        # window's own F7 / F8).
        if action == "command" and parameters and parameters[0] in DEBUG_KEYS:
            if self.wants_function_playback():
                return False  # a Mock Simulation's playback moves its cursor: never the debugger
            return self.debug_keys_active() or self.wants_simulation() or (parameters[0] == "TRACE" and self.traces_template())
        if action == "command" and parameters and parameters[0] == "GOTO_INCLUDE":
            # in a commit's (or a pull request's) dialog Ctrl+Enter commits: the dialog takes the key
            return not isinstance(self.focused, MessageView) and not hasattr(getattr(self.screen, "dialog", None), "action_commit")
        return True

    def traces_template(self) -> bool:
        """F7 in a Div template: Debug > Render trace."""
        win = self.active_editor()
        return win is not None and win.editor.lang == "div"

    def action_project(self) -> None:
        self.toggle_project()

    def action_window(self, number: int) -> None:
        for win in self.windows():
            if win.number == number:
                self.raise_window(win)
                return

    def on_command_message(self, message: CommandMessage) -> None:
        message.stop()
        # Program.on_command_message would exit on QUIT without asking about unsaved changes.
        message.prevent_default()
        if message.command != Command.VALID:
            self.run_command(message.command, message.info)

    @work(group="command")
    async def run_command(self, command: int, info: object = None) -> None:
        win = self.active_window()
        editor = self.active_editor()
        if command in (Command.CUT, Command.COPY, Command.PASTE) and isinstance(win, ProjectWindow):
            # Edit > Cut / Copy / Paste on the project window: its files and folders
            self.tree_action(win.project_tree, {Command.CUT: "cut", Command.COPY: "copy", Command.PASTE: "paste"}[command])
            return
        match command:
            case Command.QUIT:
                for w in self.editor_windows():
                    if not await self.confirm_close(w):
                        return
                await self.lsp_stop_all()
                if self.session is not None:
                    await self.session.stop()
                await self.web_stop()
                await self.mcp_stop()
                self.exit()
            case Command.NEW:
                self.new_file()
            case _ if command == CM_OPEN_FOLDER:
                await self.choose_folder()
            case _ if command == CM_CLOSE_FOLDER:
                await self.close_folder()
            case _ if command == CM_WELCOME:
                self.show_welcome()
            case Command.OPEN:
                start = editor.path.parent if editor and editor.path else self.root
                dialog = FileDialog(_('Open a file'), start)
                if await self.run_dialog(dialog) == Command.OK and dialog.chosen:
                    self.open_file(dialog.chosen)
            case Command.SAVE if editor or isinstance(win, (JsonTreeWindow, DialectorWindow, DivSetupWindow, FlowView)):
                await self.save(editor or win.source)  # type: ignore[union-attr]
            case Command.SAVE_AS if editor or isinstance(win, (JsonTreeWindow, DialectorWindow, DivSetupWindow, FlowView)):
                await self.save(editor or win.source, ask_name=True)  # type: ignore[union-attr]
            case Command.SAVE_ALL:
                for w in self.editor_windows():
                    if w.dirty and not await self.save(w):
                        return
            case Command.CLOSE if win:
                if not isinstance(win, EditorWindow) or await self.confirm_close(win):
                    self._remove_window(win)
            case Command.CLOSE_ALL:
                for w in list(self.windows()):
                    if isinstance(w, EditorWindow) and not await self.confirm_close(w):
                        return
                    self._remove_window(w)
            case Command.ZOOM if win:
                win.toggle_zoom()
            case Command.NEXT:
                self._cycle(forward=True)
            case Command.PREV:
                self._cycle(forward=False)
            case Command.TILE if self.desktop:
                self.desktop.tile()
            case Command.CASCADE if self.desktop:
                self.desktop.cascade()
            case Command.MENU if isinstance(self.menu_bar, DropMenuBar):
                self.menu_bar.open_first()
            case Command.UNDO if editor:
                editor.editor.action_undo()
            case Command.REDO if editor:
                editor.editor.action_redo()
            case Command.CUT if editor:
                editor.editor.action_cut()
            case Command.COPY if editor:
                editor.editor.action_copy()
            case Command.PASTE if editor:
                editor.editor.action_paste()
            case _ if command == CM_SELECT_ALL and editor:
                editor.editor.select_all()
            case _ if command == CM_DIALECTOR:
                await self.open_dialector()
            case _ if command == CM_TRANSLATE:
                await self.translate_wizard()
            case _ if command == CM_COMPOSER:
                await self.open_composer()
            case _ if command in GIT_COMMANDS:
                await self.git_command(command)
            case _ if command == CM_FORGE:
                await self.open_forge()
            case _ if command == CM_GOTO_INCLUDE and isinstance(win, FlowView):
                win.goto_target()
            case _ if command == CM_GOTO_INCLUDE and editor and self.is_flow_editor(editor) and self.flow_goto_in_code(editor):
                pass
            case _ if command == CM_GOTO_INCLUDE and editor:
                await self.goto_include(editor)
            case _ if command == CM_COMPLETE and editor:
                editor.editor.focus()
                self.call_after_refresh(editor.editor.update_completion, True)
            case _ if command == CM_PROJECT:
                self.toggle_project()
            case _ if command == CM_COLORS:
                await self.choose_colors()
            case _ if command == CM_LANGUAGE:
                await self.choose_language()
            case _ if command == CM_ICONS and info in icons_mod.MODES:
                self.set_icons(info)
            case _ if command == CM_LSP_SERVERS:
                await self.choose_servers("php")
            case _ if command == CM_HELP:
                self.open_help(self.context_topic())
            case _ if command == CM_HELP_CONTENTS:
                self.open_help(manual.contents_of(self.help_book()))
            case _ if command == CM_HELP_INDEX:
                self.open_help(manual.index_of(self.help_book()))
            case _ if command == CM_HELP_BOOKS:
                self.open_help(manual.LIBRARY)
            case _ if command == CM_HELP_FULLTEXT:
                await self.help_fulltext()
            case _ if command == CM_HELP_SEARCH:
                if editor is not None and lsp.servers_for(editor.editor.lang or "") and editor.path is not None:
                    if await self.lsp_hover(editor.editor):  # what the language server knows
                        return
                await self.help_search()
            case _ if command == CM_HELP_BACK:
                help_win = self.help_window()
                if help_win is None:
                    self.open_help(manual.contents_of(manual.DEFAULT))
                else:
                    self.raise_window(help_win)
                    help_win.action_back()
            case _ if command == CM_ABOUT:
                await self.run_dialog(about_box(f"v{__version__}"))
            case _ if command in (CM_FIND, CM_REPLACE) and editor:
                await self.search_dialog(editor, replace=command == CM_REPLACE)
            case _ if command == CM_SEARCH_AGAIN and editor:
                if self.last_search is None:
                    await self.search_dialog(editor, replace=False)
                else:
                    await self.search(editor, first=False)
            case _ if command == CM_RENDER and self.wants_simulation():
                await self.simulation_ctrl_f9()
            case _ if command in PLAYBACK_KEYS and self.wants_simulation():
                self.playback_command(*PLAYBACK_KEYS[command])
            case _ if command == CM_FLOW_SIMULATE:
                await self.simulate_command()
            case _ if command == CM_FUNCTION_SIMULATE:
                await self.function_simulate_command()
            case _ if command == CM_RENDER:
                if self.wants_run():
                    await self.run_script_command()
                elif self.wants_function_test():
                    await self.function_test_command()
                elif self.wants_flow():
                    await self.flow_command()
                else:
                    await self.render_template(progress=True)
            case _ if command == CM_TRACE and not self.wants_run():
                await self.trace_render_command()
            case _ if command in DEBUG_STEPS:
                await self.debug_resume(DEBUG_STEPS[command])
            case _ if command == CM_RESET:
                await self.debug_reset()
            case _ if command == CM_BREAKPOINT:
                await self.toggle_breakpoint()
            case _ if command == CM_EVALUATE:
                await self.evaluate()
            case _ if command == CM_ADD_WATCH:
                await self.add_watch()
            case _ if command == CM_WATCHES:
                self.show_watches()
            case _ if command == CM_CALL_STACK:
                self.show_call_stack()
            case _ if command == CM_RUN_ARGS:
                if self.wants_flow():
                    await self.flow_command()
                else:
                    await self.run_parameters()
            case _ if command == CM_RUN_TERMINAL:
                await self.run_in_terminal()
            case _ if command == CM_WEB_SERVER:
                await self.web_server_command()
            case _ if command == CM_XDEBUG:
                await self.choose_xdebug()
            case _ if command == CM_MCP_SERVER:
                await self.mcp_command()
            case _ if command == CM_FIND_IN_FILES:
                await self.find_in_files()
            case _ if command in (CM_GOTO_FILE, CM_COMMANDS):
                await self.palette(commands=command == CM_COMMANDS)
            case _ if command == CM_OUTLINE:
                self.show_outline()
            case _ if command == CM_TRACE_RENDER:
                await self.trace_render_command()
            case _ if command == CM_OUTPUT:
                output = self.output_window()
                if output is not None:
                    self.raise_window(output)
                else:
                    await self.render_template()
            case _ if command == CM_DATA_FILE:
                await self.choose_data_file()
            case _ if command == CM_DATA_REFRESH:
                await self.refresh_template_data()
            case _ if command == CM_DATA_PROVIDER:
                await self.data_provider_box()
            case _ if command == CM_EDIT_DATA:
                self.edit_data()
            case _ if command == CM_CHECK:
                await self.check_command()
            case _ if command == CM_MESSAGES:
                self.show_messages()
            case _ if command in (CM_NEXT_ERROR, CM_PREV_ERROR):
                self.jump_to_diagnostic(forward=command == CM_NEXT_ERROR)
            case _ if command == CM_DATA_TREE:
                self.toggle_data_tree()
            case _ if command == CM_FLOW_MODEL:
                source = self.flow_source()
                if source is None:
                    self.notify(_('Open a Runner Flow first: a YAML file whose root has blocks'), timeout=3)
                elif isinstance(win, FlowWindow):
                    self.flow_to_code(win)
                else:
                    self.open_flow_window(source, "structure")
            case _ if command == CM_FLOW_DESIGN:
                source = self.flow_source()
                if source is None:
                    self.notify(_('Open a Runner Flow first: a YAML file whose root has blocks'), timeout=3)
                elif isinstance(win, FlowDesignWindow):
                    self.flow_to_code(win)
                else:
                    self.open_flow_design(source)
            case _ if command == CM_FLOW_FUNCTIONS:
                self.open_flow_functions(self.flow_source() or (win.source if isinstance(win, FunctionsWindow) else None))
            case _ if command == CM_DIV_ENGINE:
                await self.choose_engine()
            case _ if command == CM_DIV_SETUP:
                await self.open_div_setup()
            case _ if command == CM_GOTO_LINE and editor:
                ed = editor.editor
                dialog = GotoLineDialog(ed.cursor_location[0] + 1)
                if await self.run_dialog(dialog) == Command.OK and dialog.line:
                    row = min(dialog.line, ed.document.line_count) - 1
                    ed.move_cursor((row, 0), center=True)
        self.update_status()

    # ------------------------------------------------------------ search
    def _initial_query(self, ed: DivEditor) -> str:
        """Selected text (one line) or the word at the cursor, else the last query."""
        selected = ed.selected_text
        if selected and "\n" not in selected:
            return selected
        row, col = ed.cursor_location
        for m in re.finditer(r"\w+", ed.document.get_line(row)):
            if m.start() <= col <= m.end():
                return m.group()
        return self.search_query

    async def search_dialog(self, win: EditorWindow, *, replace: bool) -> None:
        dialog = SearchDialog(
            replace=replace,
            query=self._initial_query(win.editor),
            replacement=self.search_replacement,
            options=self.search_options,
        )
        result = await self.run_dialog(dialog)
        if result not in (Command.OK, CM_CHANGE_ALL):
            return
        self.search_query = dialog.search_text
        self.search_options = dialog.options
        if replace:
            self.search_replacement = dialog.replacement
        self.last_search = "replace" if replace else "find"
        await self.search(win, first=True, change_all=result == CM_CHANGE_ALL)

    @staticmethod
    def _select(ed: DivEditor, start: int, end: int) -> None:
        doc = ed.document
        ed.selection = Selection(doc.get_location_from_index(start), doc.get_location_from_index(end))
        ed.reveal_cursor()

    async def search(self, win: EditorWindow, *, first: bool, change_all: bool = False) -> None:
        """Run the stored find / replace from the cursor (or the scope edge on the first run)."""
        ed, opts = win.editor, self.search_options
        try:
            pattern = compile_pattern(self.search_query, opts)
        except SearchError as exc:
            await self.run_dialog(information(_('Error'), str(exc)))
            return
        doc, text = ed.document, ed.text
        if first and opts.entire_scope:
            pos = len(text) if opts.backward else 0
        else:
            sel_start, sel_end = sorted((ed.selection.start, ed.selection.end))
            pos = doc.get_index_from_location(sel_start if opts.backward else sel_end)
        try:
            if self.last_search == "replace":
                count, found = await self._replace(ed, pattern, pos, change_all)
            else:
                m = find(text, pattern, pos, backward=opts.backward)
                found, count = m is not None, 0
                if m:
                    self._select(ed, m.start(), m.end())
        except SearchError as exc:
            await self.run_dialog(information(_('Error'), str(exc)))
            return
        if not found:
            await self.run_dialog(information(_('Information'), _('Search string not found.')))
        elif count > 1:
            self.notify(_('{count} occurrences replaced').format(count=count), timeout=2)

    async def _replace(self, ed: DivEditor, pattern: re.Pattern[str], pos: int, change_all: bool) -> tuple[int, bool]:
        """Replace one occurrence, or all of them with ``change_all``. Returns (replaced, found)."""
        opts, repl, doc = self.search_options, self.search_replacement, ed.document
        loc = doc.get_location_from_index
        if change_all and not opts.prompt:
            # One edit, so a single undo restores everything.
            text = ed.text
            if opts.backward:
                new, count = replace_all(text[:pos], pattern, repl, opts)
                if count:
                    ed.replace(new, (0, 0), loc(pos), maintain_selection_offset=False)
            else:
                new, count = replace_all(text, pattern, repl, opts, start=pos)
                if count:
                    ed.replace(new[pos:], loc(pos), doc.end, maintain_selection_offset=False)
            return count, count > 0
        count, found, ask = 0, False, opts.prompt
        while (m := find(ed.text, pattern, pos, backward=opts.backward)) is not None:
            found = True
            self._select(ed, m.start(), m.end())
            if ask:
                answer = await self.run_dialog(replace_prompt())
                if answer == Command.CANCEL:
                    break
                if answer == CM_CHANGE_ALL:
                    ask, change_all = False, True
                elif answer == Command.NO:
                    pos = m.start() if opts.backward else m.end()
                    if change_all:
                        continue
                    break
            new = expand(m, repl, opts)
            result = ed.replace(new, loc(m.start()), loc(m.end()), maintain_selection_offset=False)
            ed.selection = Selection(loc(m.start()), result.end_location)
            count += 1
            pos = m.start() if opts.backward else m.start() + len(new)
            if not change_all:
                break
        return count, found

    # ---------------------------------------------------------------- run
    def output_window(self) -> OutputWindow | None:
        return next((w for w in self.windows() if isinstance(w, OutputWindow)), None)

    def messages_window(self) -> MessagesWindow | None:
        return next((w for w in self.windows() if isinstance(w, MessagesWindow)), None)

    def window_for(self, path: Path) -> EditorWindow | None:
        return next((w for w in self.editor_windows() if w.path == path), None)

    # ------------------------------------------------- the project's Div setup
    def div_setup(self) -> div_setup.DivSetup:
        """The project's Div setup (.div/setup.json and ~/.div/setup.json), as it is now."""
        return div_setup.load(self.root)

    def apply_div_setup(self) -> div_setup.DivSetup:
        """What the setup changes on divide's side: the template and data extensions,
        the project's dialect in every template; asks once to trust its PHP settings."""
        setup = self.div_setup()
        if setup is getattr(self, "_applied_setup", None):
            return setup
        self._applied_setup = setup
        languages.set_project_extensions(
            setup.template_ext if setup.template_ext != ".tpl" else None,
            setup.data_ext if setup.data_ext != ".json" else None,
        )
        for win in self.editor_windows():
            win.editor.roots = self.template_roots()
            win.editor.set_base_dialect(setup.dialect)
        if self.is_mounted:
            self.recheck_includes()
        if setup.untrusted is not None and setup.untrusted.digest not in self._trust_asked:
            self._trust_asked.add(setup.untrusted.digest)
            self.call_after_refresh(lambda: self.run_worker(self.ask_div_trust(setup.untrusted)))
        return setup

    async def ask_div_trust(self, untrusted: div_setup.Untrusted) -> bool:
        """The project's setup lets its templates call PHP functions: only if the user says so."""
        calls = [*untrusted.functions, *(f"{prefix} -> {fn}" for prefix, fn in untrusted.modifiers.items())]
        text = _("{file} lets this project's templates call PHP:\n\n{calls}\n\nTrust these settings? "
                 "(Until they change; Options > Div setup can trust them later.)").format(
            file=self._relative(untrusted.file), calls=", ".join(calls) or "-")
        if await self.run_dialog(confirm(_('Div setup'), text)) != Command.YES:
            return False
        div_setup.trust(untrusted)
        self.apply_div_setup()
        self.notify(_("PHP settings of the project trusted"), timeout=2)
        return True

    def setup_windows(self) -> list[DivSetupWindow]:
        return [w for w in self.windows() if isinstance(w, DivSetupWindow)]

    async def open_div_setup(self, *, user: bool = False) -> None:
        """Options > Div setup: the project's setup file (or the user's), section by section."""
        editor = self.active_editor()
        if not user and self.folder is None and (editor is None or editor.path is None):
            await self.no_folder()  # no project, no file: whose setup would it be
            return
        file = div_setup.user_file() if user else div_setup.project_file(self.root)
        source = self.open_file(file)  # a new file: an empty buffer, F2 creates it
        if source is None:
            return
        view = next((w for w in self.setup_windows() if w.source is source), None)
        if view is None:
            view = DivSetupWindow(source, self.root, user=user, number=self._free_number())
            for attr in ("offset", "width", "height"):
                setattr(view.styles, attr, getattr(source.styles, attr))
            self.insert_window(view)
        else:
            self.raise_window(view)

    async def check_div_setup(self):
        """Div's verdict on the saved setup (``setup_check``), or why it cannot say."""
        engine = self.find_div_engine([self.root]) if shutil.which("php") else None
        if engine is None:
            return _("Div was not found (Options > Div engine, or the setup's engine)")
        try:
            return await check_setup(engine, cwd=self.root)
        except RenderError as exc:
            return str(exc)

    def div_setup_action(self, win: DivSetupWindow, action: str) -> None:
        self._div_setup_action(win, action)

    @work(group="div-setup")
    async def _div_setup_action(self, win: DivSetupWindow, action: str) -> None:
        setup = self.div_setup()
        if action == "menu":
            from textual_vision.menus import Menu, MenuItem as Item, Separator as Sep
            from divide.ui.explorer import LocalMenu

            items = [
                Item(_('~E~dit section...'), CM_DS_EDIT, _('Enter')),
                Item(_("~R~estore Div's defaults"), CM_DS_RESTORE, _('Del')),
                Sep(),
                Item(_("~P~roject's setup") if win.user else _("~U~ser's setup (all projects)"), CM_DS_SCOPE),
                Item(_('Edit as ~J~SON'), CM_DS_JSON, "Ctrl+T"),
            ]
            if setup.dialect_source is not None:
                items.append(Item(_('~D~ialect in the Dialector'), CM_DS_DIALECT))
            if setup.untrusted is not None:
                items.append(Item(_("~T~rust the project's PHP settings..."), CM_DS_TRUST))
            items += [Sep(), Item(_('~C~heck with Div'), CM_DS_CHECK)]
            region = win.sections.content_region
            at = (region.x + 2, region.y + max(0, win.section_index - win.sections.scroll_offset.y))
            command = await self.push_screen_wait(LocalMenu(Menu(items=items), at))
            action = {
                CM_DS_EDIT: "edit", CM_DS_RESTORE: "restore", CM_DS_SCOPE: "scope", CM_DS_JSON: "json",
                CM_DS_DIALECT: "dialect", CM_DS_TRUST: "trust", CM_DS_CHECK: "check",
            }.get(command, "")
        section = win.section
        match action:
            case "edit":
                if not section.fields:
                    await self.run_dialog(information(section.title, section.about))
                    return
                if not await win.can_rewrite():
                    return
                suggestions = {}
                if any(f.key == "engine" for f in section.fields) and (found := self.find_div_engine([self.root])):
                    suggestions["engine"] = str(found)
                base = (win.source.path or self.root / ".div" / "setup.json").parent.parent
                dialog = SetupSectionDialog(section, win.data, win.source.path or base, base, suggestions)
                if await self.run_dialog(dialog) == Command.OK:
                    data = json.loads(json.dumps(win.data, default=str))
                    for key, value in dialog.values.items():
                        setup_set_value(data, key, value, remove=value is None)
                    win.write(data)
            case "restore":
                if not section.fields or not await win.can_rewrite():
                    return
                text = _("Put {section} back to Div's defaults in this file?").format(section=section.title)
                if await self.run_dialog(confirm(_('Div setup'), text)) == Command.YES:
                    data = json.loads(json.dumps(win.data, default=str))
                    for f in section.fields:
                        setup_set_value(data, f.key, None, remove=True)
                    win.write(data)
            case "scope":
                await self.open_div_setup(user=not win.user)
                return
            case "json":
                self.raise_window(win.source)
                return
            case "dialect":
                if setup.dialect_source is not None:
                    self.open_file(setup.dialect_source)
                    await self.open_dialector()
                return
            case "trust":
                if setup.untrusted is not None:
                    await self.ask_div_trust(setup.untrusted)
                win.refresh_view()
                win.check_now()
            case "check":
                win.check_now()
        if win.is_attached:
            win.sections.focus()
        self.update_status()

    def template_roots(self) -> list[Path]:
        """Where Div looks for templates besides the template's folder: the project, and
        the setup's packages, repository and include paths."""
        return workbench.template_roots(self.root)

    def data_file_for(self, template: Path) -> Path:
        return self.data_files.get(template) or workbench.data_file(self.root, template)

    def template_for_data(self, data: Path) -> Path | None:
        for template, chosen in self.data_files.items():
            if chosen == data:
                return template
        sibling = data.with_suffix(self.div_setup().template_ext)
        return sibling if sibling.exists() or self.window_for(sibling) else None

    def render_target(self) -> Path | None:
        """The template to render: the active one, the one whose data is active, or the last one."""
        win = self.active_editor()
        if win is not None and win.path is not None:
            if win.editor.div_enabled:
                return win.path
            if win.path.suffix in (".json", self.div_setup().data_ext) and (template := self.template_for_data(win.path)):
                return template
        return self.last_template

    def _text_of(self, path: Path) -> str | None:
        """Editor buffer when the file is open (unsaved changes count), else the file."""
        if (win := self.window_for(path)) is not None:
            return win.editor.text
        try:
            return path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return None

    def completion_data_for(self, editor: DivEditor) -> object:
        """The data JSON of the template in ``editor`` (decoded; the last good one while it is broken)."""
        if editor.path is None:
            return self._with_setup_variables(None)
        if editor.path in self.invalid_providers:  # a provider meant, not valid: no data at all
            return self._with_setup_variables(None)
        if self.provider_for(editor.path) is not None:  # its snapshot or nothing (the provider never runs here)
            snap = self.provider_snapshot(editor.path)
            return self._with_setup_variables(snap.data if snap is not None and snap.usable else None)
        data_path = self.data_file_for(editor.path)
        text = self._text_of(data_path)
        if text is None:
            return self._with_setup_variables(None)
        cached = self._completion_cache.get(data_path)
        if cached is not None and cached[0] == text:
            return self._with_setup_variables(cached[1])  # the setup may have changed since
        try:
            value = divjson.loads(text)
        except divjson.DivJsonError:
            return self._with_setup_variables(cached[1] if cached is not None else None)
        self._completion_cache[data_path] = (text, value)
        return self._with_setup_variables(value)

    def _with_setup_variables(self, data: object) -> object:
        """The data with the setup's globals and system variables (the data wins, as in Div)."""
        extra = self.div_setup().variables()
        if not extra:
            return data
        return {**extra, **data} if isinstance(data, dict) else (extra if data is None else data)

    # ------------------------------------------------- dialect and includes
    # divide never looks for a template's dialect file or its included templates
    # itself: Div does (getTplPath, getFileContents, jsonDecode, through the PHP
    # bridge, with the template's path and the render's cwd).
    @on(DivEditor.IncludesChanged)
    @on(DivEditor.DialectRefChanged)
    def _includes_changed(self, event: DivEditor.IncludesChanged | DivEditor.DialectRefChanged) -> None:
        ed = event.editor
        timer = self._include_timers.pop(id(ed), None)
        if timer is not None:
            timer.stop()  # type: ignore[attr-defined]
        self._include_timers[id(ed)] = self.set_timer(0.4, lambda: self.resolve_includes_of(ed))

    @on(DivEditor.CheckRequested)
    def _check_requested(self, event: DivEditor.CheckRequested) -> None:
        """PHP changed: ask PHP (``php -l``) once the typing pauses; a Runner Flow: ask Runner."""
        ed = event.editor
        if ed.lang == "yaml":
            timer = self._include_timers.pop(("flow", id(ed)), None)
            if timer is not None:
                timer.stop()  # type: ignore[attr-defined]
            self._include_timers[("flow", id(ed))] = self.set_timer(0.6, lambda: self.check_flow(ed))
            return
        self.lsp_changed(ed)
        timer = self._include_timers.pop(("lint", id(ed)), None)
        if timer is not None:
            timer.stop()  # type: ignore[attr-defined]
        self._include_timers[("lint", id(ed))] = self.set_timer(0.5, lambda: (self.lint_php(ed), self.follow_outline()))

    @work(group="lint")
    async def lint_php(self, ed: DivEditor) -> None:
        self._include_timers.pop(("lint", id(ed)), None)
        if ed.lang != "php":
            return
        text = ed.text
        found = await php.lint(text)
        if found is not None and ed.text == text:
            ed.set_lint(found)
        self.update_status()

    def recheck_includes(self) -> None:
        """Files changed: ask Div again about every open template's dialect and includes."""
        for win in self.editor_windows():
            if win.editor.div_enabled and (win.editor.include_set or win.editor._dialect_ref):
                self.resolve_includes_of(win.editor)

    def _include_engine(self, template: Path) -> Path | None:
        return workbench.engine_for(self.root, template)

    def find_div_engine(self, start_dirs: list[Path]) -> Path | None:
        """Div's engine: $DIVIDE_DIV_PHP, the project's Div setup, Options > Div engine, then vendor/."""
        return workbench.find_div_engine(self.root, start_dirs)

    async def _resolve(self, ed: DivEditor, includes: list[str]) -> dict[str, IncludeTarget] | None:
        assert ed.path is not None
        engine = self._include_engine(ed.path)
        if engine is None:
            return None
        return await workbench.include_targets(engine, self.root, ed.path, includes, ed.dialect,
                                               history=self._history_for(ed.path))

    def _history_for(self, template: Path) -> list[Path]:
        return [self.last_template] if self.last_template and self.last_template != template else []

    async def _dialect_from_div(self, ed: DivEditor, ref: str) -> Dialect | None:
        """The dialect Div loads for ``@_DIALECT = ref`` (None: no Div to ask)."""
        assert ed.path is not None
        engine = self._include_engine(ed.path)
        if engine is None:
            return None
        return await workbench.dialect_from_div(engine, self.root, ed.path, ref, history=self._history_for(ed.path),
                                                describe=self._project_relative)

    @work(group="includes")
    async def resolve_includes_of(self, ed: DivEditor) -> None:
        """Ask Div about the template: which dialect its @_DIALECT loads, where its includes lead."""
        self._include_timers.pop(id(ed), None)
        if not ed.div_enabled or ed.path is None:
            ed.set_include_targets({})
            return
        ref = ed._dialect_ref
        if ref:
            dialect = await self._dialect_from_div(ed, ref)
            if dialect is not None:
                ed.set_engine_dialect(ref, dialect)
        if not ed.include_set:
            ed.set_include_targets({})
            return
        gen = self._include_gen[id(ed)] = self._include_gen.get(id(ed), 0) + 1
        targets = await self._resolve(ed, sorted(ed.include_set))
        if targets is not None and self._include_gen.get(id(ed)) == gen:
            ed.set_include_targets(targets)

    async def goto_include(self, win: EditorWindow) -> None:
        """Open the template that the include under the cursor leads to (Div decides which)."""
        ed = win.editor
        if ed.lang == "php":
            await self.goto_file_named(win)
            return
        if not ed.div_enabled:
            return
        offset = ed.document.get_index_from_location(ed.selection.end)
        hit = include_at(ed.text, ed.tokens, ed.dialect, offset)
        if hit is None:
            self.notify(_('Put the cursor on a {% %} or {%% %%} include'), timeout=2)
            return
        raw = hit[2]
        if win.path is None:
            await self.run_dialog(information(_('Go to include'), SAVE_FIRST))
            return
        if self._include_engine(win.path) is None:
            await self.run_dialog(information(_('Go to include'), _('Div was not found (see Options > Div engine): only Div knows where an include leads.')))
            return
        targets = await self._resolve(ed, [raw])
        target = (targets or {}).get(raw)
        if target is None:
            return
        if target.file is not None:
            self.open_file(target.file)
            return
        # Not found: offer to create it where Div looks first, next to the template.
        ext = self.div_setup().template_ext
        name = target.path if target.path.endswith(ext) else target.path + ext
        new = (win.path.parent / name).resolve()
        rel = self._project_relative(new)
        if await self.run_dialog(confirm(_('Go to include'), _('Div cannot find {path}. Create {rel}?').format(path=target.path, rel=rel))) != Command.YES:
            return
        try:
            new.parent.mkdir(parents=True, exist_ok=True)
            new.touch()
        except OSError as exc:
            await self.run_dialog(information(_('Go to include'), _('Cannot create {rel}: {exc}').format(rel=rel, exc=exc.strerror or exc)))
            return
        self.refresh_project()
        self.recheck_includes()
        self.open_file(new)

    async def goto_file_named(self, win: EditorWindow) -> None:
        """PHP: open the file a string under the cursor names (``new div('page.tpl')``,
        ``include 'menu.php'``), next to the file or in the project."""
        ed = win.editor
        row, col = ed.selection.end
        line = ed.document.get_line(row)
        name = None
        for m in re.finditer(r"'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\"", line):
            if m.start() <= col <= m.end():
                name = m.group(1) if m.group(1) is not None else m.group(2)
                break
        if not name:
            if not await self.lsp_definition(win):
                self.notify(_('Put the cursor on a symbol or on a string with a file name (no language server: Options > Language servers)'), timeout=3)
            return
        bases = ([win.path.parent] if win.path is not None else []) + [self.root]
        for base in bases:
            for candidate in (name, name + self.div_setup().template_ext):
                path = (base / candidate).resolve()
                if path.is_file():
                    self.open_file(path)
                    return
        self.notify(_('{name}: no such file next to {display_name} or in the project').format(name=name, display_name=win.display_name), timeout=3)

    def _render_layout(self, template: Path, output: OutputWindow, messages: MessagesWindow | None) -> None:
        """First render: template on the left, output on the right, messages below."""
        desktop = self.desktop
        if desktop is None:
            return
        project = self.project_window()
        left = ProjectWindow.WIDTH if project is not None and not project.zoomed else 0
        width, height = (desktop.size.width or 80) - left, desktop.size.height or 24
        top_height = height - 8 if messages is not None else height
        half = width // 2
        source = self.window_for(template)
        if source is not None:
            source.styles.offset = (left, 0)
            source.styles.width, source.styles.height = half, top_height
        output.styles.offset = (left + half, 0)
        output.styles.width, output.styles.height = width - half, top_height
        if messages is not None:
            messages.styles.offset = (left, top_height)
            messages.styles.width, messages.styles.height = width, 8

    async def render_template(self, *, keep_focus: bool = False, progress: bool = False) -> None:
        """Render the target template. ``keep_focus`` (re-render after a save) leaves the active window on top."""
        previous = self.active_window()
        active = self.active_editor()
        if not keep_focus and active is not None and active.path is None and active.editor.div_enabled:
            # Convention: templates are saved before Div sees them. Div could take the
            # code alone, but its includes and data file are found from where it lives.
            await self.run_dialog(information(_('Render'), SAVE_FIRST))
            return
        inputs = await self.render_inputs("Render")
        if inputs is None:
            return
        template, engine, code, data_path, data = inputs
        try:
            with self.busy(f"Rendering {template.name}..."):
                job = render(engine, template, code, data, cwd=self.root)
                if progress:
                    dialog = ProgressDialog(_('Rendering'), [
                        (_('Template'), self._relative(template)),
                        (_('Data'), self._relative(data_path) if data is not None else _('(none)')),
                        (_('Engine'), self._relative(engine)),
                    ])
                    result = await run_with_progress(self, dialog, job, self._render_verdict)
                    if result is None:
                        return
                else:
                    result = await job
        except RenderError as exc:
            await self.run_dialog(information(_('Render'), str(exc)))
            return
        self.last_template = template
        data_note = data_path.name if data is not None else _('no data')
        summary = f"{template.name} + {data_note} · Div {result.version or '?'} · {result.seconds:.2f}s"
        output = self.output_window()
        first = output is None
        if output is None:
            output = OutputWindow(number=self._free_number())
            self.insert_window(output)
        output.show(template, result.output, summary)
        self.render_messages = result.messages
        messages = self.messages_window()
        serious = result.serious
        if serious and messages is None:
            messages = self._open_messages_window(layout=False)
        self.refresh_messages(template)
        if first:
            self._render_layout(template, output, messages if serious else None)
        if keep_focus and previous is not None and previous.is_attached:
            self.raise_window(previous)
        else:
            self.raise_window(output)
            if serious and messages is not None:
                self.raise_window(messages)
        self.notify((_('Render failed: ') if result.fatal else _("Rendered ")) + summary, timeout=3,
                    severity="error" if result.fatal else "information")
        self.update_status()

    async def render_inputs(self, title: str) -> tuple[Path, Path, str, Path, str | None] | None:
        """What a render takes: template, engine, the template's text, data file and its text
        (None after telling why not)."""
        template = self.render_target()
        if template is None:
            await self.run_dialog(information(title, _('Open a Div template (.tpl) to render it.')))
            return None
        engine = self.find_div_engine([template.parent, self.root])
        if engine is None:
            await self.run_dialog(
                information(
                    title,
                    _('Div was not found.\n\nInstall it in the project (composer require divengine/div) or set its path in Options > Div engine.'),
                )
            )
            return None
        code = self._text_of(template)
        if code is None:
            await self.run_dialog(information(title, _('Cannot read {name}.').format(name=template.name)))
            return None
        if template in self.invalid_providers:  # a provider meant, not valid: never the convention instead
            await self.invalid_provider(title, template)
            return None
        if self.provider_for(template) is not None:  # its snapshot: never another file in its place
            provided = self.provider_data(template)
            if provided is None and await self.no_snapshot(title, template):
                provided = self.provider_data(template)
            if provided is None:
                return None
            return template, engine, code, provided[0], provided[1]
        data_path = self.data_file_for(template)
        data = self._text_of(data_path) if data_path.exists() or self.window_for(data_path) else None
        return template, engine, code, data_path, data

    @staticmethod
    def _render_verdict(result) -> tuple[str, bool, list[tuple[str, str]]]:
        serious = result.serious
        rows = [(_("Engine"), f"Div {result.version or '?'}"), (_("Output"), size_text(result.output)),
                (_("Messages"), _('{count} to look at').format(count=len(serious)) if serious else _("none"))]
        if result.fatal:
            return _("Errors"), False, rows
        return (_("Warnings"), False, rows) if serious else (_("Success"), True, rows)

    async def check_command(self) -> None:
        """Alt+F9: check the file under the progress box, then the Messages window."""
        target = self.flow_source() or self._check_target()
        if target is None:
            self.show_messages(announce=True)
            return
        ed = target.editor

        async def job() -> list:
            if ed.is_flow:
                await self._check_flow(ed)  # Runner's compiler and the lookups
            elif ed.lang == "php":
                text = ed.text
                found = await php.lint(text)
                if found is not None and ed.text == text:
                    ed.set_lint(found)
            return list(ed.diagnostics)

        def verdict(diagnostics: list) -> tuple[str, bool, list[tuple[str, str]]]:
            errors = sum(d.severity == "error" for d in diagnostics)
            warnings = len(diagnostics) - errors
            rows = [(_("Errors"), str(errors)), (_("Warnings"), str(warnings))]
            if errors:
                return _("Errors"), False, rows
            return (_("Warnings"), False, rows) if warnings else (_("Success"), True, rows)

        dialog = ProgressDialog(_('Checking'), [
            (_('File'), target.display_name),
            (_('Language'), self._lang_title(ed)),
            (_('Lines'), f"{ed.document.line_count:,}"),
        ])
        if await run_with_progress(self, dialog, job(), verdict) is None:
            return
        self.show_messages()
        self.update_status()

    # ---------------------------------------------------------- messages
    def _check_target(self) -> EditorWindow | None:
        """The template the Messages window talks about: the active one, else the last rendered."""
        win = self.active_editor()
        if win is not None and win.editor.checked:
            return win
        if isinstance(self.active_window(), FlowView):
            return self.active_window().source
        if self._focused_template is not None and self._focused_template.is_attached:
            return self._focused_template
        if self.last_template is not None:
            return self.window_for(self.last_template)
        return None

    @staticmethod
    def _lang_title(editor: DivEditor) -> str:
        info = languages.language(editor.lang)
        return info.title if info else _('plain text')

    def message_items(self, template: Path | None = None) -> list[MessageItem]:
        win = self.window_for(template) if template is not None else self._check_target()
        items: list[MessageItem] = []
        if win is not None and win.editor.checked:
            name = win.display_name
            text = win.editor.text
            for d in win.editor.diagnostics:
                line, col = line_col(text, d.start)
                label = _('Error') if d.severity == "error" else _('Warning')
                items.append(MessageItem(f"{name}({line},{col}): {label}: {d.message}", win.path, d.start, d.end))
            if not win.editor.diagnostics:
                items.append(MessageItem(_('{name}: no {editor} errors').format(name=name, editor=self._lang_title(win.editor))))
        items.extend(self.run_items(win.path if win is not None else template))
        items.extend(self.provider_items(win.path if win is not None else template))
        rendered = win.path if win is not None else template
        if self.render_messages and rendered is not None and rendered == self.last_template:
            order = {"FATAL": 0, "SETUP": 1, "DATA": 2, "WARNING": 3, "PHP": 4, "NOTE": 5}
            items.append(MessageItem(_('── render of {name} ──').format(name=rendered.name)))
            for m in sorted(self.render_messages, key=lambda m: order.get(m.level, 9)):
                if m.path is not None:  # a setting of the Div setup: Enter goes to it
                    items.append(MessageItem(f"{m.level}: {self._relative(m.path)}: {m.text}", m.path, m.offset, m.offset))
                else:
                    items.append(MessageItem(f"{m.level}: {m.text}"))
        return items

    def refresh_messages(self, template: Path | None = None) -> None:
        window = self.messages_window()
        if window is not None:
            window.show(self.message_items(template))

    def _open_messages_window(self, *, layout: bool = True, window: LocationsWindow | None = None) -> LocationsWindow:
        """The Messages window (or ``window``, another list of places) along the bottom."""
        window = window if window is not None else MessagesWindow(number=self._free_number())
        if layout and self.desktop is not None:
            project = self.project_window()
            left = ProjectWindow.WIDTH if project is not None and not project.zoomed else 0
            width, height = (self.desktop.size.width or 80) - left, self.desktop.size.height or 24
            top = max(0, height - 8)
            window.styles.offset = (left, top)
            window.styles.width, window.styles.height = width, min(8, height)
            # Like Turbo Pascal: the editors end where the message window starts.
            for other in self.windows():
                if other is window or other.zoomed:
                    continue
                y = int(other.styles.offset.y.value) if other.styles.offset.y else 0
                bottom = y + (other.size.height or height)
                if bottom > top and top - y >= 5:
                    other.styles.height = top - y
        self.insert_window(window)
        return window

    def show_messages(self, *, announce: bool = False) -> None:
        """Run > Check / Window > Messages: open (or raise) the Messages window."""
        target = self._check_target()
        window = self.messages_window() or self._open_messages_window()
        window.show(self.message_items())
        self.raise_window(window)
        self.call_after_refresh(window.list.tv_select_self)
        if announce and target is not None:
            errors = sum(d.severity == "error" for d in target.editor.diagnostics)
            warnings = len(target.editor.diagnostics) - errors
            self.notify(
                f"{target.display_name}: {errors} error(s), {warnings} warning(s)" if errors or warnings else _('{display_name}: no {editor} errors').format(display_name=target.display_name, editor=self._lang_title(target.editor)),
                timeout=2,
                severity="error" if errors else "information",
            )

    def goto_location(self, path: Path | None, start: int, end: int | None = None) -> None:
        win = self.window_for(path) if path is not None else None
        if win is None and path is not None:
            win = self.open_file(path)
        if win is not None:
            self._select_in(win, start, end)

    def _select_in(self, win: EditorWindow, start: int, end: int | None = None) -> None:
        """Raise ``win`` and select [start, end) in it."""
        self.raise_window(win)
        ed = win.editor
        doc = ed.document
        ed.selection = Selection(doc.get_location_from_index(start), doc.get_location_from_index(end if end is not None else start))
        ed.reveal_cursor()
        ed.focus()
        messages = self.messages_window()
        if messages is not None:
            for index, item in enumerate(messages.items):
                if item.path == win.path and item.start == start:
                    messages.list.focus_original(index)
                    break
        self.update_status()

    def jump_to_diagnostic(self, *, forward: bool) -> None:
        win = self.active_editor()
        if win is None or not win.editor.checked:
            win = self._check_target()
        if win is None or not win.editor.diagnostics:
            self.notify(_("No {language} errors").format(language=self._lang_title(win.editor) if win else "Div"), timeout=1.5)
            return
        ed = win.editor
        here = ed.document.get_index_from_location(ed.selection.start)
        diags = win.editor.diagnostics
        if forward:
            target = next((d for d in diags if d.start > here), diags[0])
        else:
            target = next((d for d in reversed(diags) if d.start < here), diags[-1])
        self._select_in(win, target.start, target.end)

    def _rerender_after_save(self, path: Path) -> None:
        template = self.last_template
        if self.output_window() is None or template is None:
            return
        if path == template or path == self.data_file_for(template):
            self.rerender()

    @work(group="render")
    async def rerender(self) -> None:
        await self.render_template(keep_focus=True)

    def load_data_files(self) -> None:
        """The data files chosen for the project's templates (``.div/data-files.json``); none without a folder."""
        self.data_files = {}
        self.data_providers = {}
        self.invalid_providers = {}
        if self.folder is None:
            return
        choices = datafiles.load(self.folder)
        self.data_files = choices.chosen
        self.data_providers = choices.providers
        self.invalid_providers = choices.invalid
        for problem in choices.problems:
            self.notify(problem, severity="warning", timeout=8)

    def _remember_data_file(self, template: Path, data: Path | None) -> None:
        """The choice in this session and, for a project's files, in ``.div/data-files.json``."""
        self.data_providers.pop(template, None)  # a data file, or the convention, replaces a provider
        self.invalid_providers.pop(template, None)
        if data is None:
            self.data_files.pop(template, None)
        else:
            self.data_files[template] = data
        problem = datafiles.choose(self.folder, template, data) if self.folder is not None else None
        if data is None:
            text = _('{name} renders with {name2} (Div\'s convention)').format(
                name=template.name, name2=self.data_file_for(template).name)
        else:
            text = _('{name} renders with {name2}').format(name=template.name, name2=data.name)
        self.notify(text + ("\n" + problem if problem else ""), severity="warning" if problem else "information",
                    timeout=6 if problem else 2)

    async def choose_data_file(self) -> None:
        template = self.render_target()
        if template is None:
            await self.run_dialog(information(_('Data file'), _('Open a Div template first.')))
            return
        current = self.data_file_for(template)
        chosen = template in self.data_files or template in self.data_providers or template in self.invalid_providers
        extra = [(_('~D~efault'), CM_DATA_DEFAULT, "default")] if chosen else []
        dialog = FileDialog(_('Data for {name}').format(name=template.name), current.parent, name=current.name,
                            pattern="*.json", ok_label=_('~O~K'), buttons=extra)
        command = await self.run_dialog(dialog)
        if command == Command.OK and dialog.chosen:
            self._remember_data_file(template, dialog.chosen)
        elif command == CM_DATA_DEFAULT:
            self._remember_data_file(template, None)

    def edit_data(self) -> None:
        """Open the template's data file (a new one if it does not exist yet)."""
        template = self.render_target()
        if template is None:
            self.notify(_('Open a Div template first'), severity="warning")
            return
        if (found := self.provider_for(template)) is not None and self.folder is not None:
            self.open_file(self.folder / found.php)  # its data is what this script prints
            self.notify(_('{template} takes its data from {script}: Run > Refresh template data').format(
                template=template.name, script=found.php), timeout=4)
            return
        win = self.open_file(self.data_file_for(template))
        if win is not None and not win.path.exists() and not win.editor.text:
            win.editor.load_text("{\n    \n}\n")
            win.saved_text = ""
            win.editor.move_cursor((1, 4))

    def tree_windows(self) -> list[JsonTreeWindow]:
        return [w for w in self.windows() if isinstance(w, JsonTreeWindow)]

    # ---------------------------------------------------------- help
    def help_window(self) -> HelpWindow | None:
        return next((w for w in self.windows() if isinstance(w, HelpWindow)), None)

    def help_book(self) -> str:
        """The book the help window shows, else divide's."""
        win = self.help_window()
        return win.book if win is not None else manual.DEFAULT

    def open_help(self, target: str) -> None:
        """Show a help topic (``book:Page`` or ``book:Page#anchor``) in the help window."""
        win = self.help_window()
        if win is not None:
            self.raise_window(win)
            if win.view.name_ != manual.qualify(target) or "#" in target:
                win.open(target)
            return
        win = HelpWindow(target, number=self._free_number())
        width = self.desktop.size.width or 80
        height = self.desktop.size.height or 24
        win.styles.width = min(width, 80)
        win.styles.height = max(10, height - 2)
        win.styles.offset = ((width - min(width, 80)) // 2, 1 if height > 12 else 0)
        self.insert_window(win)

    def context_topic(self) -> str:
        """F1: the topic of the active window (Turbo Pascal's context help)."""
        active = self.active_window()
        if isinstance(active, HelpWindow):
            return "Help"
        if isinstance(active, DialectorWindow):
            return "Dialector"
        if isinstance(active, DivSetupWindow):
            return "Div-Setup"
        if isinstance(active, JsonTreeWindow):
            return "Data-Files"
        if isinstance(active, SimulationWindow):
            return "Flow-Simulation"
        if isinstance(active, FunctionPlaybackWindow):
            return "Function-Mock-Simulation"
        if isinstance(active, FlowDesignWindow):
            return "Flow-Designer"
        if isinstance(active, FlowWindow):
            return "Flow-Structure"
        if isinstance(active, (ComposerWindow, ComposerLogWindow)):
            return "Composer"
        if isinstance(active, (_GitWindow, DiffWindow, GitLogWindow, BlameWindow)):
            return "Git"
        if isinstance(active, ProjectWindow):
            return "Project-Window"
        if isinstance(active, OutputWindow):
            return "Running-PHP" if active.template is not None and active.template.suffix == ".php" else "Rendering"
        if isinstance(active, (WatchesWindow, CallStackWindow)):
            return "Debugging-PHP"
        if isinstance(active, ServerLogWindow):
            return "Web-Server"
        if isinstance(active, TraceWindow):
            return "Render-Trace"
        if isinstance(active, OutlineWindow):
            return "Outline"
        if isinstance(active, FindResultsWindow):
            return "Finding-Files-and-Commands"
        if isinstance(active, MessagesWindow):
            return "Checking-Templates"
        if isinstance(active, EditorWindow):
            info = languages.language(active.editor.lang)
            return info.help_topic if info else "Editing-Templates"
        return manual.contents_of(manual.DEFAULT)

    async def help_fulltext(self, text: str = "") -> None:
        """Help > Search: the books by words, ranked; Enter opens the section."""
        dialog = HelpSearchDialog(text)
        if await self.run_dialog(dialog) == Command.OK and dialog.chosen:
            self.open_help(dialog.chosen)

    async def help_search(self) -> None:
        """Ctrl+F1: the topic of the word under the cursor, else Help > Search with it."""
        win = self.active_editor()
        word = ""
        if win is not None:
            ed = win.editor
            row, col = ed.cursor_location
            line = ed.document.get_line(row)
            start = col
            while start > 0 and (line[start - 1].isalnum() or line[start - 1] in "_-"):
                start -= 1
            end = col
            while end < len(line) and (line[end].isalnum() or line[end] in "_-"):
                end += 1
            word = line[start:end]
        book = self.help_book()
        found = manual.search(word, first=book) if len(word) > 2 else []
        if found:
            self.open_help(found[0][1])
        else:
            await self.help_fulltext(word)

    # ---------------------------------------------------------- dialector
    def dialector_windows(self) -> list[DialectorWindow]:
        return [w for w in self.windows() if isinstance(w, DialectorWindow)]

    async def open_dialector(self) -> None:
        """Tools > Dialector: on the active .dialect file, on the dialect of the active
        template, or on a new dialect file."""
        active = self.active_window()
        if isinstance(active, DialectorWindow):
            self.raise_window(active.source)
            return
        source: EditorWindow | None = None
        if isinstance(active, EditorWindow) and active.path is not None and active.path.suffix == ".dialect":
            source = active
        elif isinstance(active, EditorWindow) and active.editor.div_enabled and active.editor.dialect.source is not None:
            source = self.open_file(active.editor.dialect.source)
        else:
            dialog = InputDialog(
                _('New dialect'), _('Dialect ~f~ile'), "my.dialect",
                hint=_('Relative to the project; an existing file is opened'), select=(0, 2),
                browse=("*.dialect", self.root),
            )
            if await self.run_dialog(dialog) != Command.OK or not dialog.value:
                return
            path = Path(dialog.value).expanduser()
            path = (path if path.is_absolute() else self.root / path).resolve()
            if path.suffix != ".dialect":
                path = path.with_name(path.name + ".dialect")
            if not path.exists():
                try:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text("{}\n", encoding="utf-8")
                except OSError as exc:
                    await self.run_dialog(information(_('Dialector'), _('Cannot create {name}: {exc}').format(name=path.name, exc=exc.strerror or exc)))
                    return
                self.refresh_project()
            source = self.open_file(path)
        if source is None:
            return
        view = next((d for d in self.dialector_windows() if d.source is source), None)
        if view is None:
            view = DialectorWindow(source, number=self._free_number())
            for attr in ("offset", "width", "height"):
                setattr(view.styles, attr, getattr(source.styles, attr))
            self.insert_window(view)
        else:
            self.raise_window(view)

    async def decode_dialect_text(self, text: str) -> tuple[dict[str, str] | None, str | None]:
        """The tags of a dialect buffer, decoded by Div's ``jsonDecode()`` as when Div
        loads the file; ``(None, why)`` when it cannot. Without Div, divide's reader."""
        engine = self._include_engine(self.root / "x")
        if engine is None:
            try:
                value = divjson.loads(text)
            except divjson.DivJsonError as exc:
                return None, _('The dialect file is not valid JSON: {exc}').format(exc=exc)
            if not isinstance(value, dict):
                return None, 'A dialect is a JSON object: { "DIV_TAG_...": "..." }'
            return {k: str(v) for k, v in value.items() if isinstance(k, str)}, None
        try:
            loaded = await load_dialect(engine, cwd=self.root, code=text)
        except RenderError as exc:
            return None, _('Could not ask Div: {exc}').format(exc=exc)
        if loaded.tags is None:
            return None, loaded.problem or _('Div cannot decode it as a JSON object')
        return loaded.tags, None

    def dialect_base_tags(self) -> dict[str, str]:
        """What a dialect file's missing tags are: the project's dialect (its Div setup)
        unless the user chose Div's default one."""
        setup = self.div_setup()
        return dict(setup.dialect_tags) if self.dialects_on_project else {}

    async def dialector_verdict(self, tags: dict[str, str]) -> DialectVerdict | None:
        """Div's verdict on a dialect: valid? and does it read the dialector's example back?"""
        engine = self._include_engine(self.root / "x")
        if engine is None:
            return None
        # The tags the file leaves out are the project's dialect's when it has one (as Div
        # fills a dialect's missing tags with its current ones): Div gets them all.
        changed = {**self.dialect_base_tags(), **dx.overrides(tags)}
        try:
            return await check_dialect(
                engine, changed, cwd=self.root,
                sample=dx.example(changed).text, expected=dx.example({}).text, project_dialect=False,
            )
        except RenderError as exc:
            return DialectVerdict(_('could not ask Div: {exc}').format(exc=exc))

    def dialector_action(self, win: DialectorWindow, action: str) -> None:
        self._dialector_action(win, action)

    @work(group="dialector")
    async def _dialector_action(self, win: DialectorWindow, action: str) -> None:
        if action == "menu":
            from textual_vision.menus import Menu, MenuItem as Item, Separator as Sep
            from divide.ui.explorer import LocalMenu

            menu = Menu(items=[
                Item(_('~E~dit section...'), CM_DX_EDIT, _('Enter')),
                Item(_('~R~estore section defaults'), CM_DX_RESTORE, _('Del')),
                Sep(),
                Item(_('~T~ransform all tags...'), CM_DX_TRANSFORM),
                Item(_('Restore ~a~ll defaults'), CM_DX_ALL_DEFAULTS),
                Sep(),
                Item(_('~I~mport tags...'), CM_DX_IMPORT),
                Item(_('Export as ~P~HP code'), CM_DX_PHP),
                Sep(),
                Item(_('Save e~x~ample template...'), CM_DX_EXAMPLE),
                Item(_('Trans~l~ate a template...'), CM_DX_TRANSLATE),
                Item(_('~C~heck with Div'), CM_DX_CHECK),
                *([Sep(), Item(_("~B~ase: the project's dialect") if self.dialects_on_project
                               else _("~B~ase: Div's default dialect"), CM_DX_BASE)]
                  if self.div_setup().dialect is not None else []),
            ])
            region = win.sections.content_region
            at = (region.x + 2, region.y + max(0, win.section_index - win.sections.scroll_offset.y))
            command = await self.push_screen_wait(LocalMenu(menu, at))
            action = {
                CM_DX_EDIT: "edit", CM_DX_RESTORE: "restore_section", CM_DX_TRANSFORM: "transform",
                CM_DX_ALL_DEFAULTS: "all_defaults", CM_DX_PHP: "php", CM_DX_EXAMPLE: "example", CM_DX_CHECK: "check",
                CM_DX_IMPORT: "import", CM_DX_TRANSLATE: "translate", CM_DX_BASE: "base",
            }.get(command, "")
        section = win.section
        match action:
            case "edit":
                if not await win.can_rewrite():
                    return
                dialog = SectionDialog(section, win.tags, win)
                if await self.run_dialog(dialog) == Command.OK and dialog.values:
                    win.apply(dialog.values)
            case "restore_section":
                if await win.can_rewrite():
                    win.apply({k: DEFAULT_TAGS[k] for k in section.keys})
            case "transform":
                if not await win.can_rewrite():
                    return
                dialog = TransformDialog(win.tags)
                if await self.run_dialog(dialog) == Command.OK and dialog.changes:
                    win.apply(dialog.changes)
            case "all_defaults":
                if await win.can_rewrite() and await self.run_dialog(
                    confirm(_('Dialector'), _("Put every tag back to Div's default?"))
                ) == Command.YES:
                    win.apply(dict(DEFAULT_TAGS))
            case "php":
                self.new_file(dx.php_code(win.tags, win.source.display_name), plain=True)
            case "example":
                await self.save_dialect_example(win)
            case "import":
                await self.import_dialect(win)
            case "translate":
                if win.source.dirty and not await self.save(win.source):
                    return
                template = self._focused_template.path if self._focused_template and self._focused_template.path else None
                await self.translate_wizard(
                    template=self._project_relative(template) if template else "",
                    target=self._project_relative(win.source.path) if win.source.path else "",
                )
            case "check":
                win.check_now()
            case "base":
                self.dialects_on_project = not self.dialects_on_project
                self.notify(_("Dialects are now completed with the project's dialect") if self.dialects_on_project
                            else _("Dialects are now completed with Div's default dialect"), timeout=2)
                win.check_now()
        if win.is_attached:
            win.sections.focus()
        self.update_status()

    async def save_dialect_example(self, win: DialectorWindow) -> None:
        """A template written in the dialect (``@_DIALECT`` + the dialector's example), opened."""
        source = win.source
        assert source.path is not None
        if source.dirty and not await self.save(source):
            return
        default = source.path.stem + ".example.tpl"
        dialog = InputDialog(
            _('Example template'), _('~F~ile'), default, hint=_('Relative to {name}/').format(name=source.path.parent.name),
            select=(0, len(source.path.stem)), browse=("*.tpl", source.path.parent),
        )
        if await self.run_dialog(dialog) != Command.OK or not dialog.value:
            return
        target = (source.path.parent / dialog.value).resolve()
        if target.exists() and await self.run_dialog(confirm(_('Example template'), _('{name} exists. Replace it?').format(name=target.name))) != Command.YES:
            return
        try:
            ref = source.path.relative_to(target.parent)
        except ValueError:
            ref = source.path
        text = f"@_DIALECT = {ref.as_posix()}\n\n" + dx.example(dx.overrides(win.tags)).text
        try:
            target.write_text(text, encoding="utf-8")
        except OSError as exc:
            await self.run_dialog(information(_('Example template'), _('Cannot write {name}: {exc}').format(name=target.name, exc=exc.strerror or exc)))
            return
        self.refresh_project()
        existing = self.window_for(target)
        if existing is not None:
            existing.editor.load_text(text)
            existing.saved_text = text
        self.open_file(target)

    async def import_dialect(self, win: DialectorWindow) -> None:
        """Take the tags of another dialect file, or of PHP define() lines."""
        start = win.source.path.parent if win.source.path else self.root
        dialog = FileDialog(_('Import tags'), start, pattern="*.dialect")
        if await self.run_dialog(dialog) != Command.OK or dialog.chosen is None:
            return
        php_file = dialog.chosen.suffix.lower() == ".php"
        engine = None if php_file else self._include_engine(dialog.chosen)
        try:
            if engine is not None:
                # A dialect file is decoded by Div's own jsonDecode(), as when Div loads it.
                loaded = await load_dialect(engine, cwd=self.root, file=dialog.chosen)
                if loaded.tags is None:
                    raise ValueError(loaded.problem or _('Div cannot decode it'))
                tags = {k: v for k, v in loaded.tags.items() if k in DEFAULT_TAGS}
                unknown = [k for k in loaded.tags if k not in DEFAULT_TAGS]
            else:  # PHP define() lines (Div does not read those), or no Div at hand
                text = dialog.chosen.read_text(encoding="utf-8")
                tags, unknown = dx.parse_import(text, php=php_file)
        except (OSError, UnicodeDecodeError, ValueError, RenderError) as exc:
            await self.run_dialog(information(_('Import tags'), _('Cannot read {name}: {exc}').format(name=dialog.chosen.name, exc=exc)))
            return
        if not tags:
            await self.run_dialog(information(_('Import tags'), _('{name} has no Div tags.').format(name=dialog.chosen.name)))
            return
        note = _(' ({count} names that are not Div tags are left out)').format(count=len(unknown)) if unknown else ""
        text = _("Take {count} tags from {name}{note}? Tags it does not mention go back to Div's defaults.").format(count=len(tags), name=dialog.chosen.name, note=note)
        if await self.run_dialog(confirm(_('Import tags'), text)) != Command.YES or not await win.can_rewrite():
            return
        win.apply({**DEFAULT_TAGS, **tags})

    def _project_path(self, text: str) -> Path | None:
        if not text:
            return None
        path = Path(text).expanduser()
        return (path if path.is_absolute() else self.root / path).resolve()

    async def translate_for_dialog(self, template: str, source: str, target: str,
                                   project: bool = True) -> tuple[str, Dialect]:
        """Div's translation of a template between two dialect files (empty: Div's default).

        The ``@_DIALECT`` property of the result points at the target dialect."""
        tpl = self._project_path(template)
        if tpl is None:
            raise ValueError(_('Which template? Type its path.'))
        code = self._text_of(tpl)
        if code is None:
            raise ValueError(_('Cannot read the template {template}').format(template=template))
        texts: list[str] = []
        for label, raw in (("source", source), ("target", target)):
            path = self._project_path(raw)
            text = "" if path is None else self._text_of(path)
            if text is None:
                raise ValueError(_('Cannot read the {label} dialect {raw}').format(label=label, raw=raw))
            texts.append(text)
        engine = self._include_engine(tpl)
        if engine is None:
            raise ValueError(_('Div was not found: Div translates the template (Options > Div engine).'))
        try:
            translated = await translate_template(engine, code, texts[0], texts[1], cwd=self.root,
                                                  project_dialect=project)
        except RenderError as exc:
            raise ValueError(str(exc)) from None
        target_path = self._project_path(target)
        ref = None
        if target_path is not None:
            ref = Path(os.path.relpath(target_path, tpl.parent)).as_posix()
        tags: dict[str, str] = {}
        if target_path is not None:  # to show the result: the target as Div decodes it
            try:
                loaded = await load_dialect(engine, cwd=self.root, file=target_path)
            except RenderError:
                loaded = None
            if loaded is not None and loaded.tags is None:
                raise ValueError(_('Div cannot decode the target dialect {target}: {problem}').format(target=target, problem=loaded.problem))
            tags = loaded.tags if loaded is not None else {}
        base = self.div_setup().dialect if project else None
        dialect = Dialect.from_overrides(tags, name=target_path.stem if target_path else "default", source=target_path,
                                         base=base)
        return dx.set_dialect_property(translated, ref), dialect

    async def suggest_source_dialect(self, template: str) -> tuple[str, str]:
        """The source dialect a template declares: (path for the field, a note).

        A template in another dialect says so with ``@_DIALECT``; without it, it
        is in Div's default dialect. Div resolves the property's path the way it
        does when it renders (``getTplPath()``, as ``prepareDialect()`` does)."""
        tpl = self._project_path(template)
        text = self._text_of(tpl) if tpl is not None else None
        if tpl is None or text is None:
            return "", ""
        prop = template_properties(text).get("DIALECT")
        if prop is None or not prop[0].strip():
            if self.div_setup().dialect is not None:
                return "", _("Suggested: the base dialect (the template has no @_DIALECT)")
            return "", _("Suggested: Div's default dialect (the template has no @_DIALECT)")
        ref = prop[0].strip()
        engine = self._include_engine(tpl)
        if engine is None:
            return ref, _("Suggested: the template's @_DIALECT = {ref} (Div not found to resolve it)").format(ref=ref)
        try:
            found = (await resolve_includes(engine, tpl, [ref], cwd=self.root)).get(ref)
        except RenderError:
            found = None
        if found is None or found.file is None:
            return ref, f"[!] The template says @_DIALECT = {ref}, but Div cannot find that file"
        return self._project_relative(found.file), _("Suggested: the template's @_DIALECT = {ref}").format(ref=ref)

    async def translate_wizard(self, *, template: str = "", source: str = "", target: str = "") -> None:
        """Tools > Translate a template: choose, preview, save as or open."""
        active = self.active_editor()
        if not template and active is not None and active.editor.div_enabled and active.path is not None:
            template = self._project_relative(active.path)
        # The source dialect is suggested by the dialog from the template itself.
        project = self.div_setup().dialect
        dialog = TranslateDialog(template, source, target, root=self.root,
                                 project_dialect=project.name if project is not None else None,
                                 on_project=self.dialects_on_project)
        choice = await self.run_dialog(dialog)
        if dialog.text is None or choice not in (CM_SAVE_TRANSLATION, CM_OPEN_TRANSLATION):
            return
        if choice == CM_OPEN_TRANSLATION:
            self.new_file(dialog.text)
            return
        tpl = self._project_path(dialog.fields()[0])
        assert tpl is not None
        suffix = dialog.target_dialect.source.stem if dialog.target_dialect and dialog.target_dialect.source else "div"
        default = f"{tpl.stem}.{suffix}{tpl.suffix or self.div_setup().template_ext}"
        name = InputDialog(
            _('Save translation as'), _('~F~ile'), default, hint=_('Relative to {name}/').format(name=tpl.parent.name), select=(0, len(default) - 4),
            browse=("*.tpl", tpl.parent),
        )
        if await self.run_dialog(name) != Command.OK or not name.value:
            return
        out = (tpl.parent / name.value).resolve()
        if out.exists() and await self.run_dialog(confirm(_('Save translation'), _('{name} exists. Replace it?').format(name=out.name))) != Command.YES:
            return
        text = dialog.text
        if dialog.target_dialect and dialog.target_dialect.source is not None:
            text = dx.set_dialect_property(text, Path(os.path.relpath(dialog.target_dialect.source, out.parent)).as_posix())
        try:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text, encoding="utf-8")
        except OSError as exc:
            await self.run_dialog(information(_('Save translation'), _('Cannot write {name}: {exc}').format(name=out.name, exc=exc.strerror or exc)))
            return
        self.refresh_project()
        self.open_file(out)

    def toggle_data_tree(self) -> None:
        """Code <-> tree: from a tree go to its code; from JSON code (or a template's data) open its tree;
        a Runner Flow's code <-> its Flow window."""
        active = self.active_window()
        if isinstance(active, FlowView):
            self.flow_to_code(active)
            return
        if self.is_flow_editor(active):
            self.open_flow_window(active)
            return
        if isinstance(active, (JsonTreeWindow, DialectorWindow, DivSetupWindow)):
            self.raise_window(active.source)
            return
        source = active if isinstance(active, EditorWindow) and active.editor.lang == "json" else None
        if source is None:
            template_window = active if isinstance(active, EditorWindow) else None
            self.edit_data()
            source = self.active_editor()
            if source is None or source.editor.lang != "json":
                return
            if template_window is not None and source is not template_window:
                # The data takes the template's place (next to the Output after a render).
                for attr in ("offset", "width", "height"):
                    setattr(source.styles, attr, getattr(template_window.styles, attr))
        tree = next((t for t in self.tree_windows() if t.source is source), None)
        if tree is None:
            tree = JsonTreeWindow(source, number=self._free_number())
            # Same place as the code window: Ctrl+T flips between the two views.
            for attr in ("offset", "width", "height"):
                setattr(tree.styles, attr, getattr(source.styles, attr))
            self.insert_window(tree)
        else:
            self.raise_window(tree)

    async def choose_engine(self) -> None:
        current = self.find_div_engine([self.root])
        start = current.parent if current else self.root
        dialog = FileDialog(_('Div engine (autoload.php or div.php)'), start, name=current.name if current else "", pattern="*.php", ok_label=_('~O~K'))
        if await self.run_dialog(dialog) == Command.OK and dialog.chosen:
            config.set_value("div_engine", str(dialog.chosen))
            self.notify(_('Div engine: {chosen}').format(chosen=dialog.chosen), timeout=3)

    def _cycle(self, *, forward: bool) -> None:
        """F6 brings the bottom window up; Shift+F6 sends the top one down."""
        desktop = self.desktop
        if desktop is None or len(desktop._z_order) < 2:
            return
        if forward:
            desktop.raise_window(desktop._z_order[0])
        else:
            top = desktop._z_order.pop()
            desktop._z_order.insert(0, top)
            desktop._rebuild_layers()
            desktop.raise_window(desktop._z_order[-1])

    # ------------------------------------------------------------ events
    @on(ProjectTree.FileSelected)
    def _file_selected(self, event: ProjectTree.FileSelected) -> None:
        event.stop()
        self.open_file(event.path)

    @on(ProjectTree.MemberSelected)
    def _member_selected(self, event: ProjectTree.MemberSelected) -> None:
        """Enter on a class, a method, a heading... in the project window: its file, there."""
        event.stop()
        win = self.open_file(event.path)
        if win is not None:
            self._select_in(win, event.start, event.end)

    @on(DivEditor.Changed)
    @on(DivEditor.SelectionChanged)
    def _editor_changed(self, event: DivEditor.Changed | DivEditor.SelectionChanged) -> None:
        for win in self.editor_windows():
            if win.editor is event.text_area:
                win.refresh_indicator()
        if isinstance(event, DivEditor.Changed):
            for view in self.tree_windows() + self.dialector_windows() + self.setup_windows() + self.flow_windows():
                if view.source.editor is event.text_area:
                    view.reload()
            self.git_editor_changed(event.text_area)
        self.update_status()

    @on(DivEditor.DialectChanged)
    @on(DivEditor.JsonChecked)
    def _dialect_changed(self) -> None:
        self.update_status()

    def on_descendant_focus(self, event: events.DescendantFocus) -> None:
        win = self.active_editor()
        if win is not None and win.editor.checked:
            if self._focused_template is not win and win.editor.div_enabled:
                self.resolve_includes_of(win.editor)  # files may have changed meanwhile
            self._focused_template = win
        if not isinstance(self.active_window(), MessagesWindow):
            self.refresh_messages()  # the Messages window follows the active template
        self.update_status()

    @on(DivEditor.DiagnosticsChanged)
    def _diagnostics_changed(self, event: DivEditor.DiagnosticsChanged) -> None:
        target = self._check_target()
        if target is not None and target.editor is event.editor:
            self.refresh_messages()
        self.update_status()

    @property
    def icons(self) -> str:
        mode = config.load().get("icons", icons_mod.PLAIN)
        return mode if mode in icons_mod.MODES else icons_mod.PLAIN

    def set_icons(self, mode: str) -> None:
        """Options > Plain symbols / File type marks (remembered)."""
        config.set_value("icons", mode)
        project = self.project_window()
        if project is not None:
            project.project_tree.set_icons(mode)

    @contextmanager
    def busy(self, label: str):
        """A spinner and ``label`` in the status line while the block runs."""
        status = self.status_line
        token = status.start_busy(label) if isinstance(status, HintStatusLine) else None
        try:
            yield
        finally:
            if token is not None and isinstance(status, HintStatusLine):
                status.stop_busy(token)

    def update_status(self) -> None:
        status = self.status_line
        if not isinstance(status, HintStatusLine):
            return
        active = self.active_window()
        if isinstance(active, OutputWindow):
            status.set_hint(active.summary)
            return
        if isinstance(active, ComposerWindow):
            status.set_hint(ComposerWindow.HINT)
            return
        if isinstance(active, FunctionsWindow):
            status.set_hint(FunctionsWindow.HINT)
            return
        if isinstance(active, BlameWindow):
            status.set_hint(active.hint())
            return
        if isinstance(active, (_GitWindow, DiffWindow)):
            status.set_hint(type(active).HINT)
            return
        if isinstance(active, DivSetupWindow):
            dirty = " *" if active.source.dirty else ""
            status.set_hint(f"{active.source.display_name}{dirty} · {DivSetupWindow.HINT}")
            return
        if isinstance(active, DialectorWindow):
            dirty = " *" if active.source.dirty else ""
            verdict = getattr(active.verdict, "reason", None)
            status.set_hint(f"{active.source.display_name}{dirty} · " + (f"Div: {verdict}" if verdict else DialectorWindow.HINT))
            return
        if isinstance(active, FlowView):
            dirty = " *" if active.source.dirty else ""
            status.set_hint(f"{active.source.display_name}{dirty} · {active.HINT}")
            return
        if isinstance(active, JsonTreeWindow):
            dirty = " *" if active.source.dirty else ""
            error = f"JSON [!] {active.error} · Ctrl+T code" if active.error else JsonTreeWindow.HINT
            status.set_hint(f"{active.source.display_name}{dirty} · {error}")
            return
        if isinstance(active, ProjectWindow):
            status.set_hint(TREE_HINT)
            return
        if isinstance(active, TraceWindow):
            status.set_hint(active.hint())
            return
        if isinstance(active, FunctionPlaybackWindow):
            status.set_hint(active.hint())
            return
        if isinstance(active, OutlineWindow):
            status.set_hint(active.hint)
            return
        if isinstance(active, FindResultsWindow):
            status.set_hint(FindResultsWindow.HINT)
            return
        self.follow_outline()
        if isinstance(active, HelpWindow):
            status.set_hint(HelpWindow.HINT)
            return
        win = self.active_editor()
        if isinstance(active, WelcomeWindow):
            status.set_hint(WelcomeWindow.HINT)
            return
        if win is None:
            status.set_hint(shown_path(self.folder) if self.folder is not None else _('No folder open: File > Open folder...'))
            return
        ed = win.editor
        if ed.lang == "json":
            here = ed.document.get_index_from_location(min(ed.selection.start, ed.selection.end))
            if ed.json_error is None and (diag := ed.diagnostic_at(here)) is not None:  # a Div setup's entry left out
                status.set_hint(_("Warning: ") + diag.message)
                return
            if ed.json_error is not None:
                hint = f"JSON [!] {ed.json_error}"
            else:
                hint = _('JSON ok')
                if ed.diagnostics:
                    hint += " · " + ngettext("{n} warning", "{n} warnings", len(ed.diagnostics)).format(
                        n=len(ed.diagnostics))
            if ed.json_refs:
                hint += f" · {len(ed.json_refs)} $ref" + ("s" if len(ed.json_refs) > 1 else "")
            status.set_hint(hint)
            return
        if ed.lang == "php" and (debug_hint := self.debug_hint()) is not None:
            status.set_hint(debug_hint)
            return
        if ed.lang == "php":
            here = ed.document.get_index_from_location(min(ed.selection.start, ed.selection.end))
            if (diag := ed.diagnostic_at(here)) is not None:
                status.set_hint(diag.message)
                return
            if not shutil.which("php"):
                hint = _('PHP · php not found in PATH: not checked')
            elif ed.diagnostics:
                hint = f"PHP · {ed.diagnostics[0].message} (Alt+F8)"
            else:
                hint = _('PHP · no errors')
            status.set_hint(f"{hint} · {self.lsp_status('php')}")
            return
        if ed.div_enabled:
            here = ed.document.get_index_from_location(min(ed.selection.start, ed.selection.end))
            if (diag := ed.diagnostic_at(here)) is not None:
                status.set_hint((_("Error: ") if diag.severity == "error" else _("Warning: ")) + diag.message)
                return
            d = ed.dialect
            hint = _('Div') + ("" if d.name == "default" else f" · {d.name}")
            errors = sum(x.severity == "error" for x in ed.diagnostics)
            warnings = len(ed.diagnostics) - errors
            if errors or warnings:
                hint += " · " + ngettext("{n} error", "{n} errors", errors).format(n=errors) + ", " + ngettext(
                    "{n} warning", "{n} warnings", warnings).format(n=warnings) + " (Alt+F8)"
        else:
            info = languages.language(ed.lang)
            hint = info.title if info else _('plain text')  # YAML, CSV...: coloured, not checked
        status.set_hint(hint)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="divide", description=_('An IDE for developing generators with the Divengine ecosystem.'))
    parser.add_argument("paths", nargs="*",
                        help=_('a folder to open as the project (. for this one) and/or files to open; '
                               'with nothing, the Welcome window'))
    parser.add_argument("--palette", choices=sorted(PALETTES), help=_('colour theme (default: the one chosen in Options > Colors, else turbo-pascal)'))
    parser.add_argument("--colors", choices=list(themes.DEPTHS), help=_('colour depth (default: what the terminal says it supports)'))
    parser.add_argument("--language", choices=["auto", *i18n.available()],
                        help=_("language of the interface for this run (default: Options > Language, else the system's)"))
    parser.add_argument("--mcp", action="store_true",
                        help=_("serve divide's MCP server for the project folder over stdio, without the interface "
                               "(in divide, Options > MCP server serves it over HTTP)"))
    parser.add_argument("--version", action="version", version=f"divide {__version__}")
    args = parser.parse_args(argv)
    if args.mcp:
        if len(args.paths) != 1 or not Path(args.paths[0]).expanduser().is_dir():
            parser.error(_("--mcp takes one project folder: divide --mcp /path/to/project"))
        from divide.mcpserver import stdio

        raise SystemExit(stdio.main(args.paths[0]))
    root: Path | None = None  # no folder: files on their own, or the Welcome window
    files: list[Path] = []
    for raw in args.paths:
        p = Path(raw).expanduser()
        if p.is_dir():
            root = p.resolve()
        else:
            files.append(p)
    Divide(root, files, palette=args.palette, colors=args.colors).run()


__all__ = ["Divide", "main", "is_div_file"]

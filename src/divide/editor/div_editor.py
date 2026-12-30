"""The editor: Div templates, Div JSON and PHP.

Textual's TextArea highlights through tree-sitter queries. Div has no
tree-sitter grammar (and its dialects change the tags at runtime), so for
templates and JSON the highlight map builder is replaced by divide's lexers.
PHP keeps Textual's own builder, with tree-sitter's PHP grammar. The map
format is Textual's: ``{line: [(start_byte, end_byte | None, name)]}``.

The rest is TurboFrame's ``CodeEditor``: a selectable Turbo Vision view with
the completion, signature, documentation and hover popups, the diagnostics and
marks drawn over the colours, the debugger's and git's marks in the gutter.
"""

from __future__ import annotations

import bisect
from pathlib import Path

from textual import events
from textual.message import Message
from turboframe.ui.editor import EDITOR, CodeEditor

from divide.lang.div.dialect import DEFAULT_DIALECT, Dialect
from divide.lang import divjson
from divide.lang.divjson import DivJsonError
from divide.lang.div.complete import CompletionResult, complete
from divide.lang.div.diagnostics import Diagnostic, check, include_paths
from divide.lang.div.lexer import Lexer
from divide import lang as languages
from divide.lang import php, plain, treesitter

from divide.run import setup as div_setup
from divide.run import workbench

from . import theme as editor_themes  # noqa: F401  (divide's colours for the Output window's Div tags)

DIV_EXTENSIONS = set(languages.DIV.extensions)
JSON_EXTENSIONS = set(languages.JSON.extensions)
language_of = languages.language_of


def is_div_file(path: Path) -> bool:
    return path.suffix.lower() in DIV_EXTENSIONS


class _LexerCache:
    """One Lexer per dialect, keyed by its tags. Least recently used go first."""

    LIMIT = 32

    def __init__(self) -> None:
        self._lexers: dict[object, Lexer] = {}

    def get(self, dialect: Dialect) -> Lexer:
        # By the tags themselves: the same file may be read by Div or guessed by divide.
        key: object = "default" if dialect is DEFAULT_DIALECT else ("tags", frozenset(dialect.tags.items()))
        lexer = self._lexers.pop(key, None)
        if lexer is None:
            lexer = Lexer(dialect)
            while len(self._lexers) >= self.LIMIT:
                self._lexers.pop(next(iter(self._lexers)))
        self._lexers[key] = lexer
        return lexer


_LEXERS = _LexerCache()


class DivEditor(CodeEditor):
    """Editor for one file: Div templates and Div JSON are highlighted (and JSON validated)."""

    LANGUAGES: dict[str, str | None] = {}  # divide picks the grammar itself (_set_language)
    SMART_LANGUAGES = frozenset({"php"})  # the language server's: completion, signatures, hovers

    DEFAULT_CSS = """
    DivEditor, DivEditor:focus {
        scrollbar-size: 1 1;
        scrollbar-background: $secondary;
        scrollbar-background-hover: $secondary;
        scrollbar-background-active: $secondary;
        scrollbar-color: $background;
        scrollbar-color-hover: $primary;
        scrollbar-color-active: $primary;
        scrollbar-corner-color: $secondary;
    }
    """

    class DialectChanged(Message):
        def __init__(self, editor: "DivEditor", dialect: Dialect) -> None:
            super().__init__()
            self.editor = editor
            self.dialect = dialect

    def __init__(
        self,
        text: str = "",
        *,
        path: Path | None = None,
        roots: list[Path] | None = None,
        kind: str = EDITOR,  # or OUTPUT: the colours of the Output window
        read_only: bool = False,
    ) -> None:
        self._path = path  # the editor's path until it is in a window (CodeEditor.path)
        self.roots = roots or []
        self.lang = language_of(path)
        self.json_error: DivJsonError | None = None
        self.json_refs: list[str] = []
        self.diagnostics: list[Diagnostic] = []
        self.tokens: list = []  # lexer tokens of the template (Div only)
        self.blocks: list = []  # its constructs (Lexer.blocks), for the outline
        self._blocks_text: str | None = None
        self.include_targets: dict = {}  # include path -> IncludeTarget, as Div resolved it
        self.include_set: frozenset[str] = frozenset()  # literal include paths in the text
        self.forced_dialect: Dialect | None = None  # a dialect given from outside (the dialector's preview)
        self.marks: list[tuple[int, int, str]] = []  # extra highlights: (start, end, style name)
        self.dialect: Dialect = DEFAULT_DIALECT
        self.base_dialect: Dialect = DEFAULT_DIALECT  # the project's (its Div setup), else Div's
        self._dialect_ref: str | None = None
        self.engine_dialects: dict[str, Dialect] = {}  # @_DIALECT value -> the dialect as Div loads it
        self._guess: tuple[str, Dialect] | None = None
        self._text_cache: str | None = None  # PHP: the text last sent to be checked
        self.lint_diagnostics: list[Diagnostic] = []  # from php -l, or a JSON file's schema
        self.schema_checked = False  # a JSON file the app checks against its JSON Schema (divide.run.schemas)
        self.server_diagnostics: list = []  # from the language server
        self._diagnostic_spans: dict = {}
        self._mark_spans: dict = {}
        super().__init__(text, path=path, read_only=read_only, kind=kind)
        self._set_language()
        if self.language is None:
            self._build_highlight_map()  # again: CodeEditor starts without diagnostics and marks

    def _set_language(self) -> None:
        """PHP and the other files of a project (HTML, YAML...) are parsed by tree-sitter
        (Textual's own highlighting); Div, Div JSON, INI and CSV by divide's lexers."""
        found = php.grammar() if self.lang == "php" else treesitter.grammar(self.lang) if self.lang else None
        if found is not None:
            name = self.lang if self.lang == "php" else "divide-" + self.lang  # not Textual's builtin names
            if name not in self._languages:
                self.register_language(name, *found)
            if self.language != name:
                self.language = name
        elif self.language is not None:
            self.language = None

    @property
    def tree_sitter(self) -> bool:
        """Coloured by a tree-sitter grammar (PHP, HTML, YAML...)."""
        return self.language is not None

    def on_mount(self) -> None:
        if self.lang in ("php", "json") or self.is_flow:
            self.post_message(self.CheckRequested(self))

    @property
    def path(self) -> Path | None:
        return CodeEditor.path.fget(self)  # type: ignore[attr-defined]  # its window's, else its own

    @path.setter
    def path(self, path: Path | None) -> None:
        self._path = path

    def div_blocks(self) -> list:
        """The constructs of the template as it is now (lexed again if the colours lag behind)."""
        if self._blocks_text != self.text:
            self._update_dialect(self.text)
            lexer = _LEXERS.get(self.dialect)
            self.tokens = lexer.tokenize(self.text)
            self.blocks, self._blocks_text = lexer.blocks, self.text
        return self.blocks

    @property
    def checked(self) -> bool:
        """Its errors are listed in the Messages window (Div, PHP, a Runner Flow, JSON with a schema)."""
        info = languages.language(self.lang)
        return (bool(info and info.checked) or div_setup.is_setup_file(self.path) or self.is_flow
                or self.schema_checked)

    @property
    def is_flow(self) -> bool:
        """A Runner Flow: YAML whose root has ``blocks`` (checked by Runner, see divide.ui.flowmodel)."""
        if self.lang != "yaml":
            return False
        from divide.run.flow import is_flow
        return is_flow(self.path or Path("untitled.yml"), self.text)

    def set_lint(self, diagnostics: list[Diagnostic]) -> None:
        """The errors a checker outside the editor found (PHP's ``php -l``)."""
        self.lint_diagnostics = list(diagnostics)
        self._merge_outside_diagnostics()

    def set_diagnostics(self, diagnostics: list) -> None:
        """What the language server says about the text, with what ``php -l`` found (``set_lint``)."""
        self.server_diagnostics = list(diagnostics)
        self._merge_outside_diagnostics()

    def _merge_outside_diagnostics(self) -> None:
        # The language's own checker first; the server adds what is not on the same line.
        merged = list(self.lint_diagnostics)
        lines = {self.text.count("\n", 0, d.start) for d in merged}
        for d in self.server_diagnostics:
            if d.end > len(self.text):
                continue
            if d.severity == "error" and self.text.count("\n", 0, d.start) in lines:
                continue
            merged.append(Diagnostic(d.start, d.end, d.severity, " ".join(d.message.split())))
        merged.sort(key=lambda d: (d.start, d.end))
        if merged != self.diagnostics:
            self._set_diagnostics(merged)

    class CheckRequested(Message):
        """The text changed: a checker outside the editor (php -l) should look again."""

        def __init__(self, editor: "DivEditor") -> None:
            super().__init__()
            self.editor = editor

    @property
    def div_enabled(self) -> bool:
        return self.lang == "div"

    def set_path(self, path: Path | None) -> None:
        """The file changed name (Save as): pick the language again and re-highlight."""
        self.path = path
        lang = language_of(path)
        if lang != self.lang:
            self.lang = lang
            self.diagnostics = []
            self.lint_diagnostics, self.server_diagnostics = [], []
            self._set_language()
            self.schema_checked = False
            if lang in ("php", "json") and self.is_mounted:
                self.post_message(self.CheckRequested(self))
        self._build_highlight_map()
        self.refresh()

    # Textual calls this after every edit and when the document is replaced.
    def _build_highlight_map(self) -> None:
        if self.lang == "php":
            super()._build_highlight_map()  # tree-sitter's colours
            if self._text_cache != self.text:
                self._text_cache = self.text
                if self.is_mounted:
                    self.post_message(self.CheckRequested(self))
            self._draw_overlays()
            return
        self._line_cache.clear()
        highlights = self._highlights
        highlights.clear()
        text = self.text
        if self.lang == "div":
            self._update_dialect(text)
            lexer = _LEXERS.get(self.dialect)
            tokens = self.tokens = lexer.tokenize(text)
            self.blocks, self._blocks_text = lexer.blocks, text
            includes = frozenset(raw for _, _, raw in include_paths(text, tokens, self.dialect))
            if includes != self.include_set:
                self.include_set = includes
                if self.is_mounted:
                    self.post_message(self.IncludesChanged(self))
            self._set_diagnostics(check(text, tokens, self.dialect, self.include_targets))
        elif self.lang == "json":
            tokens = divjson.tokenize(text)
            self._check_json(text, tokens)
            if self._text_cache != text:
                self._text_cache = text
                if self.is_mounted:
                    self.post_message(self.CheckRequested(self))  # its schema, if it has one (the app looks)
            if div_setup.is_setup_file(self.path):  # a Div setup: what divide would leave out
                found = []
                for problem in div_setup.check_text(self.path, text):
                    end = text.find("\n", problem.offset)
                    end = len(text) if end < 0 else end
                    severity = "error" if self.json_error is not None else "warning"
                    found.append(Diagnostic(problem.offset, max(end, problem.offset + 1), severity, problem.text))
                self._set_diagnostics(found)
        elif self.lang == "ini":
            tokens = plain.ini_tokens(text)
        elif self.lang == "csv":
            tsv = self.path is not None and self.path.suffix.lower() == ".tsv"
            tokens = plain.csv_tokens(text, plain.csv_separator(text, tsv))
        elif self.tree_sitter:
            super()._build_highlight_map()  # tree-sitter's colours (HTML, YAML...)
            if self.lang == "yaml" and (self.diagnostics or self.is_flow):
                if self._text_cache != self.text:
                    self._text_cache = self.text
                    if self.is_mounted:
                        self.post_message(self.CheckRequested(self))  # Runner checks a Flow (or its marks go)
            self._draw_overlays()
            return
        else:
            tokens = []  # plain text: only the marks (a diff's lines)
        self._overlay(tokens)
        self._draw_overlays()

    def _draw_overlays(self) -> None:
        """The diagnostics (errors on red, warnings underlined) and the marks, drawn over the syntax colours
        by CodeEditor: their rows again, the text changed."""
        self._diagnostic_spans = self._spans([(d.start, d.end, f"diag.{d.severity}") for d in self.diagnostics])
        self._mark_spans = self._spans([m for m in self.marks if m[1] > m[0]])

    def _overlay(self, tokens: list) -> None:
        """Add spans (by text offset) to the highlight map."""
        if not tokens:
            return
        highlights = self._highlights
        lines = self.document.lines
        starts = [0]
        for line in lines[:-1]:
            starts.append(starts[-1] + len(line) + 1)

        def to_byte(row: int, col: int) -> int:
            line = lines[row]
            return col if line.isascii() else len(line[:col].encode("utf-8"))

        for tok in tokens:
            row = bisect.bisect_right(starts, tok.start) - 1
            start, end = tok.start, tok.end
            while start < end and row < len(lines):
                line_start = starts[row]
                line_end = line_start + len(lines[row])
                col = start - line_start
                if end <= line_end:
                    highlights[row].append((to_byte(row, col), to_byte(row, end - line_start), tok.kind))
                    break
                highlights[row].append((to_byte(row, col), None, tok.kind))
                row += 1
                start = line_end + 1

    # ------------------------------------------------------------ Div's completion
    # A template completes from its own provider (divide.lang.div.complete), a JSON file from its JSON
    # Schema (the app's schema_completion: divide.run.schemas); PHP asks the language server (CodeEditor's).

    @property
    def own_completion(self) -> bool:
        """Completed by divide itself: a template, or a JSON file (when it has a schema)."""
        return self.div_enabled or (self.lang == "json" and not div_setup.is_setup_file(self.path))

    def _nodes_at_cursor(self) -> CompletionResult | None:
        """PHP: Divengine Nodes' completion at the cursor (a schema, a query key, a field), else None."""
        if self.lang != "php" or self.read_only:
            return None
        offset = self._caret_index()
        provider = getattr(self.app, "nodes_completion", None)
        return provider(self, offset) if provider is not None and offset is not None else None

    def action_complete(self) -> None:
        if (result := self._nodes_at_cursor()) is not None:
            self.show_completion(result, True)
            return
        if self.div_enabled:
            self.update_completion(explicit=True)
        elif self.own_completion and (result := self._complete_at_cursor(True)) is not None:
            self.show_completion(result, True)  # a JSON file with a schema
        else:
            super().action_complete()

    def _complete_at_cursor(self, explicit: bool) -> CompletionResult | None:
        if not self.own_completion or self.read_only:
            return None
        offset = self._caret_index()
        if offset is None:
            return None
        if not self.div_enabled:
            schema = getattr(self.app, "schema_completion", None)
            return schema(self, offset, explicit) if schema is not None else None
        provider = getattr(self.app, "completion_data_for", None)
        data = provider(self) if provider is not None else None
        setup = getattr(self.app, "div_setup", None)
        return complete(
            self.text, offset, self.tokens, self.dialect,
            data=data, template=self.path, roots=self.roots, explicit=explicit,
            template_ext=setup().template_ext if setup is not None else ".tpl",
        )

    def update_completion(self, explicit: bool = False) -> None:
        if (result := self._nodes_at_cursor()) is not None:
            self.show_completion(result, explicit)  # Nodes first; elsewhere the language server
            return
        if self.own_completion:
            self.show_completion(self._complete_at_cursor(explicit), explicit)
        else:
            super().update_completion(explicit)

    def _refresh_completion(self) -> None:
        if not self.own_completion:
            super()._refresh_completion()
            return
        self._completion_pending = False
        typed, self._typed = self._typed, False
        if self.completing:
            assert self._popup is not None and self._popup.result is not None
            start = self._popup.result.start
            result = self._complete_at_cursor(self._popup.explicit)
            if result is None or not result.items or (result.start != start and not typed):
                self.hide_completion()
            else:
                self.update_completion(self._popup.explicit)
        elif typed:
            self.update_completion(explicit=False)

    def on_text_area_changed(self) -> None:
        if self.own_completion:
            self._schedule_completion()

    def on_text_area_selection_changed(self) -> None:
        if self.own_completion:
            self._schedule_completion()

    def on_click(self, event: events.Click) -> None:
        # Ctrl+click on an include (or a PHP name) goes there, after the click has placed the cursor.
        if event.ctrl and (self.div_enabled or self.lang == "php") and hasattr(self.app, "action_command"):
            event.prevent_default()  # not CodeEditor's as well
            self.call_after_refresh(self.app.action_command, "GOTO_INCLUDE")

    def set_include_targets(self, targets: dict) -> None:
        """Div's answers for the includes (from the app); re-checks when they change."""
        if targets != self.include_targets:
            self.include_targets = targets
            if self.lang == "div":
                self._build_highlight_map()
                self.refresh()

    class IncludesChanged(Message):
        """The literal include paths of the template changed: ask Div about them."""

        def __init__(self, editor: "DivEditor") -> None:
            super().__init__()
            self.editor = editor

    def _set_diagnostics(self, diagnostics: list[Diagnostic]) -> None:
        changed = diagnostics != self.diagnostics
        CodeEditor.set_diagnostics(self, diagnostics)  # drawn at once, without waiting for a key
        if changed and self.is_mounted:
            self.post_message(self.DiagnosticsChanged(self))

    def diagnostic_at(self, row: int, column: int) -> Diagnostic | None:
        """The diagnostic at (row, column): one that covers it, or starts there."""
        offset = self.document.get_index_from_location((row, column))
        for d in self.diagnostics:
            if d.start <= offset < d.end or (d.start == offset):
                return d
        return None

    class DiagnosticsChanged(Message):
        def __init__(self, editor: "DivEditor") -> None:
            super().__init__()
            self.editor = editor

    def _check_json(self, text: str, tokens: list) -> None:
        error = None
        if text.strip():
            try:
                divjson.loads(text)
            except divjson.DivJsonError as exc:
                error = exc
        changed = (error and str(error)) != (self.json_error and str(self.json_error))
        self.json_error = error
        self.json_refs = [text[t.start + 1 : t.end] for t in tokens if t.kind == "json.ref"]
        if changed and self.is_mounted:
            self.post_message(self.JsonChecked(self))

    class JsonChecked(Message):
        """The JSON validity of the buffer changed."""

        def __init__(self, editor: "DivEditor") -> None:
            super().__init__()
            self.editor = editor


    def _update_dialect(self, text: str) -> None:
        """The template's dialect: Div's answer for its ``@_DIALECT`` when the app has
        one (``set_engine_dialect``), else a quick guess that only colours (no errors)."""
        if self.forced_dialect is not None:
            self.dialect = self.forced_dialect
            return
        ref = workbench.dialect_ref(text)
        if ref != self._dialect_ref:
            self._dialect_ref = ref
            if ref is not None and self.is_mounted:
                self.post_message(self.DialectRefChanged(self))
        if ref is None:
            new = self.base_dialect
        elif ref in self.engine_dialects:
            new = self.engine_dialects[ref]
        else:
            new = self._guess_dialect(ref, text)
        changed = new is not self.dialect and (new.name, new.error, new.tags) != (self.dialect.name, self.dialect.error, self.dialect.tags)
        self.dialect = new
        if changed and self.is_mounted:
            self.post_message(self.DialectChanged(self, new))

    def _guess_dialect(self, ref: str, text: str) -> Dialect:
        """Until Div answers (or without Div): look for the file in Python, to colour."""
        if self._guess is not None and self._guess[0] == ref:
            return self._guess[1]
        guess = workbench.guess_dialect(ref, text, self.path, self.roots, self.base_dialect)
        self._guess = (ref, guess)
        return guess

    def set_base_dialect(self, dialect: Dialect | None) -> None:
        """The project's dialect (None: Div's): a template without @_DIALECT is in it,
        and a dialect file's missing tags are its tags. Re-highlights."""
        dialect = dialect or DEFAULT_DIALECT
        if dialect.tags == self.base_dialect.tags:
            return
        self.base_dialect = dialect
        self._guess = None
        self.engine_dialects.clear()  # completed with the old base: Div is asked again
        if self.lang == "div":
            self._update_dialect(self.text)
            self._build_highlight_map()
            self.refresh()

    def set_engine_dialect(self, ref: str, dialect: Dialect) -> None:
        """Div's answer for ``@_DIALECT = ref`` (from the app); re-highlights."""
        if self.engine_dialects.get(ref) == dialect:
            return
        self.engine_dialects[ref] = dialect
        if ref == self._dialect_ref:
            self._build_highlight_map()
            self.refresh()

    class DialectRefChanged(Message):
        """The template's ``@_DIALECT`` value changed: ask Div which dialect it is."""

        def __init__(self, editor: "DivEditor") -> None:
            super().__init__()
            self.editor = editor

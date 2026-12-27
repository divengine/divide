# Design Model

The design of each subsystem: its main classes, what they are responsible
for, and how they collaborate in the key scenarios. Module docstrings hold
the finer detail, and this document points to them.

## 1. Application shell (`divide.app`)

```mermaid
classDiagram
    class DesktopApp { TurboFrame, on textual-vision }
    class Divide {
        folder: Path | None
        root: Path
        run_command(command, info)
        open_folder(path) bool
        close_folder()
        show_welcome()
        open_file(path) EditorWindow
        run_dialog(dialog) Command
        goto_location(path, start, end)
        update_status()
    }
    DesktopApp <|-- Divide
    Divide --|> ColorsMixin
    Divide --|> ExplorerMixin
    Divide --|> LspMixin
    Divide --|> RunMixin
    Divide --|> FlowMixin
    Divide --|> FlowModelMixin
    Divide --|> FlowFunctionsMixin
    Divide --|> FunctionTestMixin
    Divide --|> SimulationMixin
    Divide --|> FunctionSimulationMixin
    Divide --|> WebMixin
    Divide --|> McpMixin
    Divide --|> TraceMixin
    Divide --|> OutlineMixin
    Divide --|> PaletteMixin
    Divide --|> FindInFilesMixin
    Divide --|> LanguageMixin
    Divide --|> GitMixin
    Divide --|> ForgeMixin
    Divide --|> ComposerMixin
    Divide --|> DataProviderMixin
    Divide --|> SearchMixin
    Divide --|> EditorMixin
    Divide o-- DropMenuBar
    Divide o-- HintStatusLine
```

- **`Divide`** builds the menu bar (`init_menu_bar`) and the status line,
  binds the keys (`BINDINGS` → `action_command(name)` → `CommandMessage`) and
  dispatches every command in `run_command`, a worker. It owns the window
  layout (editors, the project window on the left, list windows at the
  bottom or on the right) and the links between editors and services:
  include resolution, checks, the Messages window and the status hint.
- **The folder.** `folder` is the project, or `None` (files alone, or
  nothing); `root` is the folder, else the active editor's folder, else the
  folder of the last file opened, else the home folder. `open_folder()` asks
  about unsaved changes, stops the last folder's language servers, debug
  session and web server, closes its windows and opens the project window;
  `close_folder()` does the same and shows the Welcome window. Every folder
  and file opened goes to `divide.recent`. `main()` passes a folder only when
  the command line names one. With `--web`, `main()` first hands the command
  line to TurboFrame's `web.launch`, which serves divide to a browser: each tab
  is divide started again (the same command, without `--web` and `--res`), so
  the interface is the same in a terminal and in a browser.
- **`DropMenuBar`** makes F10 open the first menu with the focus in it.
- **`HintStatusLine`** adds a context hint and a spinner for background work
  (`busy(label)` context manager).
- Both come from TurboFrame (`turboframe.ui.desktop`), as does the Alt+key fix
  (`turboframe.ui.compat.fix_alt_keys`), applied when `divide.app` is imported.
- **Mixins** (one per feature module in `divide.ui`) add the feature's
  commands and state to the app.

## 2. Windows and dialogs (`divide.ui`)

| Class | Module | Responsibility |
|---|---|---|
| `TVWindow` | windows (from `turboframe.ui.windows`) | Base window: frame, layers, frame scroll bars synced with the largest scrolling child. |
| `EditorWindow` / `EditorView` | windows | A file in a `DivEditor` (TurboFrame's `EditorWindow`): its path, file stamp, dirty flag and indicator (`line:col`). |
| `ProjectWindow` / `ProjectTree` | windows | The project folder as a tree (TurboFrame's explorer): hidden folders, file marks, a click to select, a double click to open, files that unfold into their outline (divide's). Its file operations are TurboFrame's `ExplorerMixin`; divide's `ui.explorer` adds what follows a moved file (data files, breakpoints) and the include check. |
| `LocationsWindow` | windows | A list of lines, each possibly a place in a file. Enter jumps there. Base of `MessagesWindow` and `FindResultsWindow`. |
| `OutputWindow` | windows | The output of a render or a script. |
| `DialogScreen`, `TVDialog` | dialogs (`TVDialog` from `turboframe.ui.dialogs`) | Modal dialogs over the desktop, Turbo Vision default-button behaviour, input histories remembered on OK. |
| `FileDialog`, `SearchDialog`, `GotoLineDialog`, `InputDialog`, `MessageBox` | dialogs | The standard dialogs. |
| `HistoryInput`, `HistoryList` | history | THistory: input lines with their earlier entries. |
| `PaletteDialog`, `PaletteList` | palette | Go to file and the command palette (one dialog, `>` switches modes). |
| `FindInFilesDialog`, `FindResultsWindow` | findfiles | Find in files and its results. |
| `OutlineWindow` | outline | The outline of the active PHP file or template. |
| `HelpWindow`, `HelpView` | help | Help topics in Borland's help colours. |
| `JsonTreeWindow` | jsontree | Tree editor over a Div JSON buffer. |
| `DialectorWindow` and its dialogs | dialector | The dialect assistant over a `.dialect` buffer. |
| `TraceWindow` | tracer | The render trace. |
| `WatchesWindow`, `CallStackWindow` | runner | Debugger windows. |
| `ServerLogWindow`, `WebServerDialog` | webserver | The built-in web server. |
| `ProgressDialog` | progress | The box shown while a job runs, with its verdict. |
| `ColorsDialog` | colors | Theme and colour depth, with a live preview. |
| `CompletionPopup`, `InfoPopup` | completion | The completion list and signature/hover popups. They never take the focus. |
| `ShadowScreen` | shadow | Turbo Vision drop shadows, applied by a compositor. |
| `WelcomeWindow` | welcome | What divide shows with nothing to open: Start, the recent folders, the recent files, in a filtered tree; centred and as tall as its rows. Del forgets a recent entry. |
| `GitChangesWindow`, `GitHistoryWindow`, `GitBranchesWindow` | git | Git > Changes, History and Branches: a `GitTree` of `Row`s beside the focused item (its diff, its details). |
| `GitLogWindow`, `BlameWindow`, `CommitDialog` | git | git's output, Blame, the commit message. |
| `DiffView`, `DiffWindow` | `turboframe.ui.diffview`, git | A diff as a code review shows it, unified or side by side, each side coloured by the editor's lexers. |
| `ForgeWindow`, `NewItemDialog` | forge | Pull requests and issues; a new one. |
| `ComposerWindow`, `ComposerLogWindow`, `AddPackageDialog`, `NewComposerDialog` | composer | Tools > Composer packages, Composer's output, the assistants. |
| `DivSetupWindow`, `SetupSectionDialog` | divsetup | Options > Div setup over a setup file's buffer, as the dialector over a dialect. |
| `FlowDialog` | flow | Run > Run (Ctrl+F9) on a Runner Flow: the initial context, the function root and the file the context is saved to, remembered per Flow; Run or Resume. |
| `FlowWindow`, `FlowTree`, `FlowView`, `StepDialog` | flowmodel | The Flow window (Ctrl+T on a Flow): a tree of its Blocks and Steps, the inspector of the selected one and Runner's verdict. `FlowView` is what the tree and the Designer's board share (the source buffer, the inspector, the verdict, the Step edits). |
| `FlowDesignWindow`, `FlowBoard`, `BlockDialog` | flowboard | The Flow Designer: the same buffer drawn as a board, the selected item and Runner's verdict. |
| `Board`, `Overlay` | flowlayout | The board laid out as character cells, with no Textual: lanes of cards and their connections; `Overlay` is what a simulation's playback paints over it. |
| `ContextDialog`, `ContextTree` | flowcontext | A Step's context as a tree or as JSON text, edited on a copy. |
| `FunctionsWindow`, `FunctionTree`, `FunctionDialog`, `ModuleDialog` | flowfunctions | Run > Flow functions: the Flow's Modules and Functions, the Steps that use each one, and new Modules and Functions. |
| `FunctionTestDialog` | functest | Test Function: one Function called with a JSON context, for real and with its real dependencies; Run, Debug or Renders. |
| `RendersDialog` | functest | The Div renders a Function test made, in order: Trace one with the data its call gave it (`TraceMixin.trace_with`), or Open its template. |
| `SimulationDialog`, `SimulationWindow`, `PlaybackBoard` | simulate | Flow Simulation (Shift+F9): the initial context and the doubles, then Runner's trace replayed on a read-only board. No Function code runs. |
| `FunctionSimulationDialog`, `FunctionPlaybackWindow`, `SaveScenarioDialog` | funcsim | Function Mock Simulation (Shift+T): its scenario; then the Function's file, read-only, with the line about to run marked. Its real PHP runs with only the declared dependencies doubled: not a sandbox, and not a Flow Simulation. |
| `McpServerDialog` | mcp | Options > MCP server: state, address and settings of divide's MCP server; Start, Stop and Copy. |
| `Filtered`, `FilterLine`, `FilteredList`, `FilteredTree` | `turboframe.ui.filter` | The filter line over every list and tree, typed into from the list itself. |
| `WheelList` | windows (from `turboframe.ui.windows`) | The mouse wheel for the Turbo Vision lists, which draw their own rows: a notch moves the bar three rows. |
| `HRule` | windows (from `turboframe.ui.windows`) | A rule across a window, joined to its frame. |

## 3. Editor (`divide.editor`)

- **`DivEditor`** (TurboFrame's `CodeEditor`, a Textual `TextArea`) knows its
  language (`lang`) and, for templates, its dialect. It builds the highlight map
  with divide's lexers (`_LexerCache` keyed by text and dialect) or with
  tree-sitter for PHP, holds the diagnostics (Div's, `php -l`'s and the
  language server's), completes templates with Div's provider, exposes
  `div_blocks()` for the outline and posts `DiagnosticsChanged`. `CodeEditor`
  draws the diagnostics and marks over the colours, the gutter's marks, the
  completion, signature, documentation and hover popups, and repaints on a
  theme change; the editor themes are TurboFrame's (`turboframe.ui.editor`).
- **Files** are read and saved by TurboFrame's `EditorMixin` (`turboframe.files`):
  a save is atomic, and asks before overwriting a file another program
  changed since it was read. divide's `EditorWindow` sets `LF`: the editor
  holds `\n` text, as divide's lexers, outlines and offsets count it, and a
  save writes each file's own newlines back (`\r\n` stays `\r\n`). divide's
  steps go in its hooks (`after_open`, `after_save`, `after_close`).
- **Find, Replace, Search again, Go to line and Find in files** are TurboFrame's
  (`turboframe.ui.searching.SearchMixin`, `EditorMixin.goto_line`,
  `turboframe.ui.findfiles.FindInFilesMixin`, over `turboframe.search`): Find
  wraps around, and Find in files stops at its bounds (files, matches, time)
  and says so. divide gives the masks' example (`*.tpl;*.php`), the results'
  place along the bottom, and the offer to open a folder when there is none.

## 4. Languages (`divide.lang`)

- **`lang.Language`**: name, extensions, help topic, and whether divide
  checks it. `LANGUAGES = (DIV, JSON, PHP)`.
- **`lang.div.dialect.Dialect`**: the `DIV_TAG_*` values, with defaults from
  `div.php`. `template_properties` reads `@_DIALECT` and others.
- **`lang.div.lexer.Lexer`**: produces `Token(kind, start, end)` and
  `Block(kind, start, head, end)` from a template and a dialect, mirroring
  Div's matching rules (see [div-language.md](div-language.md)).
- **`lang.div.diagnostics`**: `Diagnostic` items from the tokens and the
  text.
- **`lang.div.complete`**: `complete()` looks at the text before the cursor
  and returns a `CompletionResult` (variables from the data file in scope,
  loop item fields, include paths, snippets).
- **`lang.div.outline`**: `outline(text, blocks)` returns nested `Entry`
  items.
- **`lang.div.dialector`**: dialect sections, examples and differences.
- **`lang.divjson`**: tokens, parser (with references and comments) and
  writer for Div JSON.
- **`lang.treesitter`**: `GRAMMARS` (language → tree-sitter package), `grammar(lang)` returns the
  Language and Textual's highlight query (the package's own as fallback) with its captures
  renamed `@ts.*` by `prefixed()`; `DivEditor` registers it as `divide-<lang>`.
- **`lang.plain`**: `ini_tokens()` and `csv_tokens()` (each column in one of six colours in turn,
  quoted fields, the separator guessed from the first line).
- **`lang.php`**: the tree-sitter grammar (`grammar()`), `lint()` with
  `php -l`, and `outline()` returning `Symbol` items.

## 5. Running PHP (`divide.run`)

| Class / function | Responsibility |
|---|---|
| `render.render()` → `RenderResult` | Render through `bridge.php` with the editor's text, the template's real path and the data. `RenderMessage` holds the warnings and fatal errors. |
| `render.resolve_includes()` → `IncludeTarget` | Where Div would take each include. |
| `render.check_dialect()` / `load_dialect()` / `translate_template()` | Dialect validation, loading and translation by Div. |
| `script.run_script()` → `ScriptResult` | `php script.php args`, with stdout and stderr captured separately. PHP's errors are parsed into `ScriptMessage` items. |
| `server.WebServer` | `php -S`, its log, and Xdebug connections per request. |
| `dbgp.DebugSession` | Xdebug over DBGp: breakpoints, run and step, `Frame`, `Variable`, eval. |
| `trace.RenderTrace` | A traced render: `Mutation` and `Event` items in order. |
| `workbench.check_template()` → `TemplateCheck` | A template's engine, data file, dialect and checks as the IDE sees them, shared by the editor and the MCP server. |
| `datafiles.load()` → `Choices`, `datafiles.choose()` | The data file chosen for each template, or its `Provider`, kept in `.div/data-files.json` as project paths; a file divide cannot read is never overwritten, and nothing goes through a symbolic link that leads outside the project. |
| `dataprovider.Refresh`, `review()`, `read()` → `Snapshot` | A template's data provider (0.11.0): its PHP script run only when the user asks and has trusted it (`trusted`, `trust`, `revoke`, kept in the user's settings), the script read again before and after PHP runs, what it printed kept as the template's snapshot in `.div/data-snapshots/`. `divide.ui.dataprovider.DataProviderMixin` gives Run > Refresh template data and Run > Template data provider. |
| `bridge.php` | The PHP side of everything above: one JSON request, one JSON reply. |

### 5.1 Runner Flows and Functions

divide does not interpret a Flow or call a Function itself: Runner, or a PHP
harness of divide's beside the module, does, each in a PHP process of its
own that is killed when the run is cancelled.

| Class / function | Responsibility |
|---|---|
| `flow.find_runner()` → `Runner` | Runner as the project installed it: its bootstrap and version, or why it cannot be used. |
| `flow.run_flow()` → `FlowRun` | Runner's bootstrap on a Flow (`--json`, `--context`, `--root`, `--save-context`, `--trace`); how the run ended. `trace_file()`, `trace_files()`: the run's trace and each resume's beside a checkpoint in `.div/runner/` (Runner 0.3.0 or newer, `can_trace()`). |
| `flow.read_saved()` → `Saved` | What a saved context holds, to say it and to decide whether a resume is possible. |
| `schemas.check()` → `Checked`, `schema_for()`, `spans()` | A JSON file against its JSON Schema (H6a): its own `"$schema"` (a path) or the first pattern of `.div/schemas.json` that matches it; the schema checked (`jsonschema`, its draft, 2020-12 by default), then the file; each problem placed on its value (`spans()`: a JSON path -> its place in the text). Only the project's files are read, each up to 1 MiB, a `$ref` to a URL is never fetched; `.div/schemas.json` gets its own check. The app runs it in a thread when the typing pauses (`check_schema`), on Alt+F9 and after a JSON file is saved; the problems are the editor's outside diagnostics, as `php -l`'s. |
| `schemas.complete()` → `CompletionResult`, `_place()` | A JSON file completed from its JSON Schema (H6b). `_place()` scans the text up to the cursor, forgiving it while it is typed, and says whether a key or a value goes there, at which JSON path, with what is typed and the object's keys before and after; the schema is walked along that path by hand (`_expand()` follows `$ref` with the `referencing` resolver, `allOf`, `anyOf`, `oneOf`, `then`, `else`; `_child()` takes `properties`, `patternProperties`, `additionalProperties`, `prefixItems`, `items`). Keys: the properties not written yet, with their type and *required*; values: `enum`, `const`, booleans, `null`. As typed only inside a string (or a word where a value goes), on Ctrl+Space anywhere. The same limits as the check (the project's files, never a URL); the schema is read again only when it changes on disk. The scan runs at each key in the UI thread, so a file over 64 KiB is completed only on Ctrl+Space, and none over 1 MiB. `DivEditor` completes a JSON file itself (`own_completion`) through the app's `schema_completion()`, in the UI thread; a file with no schema keeps CodeEditor's answer. |
| `outputs.snapshot()` → `Snapshot`, `compare()` → `Changes`, `diff_text()` | An output folder looked at before and after a run, in memory and within limits (files, bytes kept), never through a link; what differs, as Git's diff for the Git viewer's diff window. The folder is the Run Flow dialog's or `.div/outputs.json`'s, inside the project. |
| `sandbox.problem()`, `sandbox.arguments()` | bubblewrap for runs divide makes twice (F3b, #24): whether it can run here (Linux, `bwrap`, a probe; never assumed), and its options before `php`: the system and the project read-only, the output folder bound to a temporary folder, a private `/tmp`, no network, dying with divide. `run_script()` and `run_flow()` take them as `wrapper`. |
| `outputs.check_approved()`, `Approval`, `accept()` | The output folder compared with an approved folder (H3): the same look and comparison, from the approved folder to the output. `accept()` makes the approved folder what was compared, only when asked; it checks both folders again first and writes nothing when they changed, for a link, past the file limit or through a link in the approved folder. |
| `flowmodel.parse()` → `FlowDoc` | A Flow's Blocks and Steps from its YAML, with where each key and value is written. `edit_step()`, `add_step()`, `delete_step()` and `apply()` plan and verify the smallest edit. |
| `flowmodel.Functions` | Where Runner's importer looks for activity and condition files. |
| `flowmodel.check()` → `CheckResult` | Runner's own check of the YAML (`flowcheck.php`), without evaluating the code. |
| `flowedit.Plan` | The Designer's structural edits (move, rename, delete, add a Block or a Step): one replacement and what the text must read back as. |
| `flowfunctions.catalog()` → `Catalog` | The Flow's Modules and Functions, the Steps that reference them and the references that resolve to nothing; `create_module()`, `create_function()`. |
| `functest.run_test()` → `TestResult` | Test Function: one Function called as Runner would (`functest.php`), its real PHP with its real dependencies, bounded and cancellable; not a sandbox. `check()` against an `Expectation`; `Scenario`s in `.div/function-tests/`. `context_from_run()` → `FromRun`: a run's saved context as the input, Runner's own keys left out. `read_run_trace()` → `RunTrace` (its `TraceStep`s) and `context_before()` → `FromTrace`: the context before a Step, rebuilt from a run's traces with `simulate.Playback`, approximate, the keys holding a marker named. |
| `simulate.run_segment()` → `Segment` | Flow Simulation: Runner's own `--simulate` with the declared doubles, where no Function of the project is loaded or called. A `Session` folder in `.div/simulation/` keeps the Flow as simulated, the doubles, Runner's session and a `Trace` per segment. |
| `simulate.Playback`, `simulate.Cursor` | A simulation's events and a cursor over them. Moving it runs nothing; `Cursor` is shared with the Mock Simulation's line playback. |
| `funcscan.scan_file()` → `Scan` | What a Function's file asks its context for, read with tree-sitter and never run: the doubles a Mock Simulation needs. A help, not a proof. |
| `funcsim.simulate()` → `Simulation` | Function Mock Simulation: a checked `divide.function-simulation` v1 scenario (`SimRequest`) run by `funcsim.php`. The Function's real PHP runs; only its declared dependencies are doubled. It is not a sandbox, never side-effect-free, and not a Flow Simulation. An optional tripwire, a per-project opt-in first. |
| `rendercap.capture()` → `Capture` | The same test under divide's `DebugSession` with a call breakpoint on `divengine\div::__construct`: each stop reads what the constructor was given (`__divide_functest_render` in `functest.php`) as a `Render` (template file or text, data or data file, the caller's file and line), then goes on. Div's own sub-engines are left out; at most 100 renders, 5 MB of data each; markers make the data approximate. Div is not changed. |
| `functrace.record()` → `Simulation` | The same run watched line by line with divide's own `DebugSession`: a `divide.function-trace` v1 document (`FunctionTrace`), kept in `.div/function-simulation/`. |
| `functrace.LinePlayback` | A trace's PHP lines and a cursor over them. Moving it runs nothing. |

The UI modules behind them are in section 2; Runner's protocols and the
scenario and trace formats are in [function-simulation.md](function-simulation.md).

### 5.2 divide's MCP server (`divide.mcpserver`)

| Class / function | Responsibility |
|---|---|
| `tools.Tool`, `tools.Project` | The seven tools (`project_info`, `div_check`, `div_render`, `div_trace`, `div_trace_page`, `div_trace_mutation`, `div_check_dialect`), each on the same functions the IDE calls; the project the server is confined to, and the traces it keeps for paging. |
| `protocol.Server` | MCP's JSON-RPC for one project, whatever carries its messages. |
| `http.HttpServer` | The server over HTTP (`POST /mcp`) while divide runs, in threads of its own; `ui.mcp.McpMixin` starts and stops it. |
| `stdio.serve()` | `divide --mcp PROJECT`: one message per line on stdin and stdout. |

## 6. Language servers (`divide.lsp`)

- **`lsp.SERVERS`**: the known servers (phpactor, intelephense), TurboFrame
  `ServerSpec`s, and how to find their commands (a `.phar` runs with php).
- **`lsp.client.DivideSession`**: TurboFrame's `LspSession`, named divide: one
  server for one project, on pygls, in a process group of its own that ends
  with divide (its children too). It sends initialize, open/change/save/close
  (the whole text), completion, hover, signature and definition. Diagnostics
  arrive through a callback.
- **`ui.lsp.LspMixin`**: TurboFrame's: starts servers on demand, syncs
  documents (debounced), fills the completion list, shows hovers in a box.
  divide's hooks give the servers, the project as their folder, the PHP call a
  signature is about and what is said without a server; `DivEditor` merges the
  server's diagnostics with PHP's own. Options > Language servers
  (`ServersDialog`) is divide's.

## 7. Help (`divide.manual`)

`Book` items come from `books.json`. Markdown pages are turned into `Topic`
items (lines of `Span`, with `Link` cross references) by `_Writer`. Books are
copied from their sources by `tools/sync_book.py`, so documentation is
written once, in its own repository.

**Books in other languages.** A translation is one more entry of
`books.json` with the same `id`, a `language` and its own `source`; it takes
the rest from the original (the id's first entry). `registry()` gives every
book in every language; `books()` one per id, in `language()` (the
interface's, `i18n.current`, when some book is in it, else English). A
translation's pages are in `books/<id>.<language>/` with the original's page
names; `Book.dirs` is its folder, then the original's, so `files()`,
`source()` and the contents take a page not translated yet from the
original. Topic names, F1's topics and links are the same in every
language. `reading_in(lang)` shows the books as in another language for a
while (the index is built so); `use_root(path)` reads them from another
folder (tests: `tests/books`, an example book in English and Spanish).

**Full-text search (`divide.manual.fulltext`).** `sections(name)` splits a
page into its opening and its `#`-`###` sections, as plain words. `build()`
writes them to `search.sqlite` in two FTS5 tables with the same rowids:
`help` (Porter stemming) and `help_raw` (words as written). A `meta` table
holds the pages' `fingerprint()`. `connection()` uses the shipped file when
the fingerprint matches, else an in-memory index built on the spot. Each
language of the books has its file (`index_file(lang)`: `search.sqlite`,
`search.<lang>.sqlite`), made by `build_all()`; Porter is English's stemmer,
so the other languages index as written in both tables.
`search(text)` matches finished words in `help` and the last word as a prefix
in either table, sums the BM25 ranks (title 8, heading 4, text 1), falls back
to any word when no section has all of them, and returns `Hit` items (target
`book:Page#anchor`, title, heading, a snippet with the words marked).
`ui.helpsearch.HelpSearchDialog` shows them live as the developer types.

## 8. Interface languages (`divide.i18n`)

Texts are written in English and marked `_("...")`, or `ngettext(singular,
plural, n)` for plurals, with `{named}` placeholders filled by
`.format()`. `i18n` picks the language once, at import (`DIVIDE_LANGUAGE`,
then `--language` read from `sys.argv`, then the config's `language`, then
`LANGUAGE` / `LC_ALL` / `LC_MESSAGES` / `LANG`) and loads
`locale/<lang>/LC_MESSAGES/divide.mo`, or uses English when there is none.
TurboFrame's `Domain` and `choose_language` do the choosing and the switching,
for divide's texts and TurboFrame's alike. TurboFrame's Options > Language
(`turboframe.ui.language`, through `ui.language`) writes the config's choice.
`python -m turboframe.i18n_tools --domain divide --src src/divide all` extracts `locale/divide.pot` (the texts of `_()`, `N_()` and
`ngettext()`), merges it into each `divide.po` and compiles the `.mo` files
with Babel; `tests/test_i18n.py` runs TurboFrame's catalogue check. `tools/i18n_mark.py`
is the codemod that marked the texts, kept for new modules.

## 9. Themes (`divide.themes`)

`Palette` holds the ANSI slots, the UI roles (`UI_ROLES`) and the syntax
roles (`SYNTAX_ROLES`, fed by `TOKENS`). It produces a Textual theme with the
`$divide-<role>` variables and the rich styles for painted widgets.
`THEMES`: turbo-pascal, turbo-c, free-pascal, modern-dark, and five monochrome
ones built from a `Phosphor` (light levels of one hue): phosphor-white,
phosphor-green(-black), phosphor-amber(-black). A monochrome palette says the
few ANSI slots it may become with 16 colours (`ansi16_slots`: `slot16_of`
picks among them by light, so it never turns multicoloured), the attributes
that replace hue for some token kinds (`token_attrs`: warnings underlined,
deletions struck, comments italic), `marks` (the editor's margin draws
`►`, `■`, `+`, `-`, `~`), the menu text under the bar (`menu_active`) and the
hotkeys' style (`hotkey_style`, underlined); the other themes keep their
defaults, so they draw exactly as before.

## 10. Git and the forges (`divide.run.git`, `divide.run.forge`)

- **`run.git`** runs the system's `git` for everything and reads its machine
  formats: `status()` → `Status` (`Change`s by area, the branch, ahead and
  behind), `log()` → `Commit`s with their graph (every branch, not the
  stash), `blame()` → `BlameLine`s (unsaved text included), `diff_of()` /
  `diff_of_commit()` and `parse_diff()` → `Diff` (`DiffFile`, `Hunk`,
  `DiffLine`), `branches()` → `Branch`, `stashes()` → `Stash`. Changes go
  through git: `stage`, `unstage`, `discard`, `commit()`, `switch()`,
  `merge()`, `stash()`, `pull()`, `push()`, each a `Result` with git's lines.
  A failure raises `GitError` with git's words.
- **`run.forge`**: `detect(root)` finds the remote (`origin`, else the first)
  and its `Forge` (`github` through `gh`, `gitea` through `tea`);
  `PullRequest` and `Issue` are read from their JSON; creating, checking out
  and merging run the programs.
- **`ui.git.GitMixin`** is TurboFrame's (`turboframe.ui.git`, with every
  feature): it holds the windows, refreshes git's state (the project window's
  marks, the editor's margin) after each change and every few seconds, reads
  again the editors whose files git rewrote (not those with unsaved changes),
  and runs the long commands under the progress box, their output in a
  `LogWindow`. divide gives the folder, the windows' places (the Git log along
  the bottom) and the diff's editor colours. The Composer and web server logs
  are TurboFrame `LogWindow`s too.
  **`ui.forge.ForgeMixin`** holds the forge's window.

## 11. Composer and the Div setup (`divide.run.composer`, `divide.run.setup`)

- **`run.composer`** finds Composer (`$DIVIDE_COMPOSER`, the configured path,
  a `composer.phar` in the project, the `PATH`), reads the `Project`
  (`composer.json` and `composer.lock` as `Package`s), searches Packagist
  (`search()`, `versions()`), and runs every change with its output line by
  line (`run()`). Only a new `composer.json` is written by divide
  (`NewProject`).
- **`run.setup`** reads `.div/setup.json` (walking up from the project) and
  `~/.div/setup.json` into a `DivSetup` of `Layer`s: the project over the
  user, `null` dropping a user's value, lists joined, objects merged, an
  invalid entry left out as a `Problem`. `DivSetup.bridge()` is what
  `bridge.php` applies to every request (constants before Div loads, then
  Div's static API). A project's `php` section waits as `Untrusted` until the
  developer trusts it (`trust()`, a hash in `~/.div/trust.json`).
- **`ui.divsetup.DivSetupWindow`** edits the setup file's buffer, one undoable
  edit per change, and shows what is in effect and where it comes from.

## 12. Outlines (`divide.outline`)

`outline(lang, text)` returns a tree of `Node`s (kind, label, place,
children) from the builder of the language's family: `php` (tree-sitter),
`div` (the lexer's blocks), `markup` (HTML, XML, Markdown), `code`
(JavaScript, CSS, SQL, shell) and `data` (JSON, YAML, TOML, INI, CSV). A
label is made of spans with the editor's token kinds, and a `Painter` colours
them as the editor would. `ui.outline.OutlineWindow` shows them, and the
project window unfolds a file into the same nodes.

## 13. Key collaborations

### 13.1 Render a template (UC4)

```mermaid
sequenceDiagram
    actor Dev as Developer
    participant App as Divide
    participant Box as ProgressDialog
    participant R as run.render
    participant B as php bridge.php
    participant Div as Div engine
    Dev->>App: Ctrl+F9
    App->>Box: show "Template: page.tpl"
    App->>R: render(engine, path, text, data)
    R->>B: JSON request (stdin)
    B->>Div: new div(code, data); show
    Div-->>B: output, warnings
    B-->>R: JSON reply (stdout)
    R-->>App: RenderResult
    App->>App: Output window, Messages window
    App->>Box: verdict (Success / Errors)
```

### 13.2 Check while typing (UC3)

```mermaid
sequenceDiagram
    participant Ed as DivEditor
    participant App as Divide
    participant Lx as Lexer + diagnostics
    participant R as run.render (resolve)
    Ed->>Lx: text changed: tokens, blocks, diagnostics
    Lx-->>Ed: highlight map, Diagnostic list
    Ed->>App: DiagnosticsChanged
    App->>App: debounce 0.4 s
    App->>R: resolve_includes(path, includes)
    R-->>App: IncludeTarget per include
    App->>Ed: unresolved includes become diagnostics
    App->>App: refresh Messages window, status hint
```

### 13.3 Go to file / command palette (UC13)

```mermaid
sequenceDiagram
    actor Dev as Developer
    participant App as Divide (PaletteMixin)
    participant G as git ls-files
    participant D as PaletteDialog
    Dev->>App: Ctrl+P (or Alt+P)
    App->>G: project_files(root)
    G-->>App: relative paths
    App->>D: files, menu_items(menu bar), open files first
    Dev->>D: types letters (">" for commands)
    D->>D: rank(): linear fuzzy match, highlight offsets
    Dev->>D: Enter
    D-->>App: chosen item
    alt a file
        App->>App: open_file(root / path)
    else a command
        App->>App: post CommandMessage(command, param)
    end
```

### 13.4 Debug a PHP script (UC11)

```mermaid
sequenceDiagram
    actor Dev as Developer
    participant App as Divide (RunMixin)
    participant S as DebugSession
    participant P as php + Xdebug
    Dev->>App: F8
    App->>S: listen on a free port
    App->>P: php -dxdebug.mode=debug script.php
    P->>S: connect (DBGp init)
    S->>P: breakpoint_set..., step_over
    P-->>S: break at file:line
    S-->>App: location, stack, variables
    App->>App: show line, Watches, Call stack
```

### 13.5 Start with nothing, then open a folder (UC1)

```mermaid
sequenceDiagram
    actor Dev as Developer
    participant M as app.main
    participant App as Divide
    participant R as divide.recent
    participant W as WelcomeWindow
    Dev->>M: divide
    M->>App: Divide(root=None, files=[])
    App->>R: entries("folders"), entries("files")
    App->>W: place(desktop size), show
    Dev->>W: Enter on a recent folder
    W->>App: welcome_chosen("folder", path)
    App->>App: open_folder(path): unsaved changes asked, services stopped, windows closed
    App->>R: add("folders", path)
    App->>App: project window, status hint
```

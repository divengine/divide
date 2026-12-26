# Supplementary Specification

The requirements that are not use cases: qualities (FURPS+) and constraints.

## Functionality (cross-cutting)

- **F1 Div is the authority.** Rendering, include resolution, data decoding,
  dialect validation and loading, tracing and translation are answered by
  Div through `run/bridge.php`. Python never reimplements a decision Div
  makes. Where the editor must work without PHP (highlighting, static
  checks), the lexer mirrors Div's matching rules, and `div.php` is the
  reference when it and the wiki disagree (see [div-language.md](div-language.md)).
- **F2 Libraries through their public APIs.** divide works with any Div 6.x
  installation, through Div's public API, and keeps Div's responsibilities
  apart from its own. A Divengine library is not changed merely to
  accommodate the IDE: any change is an explicit technical decision in that
  library's project. Bugs found in Div are reported upstream, not patched
  locally.
- **F3 Reuse before building.** divide uses existing tools: tree-sitter for
  PHP, `php -l`, Xdebug, `php -S`, LSP servers, git, `gh`, `tea`,
  Composer and Textual's widgets. What git or Composer change (the
  repository, `composer.json`) is changed by them, never edited behind them.
- **F4 Plug-in languages and books.** A language is one entry in
  `divide.lang`, and a help book is one entry in `manual/books.json`.

## Usability

- **U1 Borland conventions.** Menus, keys (F2, F3, F5, F6, Alt+F3, Ctrl+F9,
  Alt+F9, Alt+F8...), dialogs, histories and colours follow Turbo
  Pascal / Turbo Vision. VS Code conventions are added only where the Borland
  IDEs had nothing (Go to file, command palette, Find in files, a folder
  opened only when given and the Welcome window), with keys
  every terminal passes on: Ctrl+P, Alt+P, Shift+F2 (Borland Pascal's Grep),
  not VS Code's Ctrl+Shift+P / Ctrl+Shift+F, which Windows Terminal keeps.
- **U2 Keyboard first, mouse too.** Everything can be done from the keyboard.
  The mouse moves, resizes and clicks. Opening a file in a list or tree takes
  a double click, so a single click only selects.
- **U3 The status line tells you the next step.** It shows the key hints for
  the context and a hint about the active window.
- **U4 Context help.** F1 explains the active window, and every window has a
  help topic.
- **U5 Wizards over crowded screens.** Paths have a Browse button and
  suggested values come from what is declared.

## Reliability

- **R1 No lost work.** Closing a window or quitting asks about unsaved
  changes. Views over a buffer (data tree, dialector) edit the buffer, so
  undo and the dirty flag keep working.
- **R2 External tools fail soft.** A missing PHP, Div, Xdebug, language
  server, git, `gh`, `tea` or Composer disables the feature and says why.
  External programs never ask questions (there is no terminal to answer
  them): what needs a password fails and says so. It never takes down the
  IDE.
- **R3 Long jobs can be stopped.** Renders, checks and scripts run under the
  progress box, and Esc stops them.
- **R4 No orphan processes.** No process divide starts outlives it, however
  divide ends.

## Performance

- **P1 Typing stays immediate.** A template is lexed again on each edit
  (about 20 ms per 1,000 lines, one lexer kept per dialect; incremental
  lexing when it matters, see [div-language](div-language.md)). Include
  resolution and checks are debounced and run in the background.
- **P2 Bounded algorithms on user data.** For example, the fuzzy matcher of
  Go to file is linear in the occurrences of each letter, where an
  enumeration of combinations could fill memory on long paths. Find in files
  skips binary files and files over 2 MB, and caps its matches.
- **P3 Modest memory.** divide must be comfortable on small virtual machines
  (a few GB of RAM, shared with other services). Background processes (PHP,
  language servers) are started on demand and stopped on exit.

## Supportability

- **S1 Same look in every terminal.** divide's own glyphs are ASCII or
  CP437, single width, with no Nerd Fonts and no emoji (`tests/test_glyphs.py`).
  Translations may also use the Latin-1 letters CP437 lacks (Á, Í, Ó, Ú...):
  they are one cell wide in every font (`tests/test_i18n.py`).
- **S2 Colour depth.** Truecolour, 256 and 16 colours. On 16-colour
  terminals each colour maps to its own ANSI slot. `--colors` can force a
  depth.
- **S3 Platforms.** Linux and Windows terminals, including over SSH and
  tmux, each tested in CI, and a web browser on the same computer
  (`divide --web`). macOS is experimental: its tests run only by hand and
  releases since 0.11.0 have no macOS binaries ([deployment](deployment.md)).
  Python 3.11 or newer (developed on 3.14), or the standalone binaries of
  each release, which need no Python.
- **S4 Testable without a terminal.** The UI is tested headless with
  Textual's pilot. Language logic is UI-independent and unit-tested.
- **S5 Interface languages.** The interface (menus, dialogs, hints,
  messages) is translatable with gettext, and ships in English and Spanish.
  The language is the system's, Options > Language, `--language` or
  `DIVIDE_LANGUAGE`, and applies at start. What Div, PHP, Xdebug and
  language servers say is not part of it. The help books are translated as
  books: a translation is a repository of its own (a wiki in Spanish), synced
  as one more entry of `books.json`; divide shows each book in the
  interface's language when it has it, and a page not translated yet in the
  original language.

## Design constraints

- Python with Textual 8.2, textual-vision 0.0.1 (pinned) and TurboFrame
  (pinned to a release tag, used through its public names only),
  tree-sitter and tree-sitter-php, pygls for LSP, and jsonschema for a JSON
  file's JSON Schema.
- One process for the UI. External work goes to subprocesses (PHP, servers)
  or threads (file searches), never blocking the event loop.
- Configuration is a single JSON file under `$XDG_CONFIG_HOME/divide`.

## Documentation requirements

- The user manual is the wiki. It documents divide only and links to Div's
  docs. The same pages are built into the help (`tools/sync_book.py`).
- Screenshots come from the real application (`tools/wiki_shots.py`). They
  are regenerated only after a UI change has been reviewed.
- This folder holds the technical documentation (RUP artifacts).

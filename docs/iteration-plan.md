# Iteration Plan and History

divide follows RUP's phases in short iterations. Each iteration ends with
working, tested software pushed to `main`, with the manual updated once the
UI has been reviewed. Dates are commit dates.

## Phases

| Phase | Goal | Milestone | State |
|---|---|---|---|
| **Inception** | Is an IDE that speaks Div through Div worth building, and feasible on Textual? | Lifecycle Objectives: lexer prototype, TV shell, render through PHP | done (2026-11-12) |
| **Elaboration** | Prove the architecture: bridge, background checks, layered core, plug-in tables | Lifecycle Architecture: check while typing, includes by Div, help books, LSP | done (2026-11-13) |
| **Construction** | Build the features on that architecture | Initial Operational Capability: run and debug PHP, web server, trace, themes, navigation | done (2026-11-18) |
| **Transition** | Release to Div users: packaging, installation, feedback | Product Release: 0.1.0 (2026-11-18); releases since then up to 0.12.0 (2026-12-04) | in progress: releases go on, each with its note in `releases/` |

## Iteration history

| # | Phase | Dates | Delivered |
|---|---|---|---|
| I1 | Inception | 2026-11-12 | Dialect-aware Div lexer and editor; Turbo Vision interface on textual-vision; drop shadows; Search menu; render through PHP and Div. |
| E1 | Elaboration | 2026-11-12 | Div JSON (highlighting, validation, references) and its tree editor; diagnostics while typing and the Messages window. |
| E2 | Elaboration | 2026-11-13 | Completion (variables, loops, includes, tags); project window file operations; includes resolved by Div, Ctrl+Enter; demo project and wiki screenshots. |
| E3 | Elaboration | 2026-11-13 | Dialector; template translation between dialects; dialects loaded and validated by Div; Browse buttons. |
| E4 | Elaboration | 2026-11-13 | Built-in help as books (divide's manual, Div's docs); PHP editor (tree-sitter, `php -l`); generic LSP client (phpactor, intelephense), signatures and docs; `tools/install.sh`. |
| C1 | Construction | 2026-11-14 | Run PHP scripts; Xdebug debugger; progress box; built-in web server with per-request debugging. |
| C2 | Construction | 2026-11-14 | Render trace (Div's mutations up to the fixed point); outline of PHP files; Turbo Pascal colours; ASCII/CP437-only screen. |
| C3 | Construction | 2026-11-15 | Progress bar; frame scroll bars; colour themes (turbo-pascal, turbo-c, free-pascal, modern-dark) and colour depth; File > Open as Turbo Pascal's; input line histories. |
| C4 | Construction | 2026-11-15 to 16 | Outline of Div templates; Go to file and the command palette; Find in files; double click to open in the project window; technical documentation (this folder); the manual's screenshots in the Free Pascal theme; Alt+P and Shift+F2 instead of Ctrl+Shift+P / Ctrl+Shift+F, which Windows Terminal keeps; Help > Search (full-text, ranked, SQLite FTS5) with its index built at sync time; Free Pascal dialogs readable (frame, title and label hotkeys); the progress box fixed (frame, full bar, closes by itself); the interface translatable (gettext) and in Spanish, Options > Language; highlighting of HTML, CSS, JavaScript, Markdown, SQL, XML, YAML, TOML, shell, INI and CSV. |
| C5 | Construction | 2026-11-16 | The help books in the interface's language (the manual and Div's docs in Spanish); the outline of every language divide colours, as a tree; the project window unfolds a file into its members; no child process outlives divide; Alt+letter in real terminals; `tools/screencast.py` (GIFs from the real app). |
| C6 | Construction | 2026-11-17 | The Div setup of a project (`.div/setup.json`, `~/.div/setup.json`, trust of `php` settings) and Options > Div setup; Tools > Composer packages; the data tree edits in place; Div's block-clash rule for dialects (divengine/div#36); a filter over every list and tree; the manual's GIFs. |
| C7 | Construction | 2026-11-18 | Cut, copy, paste and move in the project window; CI on Linux, macOS and Windows; Windows fixes (paths with `/`, phars, `php -S` ports, Xdebug paths, the project window's bar). |
| T1 | Transition | 2026-11-18 | Standalone binaries (PyInstaller) and the Release workflow: archives, deb, rpm, apk, Arch, AppImage, MSI, Homebrew tap, Scoop; `VERSION` and `releases/<v>.md`; GPL-3.0-or-later. **0.1.0**. |
| T2 | Transition | 2026-11-18 to 19 | Git: marks in the project window and the editor's margin, Changes, diffs as a code review, commit, history with its graph, branches, merge, stash, blame, pull, push; pull requests and issues (GitHub, Gitea). winget and the Microsoft Store wired, then turned off until their accounts are ready. **0.2.0**. |
| T3 | Transition | 2026-11-19 | A folder only when it is given, the Welcome window (recent folders and files), File > Open folder and Close folder, files with no folder; the mouse wheel on the Turbo Vision lists; the technical documentation brought up to date. **0.3.0**. |
| T4 | Transition | 2026-11-19 to 20 | divide's own MCP server: an MCP client checks, renders and traces the project's templates through the real Div, with the project's Div setup (Options > MCP server over HTTP, `divide --mcp` over stdio). **0.4.0**; `divide --mcp` answering a client that closes stdin at once, **0.4.1**. |
| T5 | Transition | 2026-11-21 | Runner Flows: run, pause and resume, Blocks and Steps edited from the keyboard; the project window follows changes made outside divide; five phosphor themes. **0.5.0**. |
| T6 | Transition | 2026-11-22 | The Flow Designer: a Flow as a board of Blocks and Steps designed from the keyboard, the YAML file still the Flow; the context as a tree or as JSON. **0.6.0**; the generator example (`examples/generator`) to try it on, **0.6.1**. |
| T7 | Transition | 2026-11-22 | Runner's Modules and Functions in the Flow Designer: the Functions window, Functions made from templates, attached to Steps and opened in the PHP editor; `.div/runner.json`. **0.7.0**. |
| T8 | Transition | 2026-11-22 | Test Function: one Runner Function called alone with a JSON context, as Runner would, with its real dependencies, and the same call debugged. **0.8.0**. |
| T9 | Transition | 2026-11-23 | Flow Simulation: Runner 0.3 simulates a Flow with test doubles, no Function of the project loaded or called; its trace replayed on the board; a paused simulation resumed in a new process. **0.9.0**. |
| T10 | Transition | 2026-11-23 to 26 | Function Mock Simulation: one Runner Function's real PHP run with its declared dependencies doubled (not a sandbox, not a Flow Simulation), its PHP lines traced with Xdebug and replayed in its code. **0.10.0**. |
| T11 | Transition | 2026-11-27 to 30 | Template data providers: a PHP script of the project prints a template's data as JSON, run only when asked (Run > Refresh template data) and trusted, its output kept as a snapshot that rendering, the render trace, completion and the MCP server use; the data file chosen for a template kept in `.div/data-files.json`; macOS made experimental (no automatic CI job, no binaries); acceptance tests of whole journeys in Pilot and in a real terminal; fixes for #30, #16, #33 and #39. **0.11.0**. |
| T12 | Transition | 2026-12-01 to 04 | divide on TurboFrame (pinned v0.3.0): its processes, editor, explorer, search, Git windows and language servers come from the framework they were extracted to; `divide --web`, the same divide in a browser on the same computer; atomic saves that keep permissions and newlines and ask before overwriting a file changed on disk; CI in a real browser on Linux and Windows. **0.12.0**. |
| T13 | Transition | 2026-12-21 to 26 | Stabilization against TurboFrame: TurboFrame v0.5.3, then v0.7.0; TurboFrame's test helpers and a time limit per test (#30, #47); CI on Windows with Python 3.11 and a `package` job that installs the wheel in a clean environment; divide on TurboFrame's public API only, the private members still used listed by a test; the Mock Simulation's progress box (#51). Then the generator's loop inside divide: what a Flow run changed in its output folder, an approved output, generating twice in bubblewrap, warnings for inputs that change between renders, Test Function from a run's context, a model checked against its JSON Schema. **0.13.0**. |
| T14 | Transition | 2026-12-27 to 29 | A model completed from its JSON Schema as it is typed (H6b); the Div renders a Function made, traced with the data its call gave them (H7); TurboFrame v0.8.2; the Flow tree's cursor placed when it is rebuilt; the open CI issues closed (#24, #30, #33, #47), one issue per new intermittent failure from now on. **0.14.0**. |
| T15 | Transition | 2026-12-29 to 30 | divide's scope decided by the owner: the IDE of the Divengine ecosystem, no generator unit, two kinds of MCP (vision, README, glossary, help). Ways in divide: Tools > Ways reads a project's ways, controllers, hooks and rules from its code; Debug > Divengine libraries shows what Ways registered where the program stopped, through `ways::getRegistry()` (Ways 2.6, divengine/ways#5). **0.15.0**. |
| T16 | Transition | 2026-12-30 | Nodes in divide: Tools > Nodes finds a project's Nodes databases and shows, from their files, their schemas, nodes, references and Nodes' own files (stats, each node's index record, the full-text index by word, the orders in their order), each also as stored (PHP's `serialize()` text); a node edited as JSON and written back under Nodes' own lock, never over a change made meanwhile. Nodes' `getIds()` lock-file fix proposed to Nodes (divengine/nodes#7). **0.16.0**. |
| T17 | Transition | 2026-12-30 | Nodes completed in divide: Debug > Divengine libraries shows a paused program's `nodes` objects (schema, triggers, indexers) and opens Tools > Nodes at their schema; the PHP editor warns about a before-add trigger that returns nothing and a `where` that is not PHP, and completes schemas, parameter keys and stored fields; Tools > Nodes draws a database's relations from its references (Ctrl+E). In the libraries: Nodes 3.0.0 and 3.0.1 (Div's CI and release model, PHPStan), Ways 2.6.0. **0.17.0**. |

## Next: plan

| Item | Kind | Notes |
|---|---|---|
| Developing a project's PHP MCP server | feature | Start it, list its tools, call them with arguments, see the answers, debug its PHP under Xdebug. A project's MCP is not divide's own. |
| Project structures and scaffolding | later | Proposing structures (Composer, Div, a wizard) and architecture-level help, after the libraries are well supported. divide defines no generator unit (decided 29 Dec 2026). |
| winget, Microsoft Store, PyPI | deployment | Wired in the Release workflow and off: winget needs the `WINGET_TOKEN` secret, the Store a product in Partner Center (`MSSTORE_*`), PyPI the project's account. Turned on when the owner says so. |
| Signed binaries | deployment | macOS and Windows ask before the first run of an unsigned binary. |
| Folders before files in File > Open | change request | Offered, not decided. |
| Static members marked in the PHP outline | enhancement | |
| Live stepping in the render trace | enhancement | |
| A test runner that runs one file at a time with a memory guard | environment | For small VMs. |

## Risk list

| Risk | Probability | Impact | Mitigation |
|---|---|---|---|
| TurboFrame changes under divide | medium | high | Pinned to a release tag, adopted in a pull request of its own after reading its notes; divide imports only TurboFrame's public names, and `tests/test_tf_coupling.py` lists the private members its subclasses still use (software architecture, 6.1). |
| textual-vision is young (0.0.1) and may change or stall | medium | high | Pinned version (TurboFrame pins it too); divide's additions are subclasses, not patches; divide could vendor it if needed. |
| Div's internals used by the bridge (trace, translate, dialect checks) change between versions | medium | medium | Ask through public API where possible; the bridge reports Div's version; tests with a real Div checkout. |
| Terminals differ in keys (Ctrl+Shift, Ctrl+Enter) and glyphs | high | medium | No command depends on Ctrl+Shift (Windows Terminal keeps Ctrl+Shift+P and Ctrl+Shift+F: Alt+P and Shift+F2 instead); Ctrl+J for Ctrl+Enter; ASCII/CP437 only; tested through SSH and tmux. |
| Memory on small VMs (language servers, PHP, tests) | high | medium | On-demand processes, bounded algorithms, tests run one file at a time. |
| Lexer drift from Div's real matching rules | low | high | `div.php` as the reference; design note [div-language.md](div-language.md); lexer tests; render and checks by Div itself. |
| Scope creep (a general-purpose IDE) | medium | medium | The vision's scope: tools serve the engineering of generators; languages and books are plug-ins, so the core stays small. |
| External programs change their output (git, `gh`, `tea`, Composer) | low | medium | Their machine formats (`--porcelain=v2`, `--json`) where they have them; parsers tested on recorded output; a failure shows the program's own words. |
| Distribution channels depend on third parties (stores, package indexes, signing) | medium | low | Every channel is optional in the workflow; a release publishes only files that work without them. |

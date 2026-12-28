# Acceptance Test Catalogue

**Status: under review.** Ten scenarios are automated and run in CI on Linux (marked
**automated**). The others are the proposed catalogue, not tests yet. How they are automated,
run and reported is in [acceptance-testing.md](acceptance-testing.md).

Each scenario states what a developer does and what they can observe. The use cases are those of
the [use-case model](use-case-model.md).

## Conventions

- **IDs are stable.** An ID is never reused or renumbered. A retired scenario keeps its ID, marked
  retired. The ranges group the scenarios by area, not by use-case number, so a use case can be
  split or renumbered without changing them:
  - `AT-001`-`AT-009`: start, files, editing and exit;
  - `AT-010`-`AT-029`: generators (Flows, Functions, templates and their data);
  - `AT-030`-`AT-049`: the project's tools (git, Composer, the web server, the debugger);
  - `AT-050`-`AT-069`: help, configuration and languages.
- **Real-terminal tests** have IDs of their own, `RT-nnn`. They cover what only a real terminal shows: the
  program started as installed, the keys as a terminal sends them, the screen it draws, and how
  the process ends.
- **Layer:**
  - **J** is a user journey with Textual's Pilot, inside the test's process;
  - **T** is the real terminal;
  - **J+T** is both. The terminal variant is then a smoke test of the same journey, and the
    journey keeps the detailed checks.
- **Expected results are observable.** Each is something on the screen, in a file, a process or
  an HTTP answer, never a value read from divide's internals. A journey reaches its state only
  through keys and the command line. Its precondition files are made by the test before divide
  starts, the way a developer's project is already on disk.
- **Every scenario** runs on Linux, on a copy of the project, with settings, histories and Div setup of its
  own. After divide exits, no process the scenario started is left.

## Start, files, editing and exit

| ID | Use cases | Layer | Preconditions | Actions | Expected results | Status |
|---|---|---|---|---|---|---|
| AT-001 | UC1, UC2 | J | A project with `page.tpl` holding `Hello`. | `divide PROJECT page.tpl`; type `World `; F2; Alt+X. Open the project again with the same file. | The window names `page.tpl`; after F2 the file on disk holds `World Hello`; divide exits. Opened again, the screen shows `World Hello` with no unsaved mark. | **automated** |
| RT-001 | UC1, UC2 | T | As AT-001, in a 120x34 terminal, with the installed `divide`. | The same as AT-001's first part. | As AT-001, plus: the screen is drawn (title, status line), the exit code is 0, and no process of the test is left. | **automated** |
| AT-002 | UC1 | J | A project with two files, one of them modified and not saved. | Alt+X; answer **No** (keep editing); Alt+X; answer **Yes** or **No** to saving. | Asked once per unsaved file. **No** keeps divide open. Saving writes the file; not saving leaves the disk as it was. | proposed |
| AT-003 | UC1 | J | No folder given. | `divide`; open a folder from the Welcome window; File > Close folder. | The Welcome window lists the folder as recent; Close folder goes back to Welcome. | proposed |
| AT-004 | UC13 | J | A project with files in subfolders. | Ctrl+P, type a few letters, Enter; Shift+F2, search a word, Enter. | The chosen file opens. Find in files lists every match, and Enter opens the line with the match selected. | proposed |
| RT-002 | UC12, UC1 | T | A project with `index.php`; PHP; a free local port. | `divide PROJECT`; Run > Web server; empty the address and type a free one; Tab to "Open in the browser" and clear it; Start; fetch a page over HTTP from outside divide; Alt+X. | The page is served by divide's `php -S`, a real child process. divide exits with 0 within 15 s, and no process of the test is left, the server included. | **automated** |
| RT-003 | UC1 | T | A project. | Start divide; resize the terminal to 80x24 and back; Alt+X. | The screen is redrawn at each size (status line visible); exit code 0. | proposed |
| RT-004 | UC15 | T | A project; the interface in Spanish (`LANG=es_ES.UTF-8`). | Start divide; F10; Esc; Alt+X. | The menu bar and status line are in Spanish; only ASCII/CP437 glyphs are drawn; exit code 0. | proposed |
| RT-005 | UC6, UC1 | T | A project with `templates/page.tpl` whose provider sleeps 60 s (its limit 60 s); PHP. | `divide PROJECT templates/page.tpl`; Alt+R, H; T; once the progress box shows, Esc; Alt+X. | The provider's PHP (a child of divide) is gone after Esc, long before its 60 s; the box says Stopped; divide exits with 0; no process of the test is left. | **automated** |
| RT-006 | UC3, UC12 | T | A project with `a.php`; PHP and phpactor; no settings. | `divide PROJECT PROJECT/a.php`; wait until the language server runs; Alt+X. | The server is a real child of divide; divide exits with 0 within 15 s; no process of the test is left, the server and what it started included. | **automated** |

## Generators

| ID | Use cases | Layer | Preconditions | Actions | Expected results | Status |
|---|---|---|---|---|---|---|
| AT-010 | UC20 | J (+T proposed) | A copy of `examples/generator` with its Composer packages; no `build/`, no saved run. | `divide PROJECT flows/generate_php_dto.yml`; Alt+1; Ctrl+F9; type `generate.json`; Enter. Then the same again. | First run `done`, and the report says the class was generated. The artifacts pass the **independent check** (below). The second run is `done`, skips generation and leaves both files byte for byte as they were. No process left. | **automated** |
| AT-011 | UC20 | J | As AT-010; the model has a field of type `integer`. | Run the Flow. | The run ends in error before anything is written: no `build/`, the problem is in Messages. | proposed |
| AT-012 | UC20 | J | A Flow whose Step pauses. | Run it; Resume. | The first run ends paused; Resume continues from the saved context and ends `done`; the Steps already run are not run again (their side effects are not repeated). | proposed |
| AT-013 | UC23, UC20 | J | `examples/generator`; a doubles file that answers `outputs_current` with `false` and `true`. | Shift+F9 with each doubles file; then a real run. | The simulations take each path on the board, and no file of `build/` is written by them. The real run writes `build/`. A simulation never touches the real run's checkpoint. | proposed |
| AT-014 | UC22 | J | `examples/generator`; Test Function on `render/php_class` with a JSON context. | T on the Step; type the context; Ctrl+F9. | The report gives the returned path and the context's changes. The file is written (the Function runs for real). | proposed |
| AT-015 | UC24 | J | A Function with a declared dependency; Xdebug. | Shift+T; confirm the null doubles and the opt-in; run; F7/F8 in the playback. | The real PHP runs with the dependency doubled; its lines are replayed in its file; nothing runs again on F7/F8. | proposed |
| AT-016 | UC6, UC4 | J | `templates/dto.tpl` and a data file `fixtures/dto.json` elsewhere. | Run > Data file, choose it; Ctrl+F9; close divide and open the project again; Ctrl+F9. | The render uses the chosen data both times. Run > Data file > Default goes back to Div's convention. (Needs H1a, divide#59.) | proposed |
| AT-017 | UC3, UC4, UC5 | J | A template with an unclosed block, then fixed. | Alt+F9; fix it; Ctrl+F9; F7. | Messages lists the unclosed block. After the fix, Output shows Div's result and the trace lists Div's mutations. | proposed |
| AT-018 | UC21 | J | A Flow. | Ctrl+T; Ins a Step; Ctrl+Z. | The YAML file gains exactly that Step, with comments kept. Ctrl+Z gives the file back byte for byte. | proposed |
| AT-019 | UC6, UC4 | J | A copy of `examples/generator` with its Composer packages; its `.div/data-files.json` gives `templates/dto.tpl` the provider `tools/template-data.php`; no snapshot; nothing trusted. | `divide PROJECT templates/dto.tpl`; Run > Refresh template data (Alt+R, H); Trust and refresh (T); Ctrl+F9. | The trust question names the script and says it is real PHP, not a sandbox. One snapshot is written under `.div/data-snapshots` (kept out of git there). Output holds, byte for byte, what the generator's own `render()` gives for the model, with PHP started by the test. No process left. | **automated** |
| AT-020 | UC6 | J | As AT-019; the provider leaves a witness file when it runs. | Run > Refresh template data; Cancel; again; Cancel. | Asked both times. No witness file, no snapshot, no PHP of the provider at any point. | **automated** |
| AT-021 | UC6 | J | As AT-019, with a time limit of 2 s; trusted and refreshed once from divide. | The script exits with 1, then prints JSON that is not valid, then sleeps past the limit; Run > Refresh template data and Refresh (R) on the changes each time. | Messages says why each time (exit code 1; no valid JSON with its line and column; longer than 2 s and stopped) and that the last valid data is kept. The snapshot keeps the first refresh's data and records the failure. The sleeping PHP is stopped. No process left. | **automated** |
| AT-022 | UC6, UC4, UC17 | J | As AT-020; trusted with one refresh from divide, then the snapshot removed from Run > Template data provider and the witness deleted. | Type in the template; Ctrl+Space; Alt+F9; divide's MCP server `div_render` of the template. | No witness file and no snapshot afterwards: nothing but the user's refresh runs a provider. MCP refuses: the template has no valid snapshot, and the server never runs providers (no other file is used instead). | **automated** |
| AT-023 | UC6 | J | As AT-019; trusted and refreshed once from divide. | Add one line to the script; Run > Template data provider (Alt+R, V); Close; Run > Refresh template data; Refresh (R). | The provider box says the snapshot is stale, and nothing ran (the snapshot is unchanged). The refresh first shows the added line. Afterwards the snapshot has the new data and the box says it is valid. | **automated** |
| AT-024 | UC21 | J | `examples/generator`; `flows/generate_php_dto.yml`. | Run > Flow designer at 80, 120 and 160 columns; scroll the board each way; select each card. | Lanes, headers and cards are drawn whole at each width; a long relationship and a glyph crossing stay readable; the inspector truncates without cutting the selected item's name; the focused card is the one marked. | proposed |
| AT-025 | UC21 | J | As AT-024. | Arrows, Home, End, Tab and Shift+Tab on the board; Ctrl+Enter on a call and on a jump, then back; Ctrl+D (tree, board); Ctrl+T (YAML, board); Ctrl+Enter on a Step whose Function exists. | Every move is reachable without the mouse; following a call or jump lands on its target and back returns; each switch keeps the selected item; the Function's PHP opens at its definition. | proposed |
| AT-026 | UC21 | J | A Flow with comments, quoted scalars, CRLF line ends and one flow-style mapping; then the same file with a YAML error. | Ctrl+T; add a Step, rename a Block that other Steps reference, delete a Step that has incoming references; Ctrl+Z after each, then Ctrl+Y; F2. With the YAML error: try to edit on the board. | Only the edited lines change; comments, quotes and CRLF are kept; renames rewrite the references and a delete says which references it removed; each Ctrl+Z is one edit back and Ctrl+Y redoes it. With the YAML error the board edits nothing and says to fix the YAML. | proposed |
| AT-027 | UC21 | J | As AT-024; each of the five phosphor themes in turn. | Select a card; look at a call and a jump, a Step with an error, one with a warning and a disabled control. | Each of those is told apart without hue (line style, glyph, bold or reverse video), in every phosphor theme. | proposed |
| AT-028 | UC21 | J | As AT-024. | Click a card and a header; double-click a card; scroll with the wheel. | A click selects, a double-click opens the card's dialog (its Block or Step), the wheel scrolls the board; the keyboard still does all of it afterwards. | proposed |

**The independent check of `examples/generator`'s artifacts** (`acceptance/support/generated.py`)
never uses the generator's own code:
- `php -l` on the class;
- the class loaded in a PHP process of its own and read back through Reflection: the model's
  fields, in order, with their types and nullability, as promoted readonly properties, and
  `fromArray()` / `toArray()`;
- the README lists every field;
- the manifest's hashes are the files' SHA-256.

## The project's tools

| ID | Use cases | Layer | Preconditions | Actions | Expected results | Status |
|---|---|---|---|---|---|---|
| AT-030 | UC16 | J | A git repository with a modified file. | Git > Changes; Space; Ctrl+K, type a message, Enter. | `git log` (run by the test) has the commit with that message and that file. | proposed |
| AT-031 | UC10 | J | A PHP script that prints its arguments. | Run > Parameters; Ctrl+F9. | Output shows the arguments; PHP's error, if any, is located in Messages. | proposed |
| AT-032 | UC11 | J | A PHP script; Xdebug. | Ctrl+F8 on a line; F7 until it stops; Ctrl+F4 to evaluate a variable; Ctrl+F2. | The debugger stops on the breakpoint; Evaluate shows the value; reset leaves no PHP process. | proposed |
| AT-033 | UC18 | J | A project with `composer.json`. | Tools > Composer packages; install. | `vendor/` is written; the window lists the installed versions. | proposed (needs network or a local repository) |

## Help, configuration and languages

| ID | Use cases | Layer | Preconditions | Actions | Expected results | Status |
|---|---|---|---|---|---|---|
| AT-050 | UC14 | J | None. | F1; Help > Search, type `dialect`; Enter. | The help opens at a section about dialects. | proposed |
| AT-051 | UC15 | J | None. | Options > Colors, choose another theme; exit; start again. | The theme holds after the restart (kept in the test's own settings). | proposed |
| AT-052 | UC19 | J | A project whose `.div/setup.json` allows PHP functions. | Open a template; answer the trust question. | Asked once. The answer holds for that setup and is asked again after the setup changes. | proposed |

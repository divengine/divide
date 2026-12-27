# Test Plan

## 1. Objectives

- Keep the UI-independent core (languages, runners, search) correct with
  fast unit tests.
- Check every feature end to end through the real UI, headless, with
  Textual's pilot: keys pressed, windows and dialogs inspected.
- Check against the real external tools (Div, PHP, Xdebug, language
  servers) when they are available. Those tests are skipped when they are
  not.
- Protect the cross-cutting rules: ASCII/CP437 glyphs only, and the old
  Borland colours unchanged (golden values).

## 2. Test types and tools

| Type | Tool | Scope |
|---|---|---|
| Unit | pytest | lexer, dialect, diagnostics, completion, outline, Div JSON, search, fuzzy matching, themes, help parsing, DBGp parsing |
| Integration (system tools) | pytest + subprocesses | render and resolve through `bridge.php` and Div; `php -l`; scripts; `php -S`; Xdebug; LSP (a fake server and real ones); git on real repositories made by the test; `gh` and `tea` as fake programs that record what they were asked; Composer |
| UI / system | pytest-asyncio + Textual `run_test` / `Pilot` | each window, dialog and command, driven by keys and mouse |
| Acceptance | pytest + Pilot; tui-test in a real terminal (Linux) | complete user journeys and the real program in a terminal, in `acceptance/`, apart from this suite: see [acceptance-testing.md](acceptance-testing.md) and the [catalogue](acceptance-catalogue.md) |
| Visual | `tools/wiki_shots.py`, `tools/screencast.py` | screenshots and GIFs of the manual from the running app, reviewed by eye |
| Packaging | pytest | the version manifest, the Homebrew and Scoop manifests; the winget and MSIX manifests are generated and tested too, but those channels are deferred (the release sends nothing to winget or the Microsoft Store unless their secrets or variables are set) |

`asyncio_mode = "auto"`. Tests that need Div read it from `DIVIDE_DIV_PHP`
(a `vendor/autoload.php` or `div.php`), and those that need Xdebug use
`DIVIDE_SHOT_XDEBUG` or a configured path. Without them, those tests are
skipped.

## 3. Test suites

At 6568f9b: 873 tests in 70 files (`pytest --collect-only`).

| File | Area |
|---|---|
| `test_lexer.py` | Div lexer: every construct, dialects, keyed blocks, nesting |
| `test_diagnostics.py` | static checks of templates, inputs that change from one render to the next and their look-alikes, Messages window, Alt+F8 |
| `test_complete.py`, `test_completion_ui.py` | completion logic and the popup |
| `test_divjson.py`, `test_jsontree.py` | Div JSON and the tree editor |
| `test_render.py` | render, includes, data files through Div |
| `test_contract.py` | TurboFrame's interaction contract on the desktop (`turboframe.ui.contract`), at 80x24 and 120x34, in English and Spanish: every command reachable from the keyboard, no hotkey twice, no control only the mouse reaches, the focus visible, and no window lost after a resize |
| `test_data_files.py` | the data file chosen for a template (Run > Data file) kept in `.div/data-files.json`: project paths only, read back when the project opens again, Default back to Div's convention, renames followed, a file of another shape never overwritten; the Default button's hotkey free and its label fitting in every language; `.div`, the file and the temporary writes never leading outside the project through a symbolic link |
| `test_data_providers.py`, `test_data_providers_ui.py` | template data providers: a project's PHP script that prints a template's data, run only when asked and trusted (a witness file shows that nothing else runs it), its snapshot, a changed script shown before it runs again, a template with no valid snapshot never rendered with another file; Run > Refresh template data and Run > Template data provider |
| `test_dialector.py` | the dialect assistant and translation, by Div |
| `test_help.py` | books, topics, links, the help window |
| `test_helpsearch.py` | help full-text search: sections, ranking, stems and prefixes, stale index rebuilt, the shipped index current, the dialog and Ctrl+F1 |
| `test_books_languages.py` | books in the interface's language on an example book (`tests/books`): the translation chosen, pages not translated from the original, links, contents, a search index per language, `tools/sync_book.py --language` |
| `test_php.py` | PHP highlighting, `php -l` (one out of time is killed and reaped), outline |
| `test_lsp.py` (+ `fake_lsp_server.py`) | a language server in divide's editor: diagnostics, completion, hover box, definition, signature; the PHP open tags a hover drops; the `.phar` command (the session itself: TurboFrame's tests) |
| `test_run.py`, `test_progress.py` | running scripts, the debugger's windows (the call stack before a session says so), the progress box |
| `test_trace.py` | the render trace |
| `test_web.py` | the web server and per-request debugging |
| `test_outline.py` | outline of PHP and templates, following edits |
| `test_explorer.py` | project window: file operations, clicks, local menu, tiling beside it |
| `test_search.py` | Find (it wraps around), Replace and Search again in divide's editor (the search itself: TurboFrame's tests) |
| `test_history.py` | File > Open, input line histories |
| `test_palette.py` | Go to file and the command palette on divide's menus and files (the matching itself: TurboFrame's tests) |
| `test_findfiles.py` | Find in files from divide: its results along the bottom, a bound reached said (the search itself: TurboFrame's tests) |
| `test_themes.py` | palettes, roles, 16-colour snapping, Borland golden values |
| `test_scrollbars.py` | frame scroll bars |
| `test_shadow.py` | a menu casts its shadow in divide (the shadow itself: TurboFrame's tests) |
| `test_glyphs.py` | only ASCII and CP437 in divide's own strings |
| `test_filetypes.py` | the other file types: detection by name and extension, every grammar loads, every capture has a colour, INI and CSV tokens, each sample file coloured in the editor |
| `test_i18n.py` | catalogues complete and current, placeholders and hotkey marks kept, translations single-width (TurboFrame's catalogue check), menu and dialog hotkeys unique in each language (the dialogs in a process started in Spanish), language choice, no local `_` hiding gettext |
| `test_app.py` | the application shell, commands, layout; saving (a file changed on disk asks; `\r\n` and `\n` files keep their newlines while the editor holds `\n` text) |
| `test_welcome.py` | the command line (a folder only when given), the Welcome window and its recent lists, File > Open folder and Close folder, unsaved changes asked about, a file with no folder |
| `test_wheel.py` | the mouse wheel on the Turbo Vision lists |
| `test_alt_keys.py` | Alt+letter opens its menu in every language |
| `test_selection.py` | a selected block drawn over the syntax colours |
| `test_reveal.py` | a jump centres its line and scrolls sideways only as needed; the project window's bar on the revealed file |
| `test_members.py`, `test_members_reload_overlap.py` | the project window unfolds a file into its members; a folder read again while Ctrl+R is still reloading it keeps what the reload unfolds, and a folder that really changed is still reloaded (#16), synchronised on events, with no fixed waits |
| `test_git.py`, `test_git_ui.py` | a cancelled or timed-out git ends its process group (the git service itself, `turboframe.git`, is tested in TurboFrame) and the Git menu's windows: stage, commit, branches, merge, stash, discard, history, blame, pull and push |
| `test_diffview.py` | TurboFrame's diff viewer with divide's editor colours (the viewer itself is tested in TurboFrame) |
| `test_forge.py`, `test_forge_ui.py` | GitHub and Gitea through fake `gh` and `tea`; the pull requests and issues window |
| `test_composer.py` | Tools > Composer packages and its assistants |
| `test_setup.py`, `test_divsetup.py` | the Div setup (layers, problems, trust, what the bridge gets) and Options > Div setup |
| `test_fswatch.py` | changes made outside divide, through the system's notifications (watchdog): the project window that follows them (the watcher itself: TurboFrame's tests) |
| `test_messagebox.py` | MessageBox ends on its own buttons' commands (OK, Cancel, Yes, No, and its own such as the replace prompt's All), through `valid()` |
| `test_mcp.py`, `test_mcp_http.py` | divide's MCP server: the tools and stdio through the official Python SDK's client (a render takes the data file chosen in divide unless the request names one or gives data), and the Streamable HTTP transport, its guards and its life (with the TypeScript SDK's client when `MCP_TS_SDK` is set) |
| `test_flow.py` | Runner Flows run through the real Runner (`examples/runner`): pause and resume across processes, modules, contexts and errors; the run's trace and each resume's beside the checkpoint, the context before each Step rebuilt from them, a new run replacing the resume traces; Ctrl+F9 in a run's Output runs its Flow again (#379); the output folder looked at before and after a run, its changes in the Output and in Shift+F5's diff window, a folder outside the project refused; a run compared with the approved output, its differences window, accepting it after a yes (not after a no) and a second run that matches; Run > Generate twice and compare in bubblewrap: no output folder or a missing one refused, two runs that differ (a window shows how) and two that match, a Flow that writes outside its output folder failing there, nothing written in the project nor saved |
| `test_sandbox.py` | bubblewrap for generating twice (F3b, #24): its arguments (the project read-only, paths under `/tmp` seen again, the output folder bound last, no network), detected and never assumed (not Linux, no `bwrap`, a `bwrap` that cannot run), and a real run in it: only the bound output folder and a private `/tmp` are writable, no network, and a stopped run leaves no PHP; skipped without bubblewrap unless `DIVIDE_REQUIRE_SANDBOX` is set (the Linux CI jobs) |
| `test_schemas.py` | a JSON file against its JSON Schema: the schema of its pattern in `.div/schemas.json` (`*` within a folder, `**/`), its own `$schema` first, a URL `$schema` left to the pattern, none outside the project; each problem on its value's line, with its path; a local `$ref` read, a URL never fetched, a schema outside the project, missing, not valid, and bad JSON said, not crashed; `.div/schemas.json`'s own problems; the example generator's model; the editor's marks and Messages, checked again when the schema is saved |
| `test_schema_completion.py` | a JSON file completed from its JSON Schema: the place of the cursor in text being typed (a key or a value, its path, the keys before and after it, a broken string); the keys not written yet, through `items` and `$ref`, with type and *required*, only inside a string unless asked; `enum`, `const` (anyOf, a `$ref` to another file), `prefixItems`, `patternProperties`, booleans and `null`; what is inserted, with or without the closing quote; no list for a file with no schema, for `.div/schemas.json` and outside the project, a file's own `$schema` while the text is broken, a URL `$ref` never fetched; the editor's list as typed, accepted with Enter and Tab |
| `test_outputs.py` | what a run changed in an output folder: the folder inside the project (not through a link, not the project, not `.div`), `.div/outputs.json`, added, changed and deleted files as Git's diff, binary and large files by their hash, the file limit, links not followed and FIFOs not opened; the approved folder (inside the project, apart from the output folder, `.div/outputs.json`'s `approved`), the output against it, accepting it (a first approval, a folder on one side and a file on the other), and nothing accepted when a folder changed since, past the file limit, for a link or through one |
| `test_flowmodel.py` | the Flow window: a Flow's structure from its YAML, edits that change only what they must, Runner's compiler as the validator |
| `test_flowedit.py`, `test_flowboard.py` | the Flow Designer: its structural edits of the YAML, and the board's layout and keyboard |
| `test_flow_functions.py`, `test_flow_functions_ui.py`, `test_flow_functions_narrow.py` | Runner Modules and Functions (`.div/runner.json`, made from templates), the Functions window and the Step dialog's Function... button; the window's narrow layout from its own width once filled, with no Resize (#33) |
| `test_functest.py`, `test_functest_ui.py` | Test Function: one Function called with a JSON context in its own PHP process, with its real dependencies, and Debug; from T on a Step and the Functions window; a run's saved context as the input (Runner's own keys left out, a paused run's Step said, a bad file refused, the file only read); the context before a Step from a run's trace (its Steps listed, the Function under test chosen, markers, a Flow Simulation's or a truncated trace said, another protocol or version refused) |
| `test_simulate.py`, `test_simulate_ui.py` | Flow Simulation: Runner's own simulation with test doubles (no Function code runs), its trace and playback, the Simulate Flow dialog and the Simulation window |
| `test_funcscan.py` | what a Function asks its context for, read from its file without running it (the doubles the Mock Simulation dialog fills in) |
| `test_funcsim.py`, `test_funcsim_output_count.py` | Function Mock Simulation: one Function's real PHP run in its own process with its declared dependencies doubled (not a sandbox), scenarios refused before anything runs, limits, the opt-in; the progress box's Output row |
| `test_render_capture.py` | the renders a Function test made: the harness's markers unwrapped, what the helper returns read, Div's sub-engines left out, the report; the helper on a file, a name without `.tpl`, text and a data file; render:php_class captured under Xdebug with the data `template_data()` gives (the provider's) and traced to the class the Step wrote; Renders from the dialog to the trace window |
| `test_functrace.py` | the Mock Simulation's PHP line trace: divide's Xdebug client stepping through the Function with no person at it, the trace document and its playback |
| `test_funcsim_ui.py`, `test_funcsim_playback_text.py` | the Mock Simulation dialog and playback window from the keyboard; the playback's text written from the trace when the window is made, before its first refresh (#33) |
| `test_generator_example.py` | `examples/generator`, a generator developed in divide, run through the real Runner and Div |
| `test_web_mode.py` | `divide --web` hands the command line to TurboFrame's web mode before divide reads its own options (the browser scenarios are in `acceptance/web`) |
| `test_exit_settles_workers.py` | divide's loop closes even when a process was being started as it closed (#30), each case in a Python of its own so a hang fails the test |
| `test_packaging.py` | the release's manifests |
| `test_waiting.py` | the shared waits of the UI tests (`tests/waiting.py`): their bounds, what a wait that runs out says, the evidence it keeps |
| `test_command_ids.py` | every command of divide and TurboFrame has a number of its own (two would run each other); message boxes' names for Yes, No and OK are aliases, not commands (#382) |
| `test_tf_coupling.py` | divide on TurboFrame's public API: no private name imported, no `import *`, and the private members divide's subclasses still use are exactly the known ones ([architecture, 6.1](software-architecture.md#61-turboframes-public-api)) |
| `test_ci_policy.py` | the CI policy (`.github/scripts/ci_policy.py`): a pull request's whole diff classified (documentation only, or code at any doubt, renames by both paths, git's file modes), the `ci-ok` gate, the documentation checks, the workflows' own invariants (the matrix, the wheel job, the release's builds for pull requests; #44), and what `.github/scripts/check_wheel.py` requires of an installed wheel |

## 4. Environment and execution

UI tests start a full application each. On small machines, run **one file
at a time**, at low priority and with a timeout, and never the whole suite at
once:

```sh
nice -n 10 timeout 300 .venv/bin/python -m pytest -q tests/test_palette.py
```

Some UI tests wait for screens. Under heavy memory pressure they may time out
(`WaitForScreenTimeout`) and pass when run alone. Treat such a failure as
environmental only after it passes on a rerun with free memory.

The tests isolate the configuration and the caches with TurboFrame's public
test helpers (`pytest_plugins = ["turboframe.testing"]` in `tests/conftest.py`):
its `isolated_config` points `XDG_CONFIG_HOME`, `XDG_CACHE_HOME` and, on
Windows, `APPDATA` and `LOCALAPPDATA` at temporary folders, and divide's
`own_config` writes there a configuration with no language server. So the tests
never touch the user's settings, histories or recent lists. That folder must not
be inside a project made by the test: divide writes the recent folders at start,
and searches would find them. Likewise the user's Div setup (`DIV_HOME`) is kept
out. A test file that needs other settings writes them in that folder
(`test_run.py`, `test_web.py`) or points `XDG_CONFIG_HOME` elsewhere itself.

**Waits.** A UI test waits for what the app does with `tests/waiting.py`, on
TurboFrame's `wait_for` and `dialog_ready`: `until` looks first, `wait` gives the
app one turn before its first look. A wait is a bound, not a pause. The old
loops counted pauses of 0.05 s ("tries"), which last longer than that on a busy
machine, so the deadline in wall-clock seconds is `tries * 0.05 * SLACK`
(`SLACK = 2`): no wait is shorter than it used to be. A wait that runs out says
what it waited for and the app's state (screens, dialog, focus, windows,
workers, divide's child processes). With `DIVIDE_TEST_EVIDENCE` set, the screen
is saved there as SVG and text.

**Time limit.** Every test under `tests/` has 120 seconds
(`TEST_TIMEOUT` in `tests/conftest.py`, pytest-timeout): four times the
slowest test seen on CI (about 30 s, Composer on Windows). A test that hangs
fails with its tracebacks instead of holding the run. A test that needs longer
says so with its own `@pytest.mark.timeout`.

**Continuous integration.** `.github/workflows/tests.yml` runs on every push
to `main` and every pull request (#44). A pull request whose whole diff is
ordinary files under `docs/` gets the documentation checks (links, anchors,
UTF-8, code fences; offline) and not the test matrix. Every other change, and
every push to `main`, runs the whole suite on Ubuntu and Windows, each with
Python 3.11 and 3.12 (macOS only by hand, `macos.yml`), with PHP 8.3, Composer,
Xdebug and Div installed in the shop example, after `divide --version` and
`divide --help`. Each test is named (`-v`). A test running past 60 s has
every thread's traceback dumped (`faulthandler_timeout=60`), and one that reaches
120 s fails with them (pytest-timeout): on Linux the run goes on, on Windows it
stops there (#30). The run lists the 25 slowest tests (`--durations=25`), the
evidence for that bound. When the job fails, the screens of the waits that ran
out are kept as the `test-evidence-*` artifact (#47).
Two more jobs, on Linux only and under the same rule, run the
[acceptance tests](acceptance-testing.md): `acceptance` (the user journeys,
`acceptance/journeys`) and `terminal` (divide in a real terminal,
`acceptance/terminal`). Two more, on Linux and Windows, run divide in a browser
(`acceptance/web`, Playwright and Chromium): `web` starts it with the installed
`divide` command (`divide.exe` on Windows), and `binary` with the packaged
executable. None of these folders is in `testpaths`, so no test runs twice.
`package` builds the sdist and the wheel, installs the wheel in a clean
environment and runs it from outside the checkout; `.github/scripts/check_wheel.py`
checks that every package-data file of `pyproject.toml` (the PHP helpers, the
help books and their search indexes, the compiled catalogues) is installed and
that the metadata is right (license expression, README, Python versions, links).
`ci-ok` always runs and passes only on the explicit success of every job that
applies, on a head that contains its base. It is the check `main` requires. A
release is built only from a commit whose tests passed.

## 5. Entry and exit criteria

- **Entry:** the change builds (imports) and its own test file passes.
- **Exit for a commit:** the new or changed behaviour has tests; the test
  files of the touched areas pass; and tests and commits run as separate
  steps.
- **Exit for a UI change in the manual:** the owner has reviewed the UI,
  then screenshots are regenerated and the wiki is updated.

## 6. Defect handling

A defect in divide gets a test that reproduces it, then the fix. A defect in
Div is reported upstream with a minimal template, and divide does not patch
Div.

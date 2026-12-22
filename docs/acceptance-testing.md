# Acceptance and End-to-End Testing

**Status: under review.** The four first scenarios and their CI jobs (Linux only) are in place for
review: see [section 8](#8-ci-integration). The scenarios are in the
[acceptance test catalogue](acceptance-catalogue.md).

**Scope: Linux.** Both layers run on Linux only. Cross-platform behaviour stays covered by the
unit and integration matrix (Linux and Windows; macOS only by hand, see
[deployment](deployment.md)), and the browser scenarios (`acceptance/web`, the `web` and `binary`
jobs) run on Linux and Windows. Real-terminal and journey tests on Windows are not planned at this
stage.

## 1. Purpose

The [test plan](test-plan.md)'s suite checks divide feature by feature: units, integration with
the real tools, and each window and dialog with Textual's Pilot. Many of those tests reach their
state through divide's own methods (`app.run_command`, settings written before the app starts),
and none starts divide as a user does. Acceptance tests answer a different question: **can a
developer do the job, from the keyboard, start to finish, and does divide end cleanly?**

They add to the suite, and do not replace it:
- the existing tests stay, unchanged;
- an acceptance test checks a whole journey, and leaves the details of each feature to the tests
  that already have them;
- no testing DSL is introduced. The tests are pytest functions, with plain fixtures and helpers.

## 2. Two layers

| | User journeys (J) | Real terminal (T) |
|---|---|---|
| Runs | divide inside the test's process, with Textual's Pilot (`app.run_test`) | the installed `divide` (or a packaged binary) in a pseudo-terminal, with [tui-test](https://github.com/microsoft/tui-test) |
| Input | Pilot's keys | the byte sequences a terminal sends (`ESC x`, `ESC [1;5F`...) |
| Observes | the screen as Textual draws it (`screen()`: the compositor's lines), files, processes | the screen a terminal emulator shows, the exit code, files, processes, HTTP |
| Covers | complete workflows: generator runs, simulations, debugging, Git... | process start (entry point, arguments, environment), keyboard decoding, terminal rendering, resizing, shutdown and child processes |
| Does not cover | the entry point, the terminal driver, key decoding, real shutdown | detailed workflow checks: each is a short smoke test of a journey that J checks fully |
| Cost (PoC, Linux) | 1.6 to 8 s per journey | 2.9 to 4.8 s per test, the process checks included |

A journey's rule is **no internal shortcuts**:
- It gets to a state only through keys and the command line.
- It reads only what a user can see, or the effects outside divide: files, processes, a server's
  answers.
- Files that a precondition needs are written before divide starts, as a developer's project is
  already on disk.

## 3. Tool for the real terminal

### Evaluated: Microsoft tui-test

Facts checked on 2026-11-29 (sources: the repository, its CI workflow, PyPI and npm):

- **There are two different tools under this name.**
  - **0.0.x** (2024 to 2026-04): a Node test runner in the style of Playwright, on node-pty and xterm.js.
  - **0.1.x** (0.1.0 on 2026-10-03, 0.1.1 on 2026-10-23): a rewrite with a native Rust engine and bindings for Rust, **Python**, JavaScript and Go.
- **The Python binding** is `pip install tui-test`, at 0.1.1, for Python 3.8 or newer.
  - Its wheels carry the engine for manylinux 2.28 (x86_64, aarch64), musllinux, macOS (x86_64, arm64) and Windows x64. It needs no Node.
  - The API is asyncio only, and there is no pytest plugin: divide writes its own fixture.
- **What it is built on:**
  - the pseudo-terminal is `portable-pty`;
  - on Windows it ships Microsoft's ConPTY (`conpty.dll`, `OpenConsole.exe`);
  - the default emulator is alacritty's.
- **What its API offers:**
  - locators (`get_by_text(...).expect()`) that wait up to a deadline;
  - `press`, `type` and `write`;
  - `wait_exit` and the process's exit code;
  - screenshots in SVG or PNG;
  - a trace kept on failure.
- **Its own CI** runs the Python binding on `ubuntu-24.04`, `macos-latest` and `windows-2022` (not `windows-latest`), with Python 3.11, plus 3.8 and 3.14 on Ubuntu.
- **Risks:**
  - 0.1 is a young rewrite, maintained almost entirely by one person;
  - few projects use it from Python;
  - five issues are open (one about flaky readiness detection in its own tests under load).

### Proof of concept on Linux, measured

- **Same journey with both tools:** open, type, save and exit ran through tui-test 0.1.1 and through pexpect 4.9 + pyte 0.8.2.
  - Both worked.
  - One run took 1.7 to 2.7 s with tui-test and 2.4 to 3.2 s with pexpect + pyte.
- **The PoC's tests are stable:**
  - RT-001 and RT-002 passed 8 out of 8 times each (5 runs before the in-test process check was added, 3 after);
  - the journeys AT-001 and AT-010 passed 5 out of 5 times each.

What tui-test does that matters here:
- **Alt keys.** `press("Alt+x")` sends the right bytes (`ESC x`), but divide received Esc, then `x`. Sending the sequence in one `write("\x1bx")` works, so the terminal fixture sends Alt keys that way.
- **Unknown key names.** A key name it does not know (`ctrl+end` instead of `Ctrl+End`) is ignored without an error.
- **Exit code.** The program's exit code is in `(await tt.state()).exited`. `get_exit_code()` is for a shell command's exit code.

### pexpect + pyte

- It works on Linux and macOS.
- On Windows, pexpect has no pseudo-terminal: `PopenSpawn` runs the program without a terminal, which is not a test of divide in a terminal. Windows would need `pywinpty` (ConPTY) as a second backend, with its own code.
- pyte's last release is from 2023.

### Decision

- **tui-test 0.1.1 is the real-terminal tool, for Linux.** It is pinned exactly in `acceptance/requirements.txt`.
- **It stays replaceable.** The scenarios reach it only through the `terminal` fixture and `acceptance/support/terminal.py`, so another tool (pexpect + pyte, for one) can take its place without touching them.
- **macOS and Windows** were not evaluated further: the layers run on Linux only (see the scope above).

## 4. Repository organization

```
acceptance/
  conftest.py                 fixtures: box, generator_project, evidence, checkpoint, no_process_left, terminal
  requirements.txt            the acceptance tools, pinned (tui-test, psutil)
  support/
    isolation.py              a project copy and settings of the test's own; the process mark
    processes.py              the test's processes, found by that mark (psutil)
    pilot.py                  screen() and until() for journeys
    terminal.py               starting divide in a real terminal; Alt keys; exit code
    generated.py              the independent check of examples/generator's artifacts
    checkpoints.py            a scenario's screens at its checkpoints, kept whatever the outcome
  journeys/                   layer J: test_at_<id>_<what>.py, plus the support checks
  terminal/                   layer T: test_rt_<id>_<what>.py
docs/acceptance-catalogue.md  the scenarios, with IDs, use cases and status
docs/acceptance-testing.md    this document
```

- A test file is named after its catalogue ID, and its docstring repeats the scenario's preconditions, actions and expected results. A test and its scenario are changed together.
- `pyproject.toml` keeps `testpaths = ["tests"]`, so `pytest` alone still runs only the existing suite. `acceptance/` runs only when it is named on the command line. No test runs in two jobs.
- `acceptance/journeys/test_support_checks.py` checks the checks:
  - the process check finds a survivor of its own test, and nothing of another's;
  - the artifact check reports each kind of broken class, README and manifest.

## 5. Running them

After the usual setup (`pip install -e ".[dev]"`, and `composer install --working-dir examples/generator` for the generator scenarios):

```sh
pip install -r acceptance/requirements.txt
python -m pytest acceptance/journeys        # layer J
python -m pytest acceptance/terminal        # layer T (the installed divide)
python -m playwright install chromium       # once, for the browser scenarios
python -m pytest acceptance/web             # divide served to a browser (the installed divide)
python -m pytest acceptance/journeys/test_at_010_run_the_generator.py   # one scenario
```

- **Small machines.** One file per process, as with the rest of the suite (see the test plan).
- **Keeping the evidence.** Set `DIVIDE_ACCEPTANCE_ARTIFACTS=<folder>` to keep the evidence of failures, and `DIVIDE_ACCEPTANCE_CHECKPOINTS=<folder>` to keep every scenario's checkpoints.
- **Testing a packaged binary.** Set `DIVIDE_ACCEPTANCE_COMMAND=<path>` to run layer T against that binary instead of the installed entry point (see [section 9](#9-packaged-binary-smoke-tests)).

## 6. Fixtures and isolation

- **`box`** gives each test a project folder and a home of its own:
  - `XDG_CONFIG_HOME` and `DIV_HOME` point inside the test's temporary folder, outside the project. divide writes the recent folders at start, so they must stay out of the project's searches.
  - Trust is never inherited from the developer's machine. A scenario that needs a trust decision makes it through the UI.
- **The process mark.** `box` also gives the test a unique value, `DIVIDE_ACCEPTANCE_RUN`, in the environment of everything it starts. Children inherit the environment, so `support/processes.py` finds every process of the test with psutil, without asking divide what it started.
- **`generator_project`** copies `examples/generator` without `build/` or divide's run state, and links its installed `vendor/`. Where links are not allowed (Windows), it copies `vendor/`. Without PHP or the packages, the test is skipped.
- **`no_process_left`** kills and reports any marked process still alive after the test. Ask for it before `terminal`: fixtures end in reverse order.
  - On Linux, divide's children die with it (`PR_SET_PDEATHSIG`), and closing a pseudo-terminal ends what is attached to it.
  - That is why the terminal tests also check, inside the test, right after `wait_exit` and before the terminal closes, that nothing is left.

## 7. Synchronization, timeouts and diagnostics

**Waits are conditions with a deadline, never fixed sleeps.**
- `until(pilot, condition, what)` polls between Pilot pauses.
- tui-test's locators wait for their text.
- Processes are polled until none is left.

The proof of concept met three traps that this rule makes visible:
- **Text shown is not the same as ready.**
  - The Web server dialog is drawn before its field is selected (the selection comes after the first refresh), so keys sent as soon as it shows are inserted before the default address instead of replacing it.
  - The test empties the field explicitly, the way a user does after seeing it.
- **Look for text only the target shows.**
  - "Initial context" is also in Runner's log in the Output window, so a wait for the Run Flow dialog on that text passed with no dialog open.
  - The test waits for the dialog's own label.
- **A transient is not a signal.**
  - The progress box closes on its own after a few seconds.
  - A run is over when its effect is there: `build/report.json` rewritten, and the box gone.

**Deadlines.**

| Level | Default | Where |
|---|---|---|
| A wait | 20 s; 60 s for a generator run | `until()` / `until_on_screen()` |
| A tui-test wait | 5 s for text; 15 s for exit | tui-test's own defaults; `wait_exit(timeout=15_000)` |
| A test | 300 s, then every thread's traceback is dumped | `-o faulthandler_timeout=300`, as in the suite |
| A CI job | 20 minutes | `timeout-minutes` |

**On a failure** the test keeps evidence in its `evidence/` folder:
- the screen as text;
- for layer T, an SVG screenshot and tui-test's trace;
- `processes.txt`, for each process left behind: pid, parent, state, start time, folder and command line. It is written before the processes are killed.

A failure can be found after the scenario's body has passed. The usual case is processes still running when `no_process_left` ends, found in a fixture's teardown. That failure keeps its evidence too:
- `evidence` is the first acceptance fixture to start (`box` asks for it) and the last to end, so the other fixtures have written their evidence before it decides.
- The terminal fixture always writes the screen, because a later fixture may still fail the test.
- `no_process_left` marks the test failed before it kills anything.

With `DIVIDE_ACCEPTANCE_ARTIFACTS` set, the folder of a failed test is copied to `<folder>/<test id>/`, which CI uploads as an artifact. A passing test keeps nothing.

**At its checkpoints** a scenario keeps its screen whether it passes or fails, so a passing run has evidence of what it did, not only of what failed. A checkpoint is a moment that the scenario's own checks have just confirmed (a dialog open, a file saved, a run done); it records the screen as it is and waits for nothing:
- `checkpoint.pilot(app, name, caption)` in a journey, `await checkpoint.terminal(terminal, name, caption)` in layer T;
- each is kept as `NN-name.svg` (the screen as a terminal shows it) and `NN-name.txt` (its text), and `checkpoints.json` lists them in order with their captions;
- with `DIVIDE_ACCEPTANCE_CHECKPOINTS` set, a test's checkpoints are copied to `<folder>/<test id>/`, passed or failed. A failed test's evidence also holds the checkpoints it reached, which show how far it got.

| Scenario | Checkpoints |
|---|---|
| AT-001 | `opened`, `saved`, `reopened` |
| AT-010 | `flow-opened`, `first-run-done`, `second-run-done` |
| RT-001 | `started`, `saved` |
| RT-002 | `web-server-dialog`, `serving` |
| AT-019 | `trust-question`, `rendered` |
| AT-020 | `refused-twice` |
| AT-021 | `failure-exit`, `failure-json`, `failure-timeout` |
| AT-022 | `nothing-ran` |
| AT-023 | `stale`, `changes-shown`, `valid-again` |
| RT-005 | `refreshing`, `stopped` |
| RT-006 | `serving` |

`test_support_checks.py` runs a scenario in a pytest of its own to prove this. The scenario passes but leaves a process running. The test checks three things:
- the run fails in the teardown;
- `processes.txt`, with that process's pid and command line, is in `DIVIDE_ACCEPTANCE_ARTIFACTS`;
- the process was killed.

## 8. CI integration

In this pull request, for review: `.github/workflows/tests.yml`, `.github/scripts/ci_policy.py` and
`tests/test_ci_policy.py`.

The jobs beside `tests`:

| Job | Runs on | Runs |
|---|---|---|
| `acceptance` | ubuntu-latest, Python 3.12, PHP 8.3 and Composer (the generator's `vendor/`) | `pytest acceptance/journeys` |
| `terminal` | ubuntu-latest, Python 3.12, PHP 8.3 | `pytest acceptance/terminal` |
| `web` | ubuntu-latest and windows-latest, Python 3.12, Chromium | `pytest acceptance/web` with the installed `divide` (`divide.exe` on Windows) |
| `binary` | ubuntu-latest and windows-latest, Python 3.12, Chromium | the executable built from `packaging/divide.spec`, then `pytest acceptance/web` with `DIVIDE_ACCEPTANCE_COMMAND` naming it |

- **The unit and integration matrix** (`tests`: Linux 3.11 and 3.12, Windows) is unchanged; macOS, not supported for now, has it in `macos.yml`, run only by hand and required by nothing ([deployment](deployment.md#supported-platforms)).
- **Documentation-only policy.** Both jobs have `needs: changes` and `if: needs.changes.outputs.docs_only != 'true'`, as `tests` has, so the policy is unchanged.
  - A pull request that touches only `docs/` gets the documentation checks and none of the three.
  - Every other change, and every push to `main`, gets all three.
- **No double run.**
  - `tests` runs `pytest` with `testpaths = ["tests"]` and names no folder.
  - Each acceptance job names its own folder.
  - No test runs in two jobs. A test in `test_ci_policy.py` keeps it that way.
- **Nothing skips in CI.** `DIVIDE_ACCEPTANCE_STRICT=1` turns a missing precondition (PHP, the generator's `vendor/`, tui-test) into a failure instead of a skip, so a scenario never passes by not running. Locally, without it, such a scenario is skipped.
- **Evidence.** Each job sets `DIVIDE_ACCEPTANCE_ARTIFACTS`, and on failure uploads that folder (`actions/upload-artifact`): the failure diagnostics. It also sets `DIVIDE_ACCEPTANCE_CHECKPOINTS` and always uploads that folder as an artifact of its own (`acceptance-checkpoints`, `terminal-checkpoints`): the screens of every scenario, the successful execution's evidence. An evidence set in divengine/qa-evidence can take its screens from there.
- **`ci-ok`:**
  - it needs `[changes, docs, tests, acceptance, terminal, release-note]`;
  - `ci_policy.py gate` checks the three tested jobs (`TESTED_JOBS`) alike: each may be skipped only on a documentation-only pull request, and must succeed otherwise;
  - a failure, a cancellation or a missing job fails `ci-ok`;
  - the ruleset keeps requiring `ci-ok` alone, so nothing changes on GitHub's side.
- **`test_ci_policy.py` covers:**
  - the gate's cases for each tested job (failure, cancelled, skipped, missing; on a pull request and on `main`; on a documentation-only pull request);
  - the workflow's invariants: `ci-ok`'s `needs`, the documentation-only condition on each tested job, Linux only for the acceptance jobs, one folder each, strict mode, and `testpaths`.

## 9. Packaged-binary smoke tests

- **What the release does now.** `release.yml` builds divide with PyInstaller (and an AppImage, MSI and MSIX), and runs only `--version` on the result.
- **Proposed smoke step.** After each build, and before the `release` job publishes anything, run `pytest acceptance/terminal` with `DIVIDE_ACCEPTANCE_COMMAND` pointing at the built binary. These are the same tests, with no copy.
  - This proves that the packaged program starts in a real terminal, draws its screen, takes keys, saves and exits cleanly without leaving processes.
  - It catches what `--version` cannot: a missing data file in the bundle (themes, help books, grammars, locales), a terminal driver that fails, a native library that does not load.
- **Proposed release gate.** `release` would then need both the build and its smoke test.
- **Timing.** This is a later phase, after the CI jobs, on Linux like them. No release or tag is part of this proposal.

## 10. What the proof of concept found about divide

These findings come from the tests. They are recorded in the backlog and are not part of this
change:
- **Re-running a Flow.** After a Flow run, the Output window has the focus, and Ctrl+F9 there does not run the Flow again: the developer must first go back to the Flow's window (Alt+1). Whether Ctrl+F9 in a run's Output should re-run its Flow is a product decision.
- **The Web server dialog's check box.** "Open in the browser" (`~O~`) cannot be reached with Alt+O while the address field has the focus.
  - With Pilot, Alt+O does nothing.
  - In a real terminal, the field receives `^o`.
- **Dialog fields and early keys.** A dialog's field is selected only after the first refresh, so keys that arrive right after the dialog shows (a fast typist, a paste) are inserted before the default instead of replacing it.

## 11. Next

- **Integrate first.** The four scenarios (AT-001, AT-010, RT-001, RT-002) and their two jobs come first, before the catalogue grows.
- **Then extend the catalogue.** The candidates are AT-002, AT-011, AT-013, AT-016 (after H1a), RT-003 and RT-004.

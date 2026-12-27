# Deployment and Configuration

## 1. Requirements

| Component | Needed for | Notes |
|---|---|---|
| Python 3.11+ | divide from a checkout | developed on 3.14; the standalone binaries bring their own |
| textual 8.2, textual-vision 0.0.1, TurboFrame (a release tag of divengine/turboframe, v0.8.2), tree-sitter, tree-sitter-php, pygls 2, watchdog 6+, jsonschema 4.18+ | divide itself | installed by pip from `pyproject.toml` (TurboFrame from its Git tag); watchdog brings the system's file notifications (the project window follows outside changes); the standalone binaries include it |
| A terminal with 16+ colours | display | truecolour preferred; any font with CP437 box characters |
| PHP 8 CLI | render, checks of PHP, scripts, web server | `php` on `PATH` |
| Div 6.x | render, include resolution, dialects, trace, translate | a Composer `vendor/autoload.php` in the project, or a `div.php`; Options > Div engine |
| Xdebug 3 | debugger, debugging web requests, the Mock Simulation's line trace, Test Function's Renders | a `xdebug.so` path in Options > Xdebug if it is not loaded by PHP; without it a Mock Simulation can run without the line trace |
| phpactor or intelephense | PHP completion, hover, definitions | optional; Options > Language servers |
| git | the Git menu, the project window's marks, the editor's margin; Go to file and Find in files respect `.gitignore` | optional; without it, no Git menu and a folder walk |
| gh, tea | Git > Pull requests and issues (GitHub; Gitea, Forgejo, Codeberg) | optional; signed in with `gh auth login` / `tea login add` |
| Runner 0.2+ (0.3+ to simulate a Flow) | Ctrl+F9 on a Runner Flow, Test Function; Flow Simulation (Shift+F9) needs 0.3.0 or newer | optional; `composer require divengine/runner` in the project (`vendor/divengine/runner/bin/run.php`) |
| PHP 8 | template data providers (Run > Refresh template data) | a project's own PHP script, run only when asked and trusted: not a sandbox |
| PHP 8.1+ | Function Mock Simulation | runs the Function's real PHP with its declared dependencies doubled: not a sandbox; Runner is not needed for it |
| bubblewrap (`bwrap`) | Run > Generate twice and compare: two runs of a Flow in a sandbox (Linux only) | optional; the distribution's package (`apt install bubblewrap`); it needs unprivileged user namespaces, or a profile that allows them for it |
| Composer | Tools > Composer packages | optional; `$DIVIDE_COMPOSER`, Options, a `composer.phar` in the project or `composer` on `PATH` |

## 2. Installation

Each release publishes divide ready to run, with Python and everything else
inside: `brew install divengine/tap/divide` (macOS, Linux), Scoop or the
`.msi` (Windows), `.deb`, `.rpm`, `.apk`, Arch packages and the AppImage
(Linux), and the binary alone (see [section 6](#6-release)).

From a checkout:

```sh
tools/install.sh            # creates .venv, installs divide editable, links ~/.local/bin/divide
tools/install.sh /usr/local/bin
```

The command is a link into the checkout's virtual environment, so `git
pull` updates it. Remove the link to uninstall. The
[Installation](https://github.com/divengine/divide/wiki/Installation) page of
the manual covers per-platform details and terminal setup (fonts, colours,
tmux).

## 3. Running

```sh
divide [folder] [files...] [--palette NAME] [--colors auto|truecolor|256|16] [--language auto|en|es]
```

- `folder`: the project. A folder is opened only when it is given (`divide .`
  for the current one), as VS Code does. Files alone open with no folder;
  with nothing, divide shows the Welcome window (start, recent folders and
  files). An argument that is a directory is the folder (the last one, if
  several); the others are files.
- `--version`: divide's version.
- `--palette`: one of the themes (`turbo-pascal`, `turbo-c`, `free-pascal`,
  `modern-dark`, `phosphor-white`, `phosphor-green`, `phosphor-green-black`,
  `phosphor-amber`, `phosphor-amber-black`). The default is the one chosen in Options > Colors.
- `--colors`: forces the colour depth. By default it is what the terminal
  reports.
- `--language`: the interface's language for this run. By default it is the
  one chosen in Options > Language, else the system's.

```sh
divide --mcp /path/to/project
```

- `--mcp`: no interface; serves divide's MCP server for the project folder
  over stdio, for an MCP client to start (the protocol on stdout, logs on
  stderr). It takes exactly one folder. Inside divide, Options > MCP server
  serves the same tools over HTTP (`http://127.0.0.1:8765/mcp` by default).
  The [MCP Server](https://github.com/divengine/divide/wiki/MCP-Server) page
  of the manual has the tools, client configurations and the trust model.

```sh
divide --web [HOST:]PORT [--res COLSxROWS|auto] [folder] [files...]
```

- `--web`: serves the same divide to a web browser on this computer, through
  TurboFrame's web mode (`127.0.0.1:8000` by default; only the computer's own
  addresses). divide prints an address with a one-time token to open; each
  browser tab is a divide of its own, up to 4. It does not go with `--mcp`.
- `--res`: the screen's size in the browser: `auto` (the default) follows the
  window, `120x40` keeps 120 columns by 40 rows.
- The [Web Mode](https://github.com/divengine/divide/wiki/Web-Mode) page of
  the manual has the keys, the tabs and the security model.

## 4. Configuration

One JSON file: `$XDG_CONFIG_HOME/divide/config.json` (by default
`~/.config/divide/config.json`). It is written by the dialogs. Editing it by
hand is possible while divide is closed.

| Key | Set by | Meaning |
|---|---|---|
| `palette` | Options > Colors | the colour theme |
| `colors` | Options > Colors | colour depth: `auto` or a forced one (applies at the next start) |
| `icons` | Options > Plain symbols / File type marks | the project tree's file marks |
| `div_engine` | Options > Div engine | the Div engine to render with |
| `xdebug` | Options > Xdebug | the Xdebug extension to load |
| `lsp`, `lsp_commands` | Options > Language servers | which server per language, and custom commands |
| `run_args` | Run > Parameters | the arguments of each script |
| `web` | Run > Web server | address, document root, router, browser |
| `flows` | Run Flow (Ctrl+F9 on a Flow) | per Flow: the initial context, the function root and the file the context is saved to |
| `mcp` | Options > MCP server | `host`, `port`, `autostart` (start with divide; off by default), `token` (require one on loopback too). The token is not here: `mcp-token`, beside this file, readable by the user alone |
| `language` | Options > Language | the interface's language: `auto` (the system's), `en`, `es` (applies at the next start) |
| `history` | every input line with `▐↓▌` | the input histories, by kind (`file`, `find`, `find-files`, `commands`...), 20 entries each |
| `recent` | opening a folder or a file | `folders` and `files` opened lately, newest first, 12 each (the Welcome window; Del forgets one) |
| `composer` | Tools > Composer packages | the Composer to run, when it is not found by itself |
| `git_diff_side_by_side` | S in a diff | the diffs side by side instead of unified |
| `function_tests` | Test Function | per Function: the last context, expected return and expected keys typed (scenarios saved by name are in the project) |
| `simulations` | Simulate Flow (Shift+F9) | per Flow: the initial context, the doubles file and whether Runner's messages are shown |
| `function_simulation_trust` | the first Mock Simulation in a project | the projects the user allowed Mock Simulation in, with the date; never in the project |
| `function_simulations` | Mock Simulation | per Function: the last scenario's name and the line trace and tripwire options; never a context or a double |
| `template_data_provider_trust` | the first Run > Refresh template data of a provider | the providers the user trusted, per project and per definition (template, script, arguments); never in the project. Run > Template data provider withdraws it |

The Div setup is not in this file: it is the project's `.div/setup.json` and
the user's `~/.div/setup.json` (`$DIV_HOME` moves that folder), with the
trusted `php` settings of projects in `~/.div/trust.json`. Options > Div setup
edits them.

The contexts of Runner Flows that divide saves by default are in the project
too, one per Flow under `.div/runner/` (`flows/order.yml` ->
`.div/runner/flows/order.yml.context.json`); divide writes a `.gitignore`
there, so these checkpoints stay out of Git. The Run Flow dialog takes any
other file.

A template's data file chosen in Run > Data file, or its data provider, is
kept in the project's `.div/data-files.json`, two paths relative to the
project (or the provider's script, arguments and time limit), meant to be
versioned. What a provider printed is kept in `.div/data-snapshots/`, one
file per template, readable by the user alone, with a `.gitignore` there so
it stays out of Git. Neither is read or written through a symbolic link that
leads outside the project.

What the Flow and Function features keep in the project, under `.div/`:

| Path | What | Kept out of Git by divide |
|---|---|---|
| `.div/runner.json` | where the project's Runner Functions are (function root, Module folders); optional | no |
| `.div/outputs.json` | the output folder a run's changes are looked for in, and the approved folder it is compared with (`{"folder": "build", "approved": "tests/approved"}`); optional, divide only reads it | no |
| `.div/function-tests/` | Test Function scenarios, saved only when asked | no |
| `.div/simulations/` | Flow Simulation doubles files, the team's, meant to be versioned | no |
| `.div/simulation/` | Flow Simulation sessions: the Flow's YAML snapshot, doubles, context, Runner's session and traces (the last 20, at most 64 MiB) | yes, a `.gitignore` there |
| `.div/function-simulations/` | Mock Simulation scenarios, meant to be versioned | no |
| `.div/function-simulation/` | traced Mock Simulation runs, with the same retention as Flow Simulation sessions | yes, a `.gitignore` there |

A Flow Simulation runs Runner's own simulation, where no Function code runs. A
Mock Simulation runs one Function's real PHP, with only its declared
dependencies doubled: it is not a sandbox and not side-effect-free. Neither
reads or writes `.div/runner/`.

Environment variables:

| Variable | Use |
|---|---|
| `XDG_CONFIG_HOME` | where `divide/config.json` lives |
| `XDG_CACHE_HOME` | caches of language servers |
| `DIVIDE_LANGUAGE` | the interface's language for this run, over everything else (the tests and screenshots set `en`) |
| `LANGUAGE`, `LC_ALL`, `LC_MESSAGES`, `LANG` | the system's language, used when nothing else chooses |
| `DIV_HOME` | the user's Div folder (`setup.json`, `trust.json`), by default `~/.div` |
| `DIVIDE_COMPOSER` | the Composer to run, over everything else |
| `DIVIDE_NO_WATCH` | the project window does not watch for outside changes (Ctrl+R refreshes it) |
| `DIVIDE_DIV_PHP` | tests and screenshots: the Div engine to use |
| `DIVIDE_SHOT_XDEBUG`, `DIVIDE_SHOT_LSP`, `DIVIDE_SHOT_GH`, `DIVIDE_SHOT_KEEP_SVG` | screenshots and screencasts only (`tools/wiki_shots.py`, `tools/screencast.py`) |

## 5. Packaged resources

`pyproject.toml` ships `run/*.php` (the bridge), `manual/books.json`, the
books' pages (`manual/books/*/*`, a translation in `books/<id>.<lang>`), the
help's search indexes (`manual/search.sqlite`, `manual/search.<lang>.sqlite`) and the compiled translations
(`locale/*/LC_MESSAGES/*.mo`) inside the package. After changing texts,
`python -m turboframe.i18n_tools --domain divide --src src/divide all` (TurboFrame's catalogue tool) extracts, merges and compiles the catalogues. The books are refreshed from
their sources, and the index rebuilt, with:

```sh
.venv/bin/python tools/sync_book.py divide <path to divide.wiki clone>
.venv/bin/python tools/sync_book.py divide <path to a Spanish wiki> --language es
.venv/bin/python tools/sync_book.py --index     # only the search indexes
```

## 6. Release

### Supported platforms

| Platform | Support | CI | Release |
|---|---|---|---|
| Linux (x86_64, arm64) | supported | required: Python 3.11 and 3.12, the acceptance journeys and the real terminal (`tests.yml`, through `ci-ok`) | binaries, archives, AppImage, `.deb`, `.rpm`, `.apk`, Arch |
| Windows (x86_64) | supported | required: Python 3.11 and 3.12 (`tests.yml`, through `ci-ok`) | `.zip`, `.msi`, the Scoop manifest |
| macOS (arm64, x86_64) | not supported for now | none automatic: `macos.yml` keeps the whole suite, run only by hand, required by nothing | none from 0.11.0 on |

This is a temporary policy, shared with TurboFrame and turbodoo: Linux and Windows are the only supported platforms, and nothing about macOS holds back a pull request or a release once Linux and Windows pass. No macOS job runs automatically (tests, acceptance, packaging or publishing). It was adopted for 0.11.0 because recurring macOS CI failures (#33, #40, #47) held back development and releases. Releases up to 0.10.0 keep their macOS assets. The Homebrew formula needs the macOS archives, so it is not written and the tap (`divengine/homebrew-tap`) is not updated: it stays at 0.10.0. Homebrew on Linux is to be reviewed separately.

macOS is supported again, and its binaries and the formula come back, when all of these hold:

1. `macos.yml` turned back on for pushes and pull requests, then ten consecutive successful runs of it on `main`, with no manual rerun;
2. the recurring UI failures investigated (#33, #40, #47);
3. the Intel and Apple silicon packages built successfully;
4. a smoke test of the packaged binary: it starts, edits, saves and exits cleanly (`DIVIDE_ACCEPTANCE_COMMAND` with `acceptance/terminal`);
5. the owner's explicit approval.

Reactivating it means: macOS back in the `tests` matrix (and `macos.yml` removed), the macOS targets back in `release.yml`'s build, `packaging/manifests.py --homebrew` and the tap job restored, and the policy tests in `tests/test_ci_policy.py` changed with them.

### How a release is made

The version is the one line of `VERSION`: `pyproject.toml`, `divide.__version__`,
`divide --version` and the binaries read it. A release is a change of
`VERSION` with its note, `releases/<version>.md`, merged into `main`. When
the tests pass there (`.github/workflows/tests.yml`: Linux and Windows with
Python 3.11 and 3.12, the wheel, the acceptance journeys, the real terminal,
the browser and the binary; not macOS,
which is experimental), `.github/workflows/release.yml` sees a version
with no tag yet and its note, and:

1. builds the standalone binary with PyInstaller (`packaging/divide.spec`,
   `packaging/divide_main.py`) on Linux (x86_64, arm64) and Windows (x86_64);
2. packs it: archives, the binary alone, `.deb`, `.rpm`, `.apk` and Arch
   packages (`packaging/nfpm.yaml`), the AppImage (`packaging/appimage/`), the
   `.msi` (`packaging/divide.wxs`);
3. builds the wheel and the sdist, installs the wheel in a clean environment
   and checks it (`.github/scripts/check_wheel.py`);
4. writes `SHA256SUMS` and the Scoop manifest (`packaging/manifests.py`);
5. tags the commit `v<version>` and publishes the release with the note and
   the files; a version with a letter (`0.3.0rc1`) is a pre-release;
6. no Homebrew formula while macOS is experimental (see *Supported platforms*).

Started by hand (Actions > Release > Run workflow), or by a pull request that
changes `packaging/` or `release.yml`, the workflow builds all of that and
publishes nothing: the files stay in the run's artifacts. A pull request's
build has its own concurrency group, so it never holds back a release.

winget (`packaging/winget_submit.py`, with the `WINGET_TOKEN` secret) and the
Microsoft Store (`packaging/msix/`, with the `MSSTORE_*` variables and
secrets) are wired but off: without them a release does not try either. The
details, and what each file is for, are in
[releases/README.md](../releases/README.md).

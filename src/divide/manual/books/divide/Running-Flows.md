# Running Flows

divide runs, pauses and resumes the Flows of [Divengine PHP Runner](https://github.com/divengine/runner), the engine of the Sequential Flow Model (SFM): a Flow of Blocks, each with its Steps, which `call` and `jump` to other Blocks and `pause`. **Runner runs them, not divide**: divide starts Runner's own command line from your project's Composer installation and shows what it says. Runner parses the YAML, runs the Steps, follows the calls and saves the context.

This page is the **real run**: the Flow's Functions run, with whatever they do (files, databases, the network), and the Run Flow dialog says so. To see what a Flow would do without running them, **simulate** it with test doubles (Shift+F9) and replay it step by step: see [[Flow Simulation]].

![Ctrl+F9 on a Flow: paused inside two calls, Runner's log and the context in the Output window](images/run-flow.png)

## What you need

- **PHP 8.1** or newer on the `PATH`.
- To [generate twice](#generate-twice-and-compare): **bubblewrap** on Linux (optional).
- **Runner 0.2.0** or newer installed in the project with Composer:

  ```bash
  composer require divengine/runner
  ```

  divide runs `php vendor/divengine/runner/bin/run.php` (the folder of `config.vendor-dir` when composer.json moves it). Without it, Ctrl+F9 on a Flow says how to install it.

The repository's `examples/runner` is a project ready to try: `composer install` in it, open it in divide and press Ctrl+F9 on `flows/order.yml`.

## Run a Flow

A Flow is a YAML file (`.yml`, `.yaml`) whose root has `blocks`. In one, **Ctrl+F9** (Run > Run) opens **Run Flow**; in a PHP script the same key still runs the script, and in a template it renders it. **Run > Parameters...** opens the same dialog. A modified Flow is saved first.

![The Run Flow dialog before the first run: the context saves to .div/runner/, nothing is saved yet, so Resume is off](images/run-flow-new.png)

- **Initial context**: the context the Flow starts with (Runner's `--context`): a JSON file, or a JSON object typed in the field (`{"name": "Ana"}`). Empty: an empty context. It must be a JSON object; divide checks it before running.
- **Function root**: the folder of the activity and condition files (Runner's `--root`). Empty: the context's `_root_folder`, else the project's `.div/runner.json` (the label then says which), else the project's folder. Modules are folders in it (`<root>/billing/total.php` for `module: billing`), or the `_modules` of the context or of `.div/runner.json`. See [[Flow Functions]], which also makes them.
- **Save context to**: the file Runner writes the resulting context to (`--save-context`), by default one file per Flow in the project's `.div/runner/` folder (`flows/order.yml` saves to `.div/runner/flows/order.yml.context.json`). divide makes that folder, with a `.gitignore` that keeps the checkpoints out of Git. Any other file is yours to choose. Empty: nothing is saved, and a paused run cannot be resumed. With Runner 0.3.0 or newer, a run saved in `.div/runner/` also leaves its trace beside the checkpoint: see [The run's trace](#the-runs-trace).
- **Output folder to compare before and after**: the folder the Flow writes its files to (`build`, for instance). divide looks at it before and after the run and tells what changed there: see [What changed in the output folder](#what-changed-in-the-output-folder). Empty: the project's, from `.div/outputs.json` (the label then says which), else none.
- **Approved output to compare it with**: a folder with the output you have approved (`tests/approved`, for instance). After the run, divide compares the output folder with it: see [The output against an approved one](#the-output-against-an-approved-one). It needs an output folder. Empty: the project's, `approved` in `.div/outputs.json`, else none.
- Below, what that file holds now: nothing yet, a paused run (where it stopped), or the end of the last run.
- **Run** starts the Flow. **Resume** continues the paused run saved in the file; it is the default button (Enter) when there is one. **Browse...** chooses a file or folder for the field you were in.

The five fields are remembered per Flow. Relative paths are the project's: Runner runs in the project's folder, so the `_root_folder` and `_modules` of a context are taken from there too.

## While it runs

A progress box tells the Flow, the context, where it is saved, where its trace goes (when there is one) and how much the Flow has printed. **Esc** stops it: PHP is killed.

When it ends, the box gives the verdict:

| Verdict | Means |
|---|---|
| **Done** | The Flow finished (Runner's exit code 0). |
| **Paused** | A Step paused it (exit code 3). It is not a failure: Resume continues it. |
| **Error** | A Step or the Flow failed (exit code 1): the error is in the report and in Messages. |
| **Not run** | Runner refused the invocation (exit code 2): a missing file, a context that is not a JSON object, an invalid option. The Flow did not run. |
| **Context not saved** | The Flow ran, but its context could not be saved or encoded as JSON (an object or a closure in it). The saved file is as it was. |
| **PHP ended** | PHP died before Runner could answer (`exit()`, a fatal error). Nothing was saved. |
| **Stopped** | You stopped it. Nothing was saved. |

## What you get

The **Output window** shows the report:

- **State**: `done`, `paused at approval.ask (inside 2 call(s))`, `error`... and, for a resumed run, `resumed, done`.
- **Result** and, after an error, **Error**: Runner's `_runner_result` and `_runner_error`.
- Where the context was saved, or why nothing was, and where the run's trace is.
- **── output folder build ──**: with an output folder, the files the run added (`+`), changed (`M`) and deleted (`-`) there, and how many stayed the same.
- **── approved output tests/approved ──**: with an approved folder, whether the output is the approved one, or the files not approved yet (`+`), that differ (`M`) and that are missing (`-`).
- **── log ──**: Runner's log of the run (each Step, call, return and pause).
- **── context ──**: the resulting context, as JSON (with `_flow_state` and `_flow_stack` when paused).
- **── stderr ──**: what the Flow printed and Runner's diagnostics. Runner's command line keeps them apart from the context.

A run leaves the focus on the Output window. **Ctrl+F9** there runs the same Flow again: Run Flow opens with what the last run used, with **Resume** for a paused run. If the Flow's window was closed, it is opened again. In the Output of a render or a script, Ctrl+F9 does what it did before.

The **Messages window** lists Runner's diagnostics (`runner: ...`) and PHP's warnings and errors, with their place when PHP gives one.

![A Flow run without its function root: the error in Output, Runner's diagnostic in Messages](images/run-flow-error.png)

## Pause and resume

A paused run's position is in the saved context: `_flow_state` (the Block and Step where it stopped) and `_flow_stack` (the return frames of the calls it was inside). **Resume** runs the Flow again, in a new PHP process, with that file as its context and the same file to save to, as Runner's own resume does:

```bash
php vendor/divengine/runner/bin/run.php flows/order.yml --context .div/runner/flows/order.yml.context.json --save-context .div/runner/flows/order.yml.context.json
```

The run continues after the Step that paused and returns through every pending call; Steps that already ran are not run again. The Initial context field is not used on a resume.

![The Run Flow dialog with a paused run saved: Enter resumes it](images/run-flow-dialog.png)

divide keeps a paused run safe:

- **Resume needs a paused run.** When the file is missing, holds a finished run or is not a context of Runner's, Resume is off and says why. divide never starts the Flow over instead.
- **Starting over asks.** **Run** while the file holds a paused run asks first, and so does Run on a file you chose (outside `.div/runner/`) that already exists. A finished or failed run in divide's own checkpoint is replaced without asking. Either way, the file is replaced only when the new run ends.
- **A stopped run changes nothing.** Runner writes the context only when the run ends, replacing the file at once; a run you stop with Esc leaves the saved context as it was, so the paused run can still be resumed.
- **A context that cannot be saved is said**, and the file keeps the last good one.

### The run's trace

Runner saves only the context a run ends or pauses with. To see the context before any other Step, divide asks Runner (0.3.0 or newer) for the run's trace (`--trace`) when the checkpoint is divide's own, in `.div/runner/`: `order.yml.context.json` gets `order.yml.trace.json` beside it, and each resume adds the next one (`order.yml.trace-2.json`, `order.yml.trace-3.json`...). A new run replaces them: it writes the first trace and deletes the resumes' ones. A checkpoint you chose elsewhere gets no trace, and a run you stop leaves none.

The trace is Runner's record of the run: the Steps in order, the Functions they called and how each changed the context. Runner caps its values and redacts secrets (passwords, tokens and the like), so it is not a copy of the context. It stays out of Git with the checkpoints. [[Flow Functions]]' **Test Function** takes the context before a Step from it.

## What changed in the output folder

A generator often writes into a folder kept out of Git (`build/` in `.gitignore`), so Git cannot say what a run changed there. divide can: name the folder in **Output folder** in Run Flow, or once for the project in `.div/outputs.json`:

```json
{"folder": "build"}
```

divide looks at the folder just before the run and again when it ends (also after an error or a stop). The report lists what differs:

```
── output folder build ──
1 new, 1 changed, 1 deleted, 1 unchanged (before and after the run; not which program wrote them)
M build/page.txt
- build/old.txt
+ build/sub/new.txt
Run > Output changes (Shift+F5) shows how they changed.
```

**Run > Output changes** (**Shift+F5**) shows how, in the diff window of the [[Git]] viewer: each file under its bar, the removed lines in red, the added ones in green, side by side with **S**. **Enter** opens the file at that line. Git is not needed. The window shows the last run's changes, and the next run replaces them.

What divide does and does not do here:

- **It only looks.** Nothing in the folder is written, reverted or deleted by divide; the two looks are kept in memory for the session.
- **It says what differs, not who wrote it.** Anything else writing into the folder during the run shows up too.
- **The folder is the project's**: inside it (also after following links), not the whole project and not `.div`. It need not exist before a first run.
- **Within limits**: up to 5,000 files are looked at (the report says when there were more). A file is shown line by line up to 1 MiB (32 MiB in all); larger files and binary ones are compared by their content's hash and shown without lines. Symbolic links are not followed: a link is compared by where it points.

## The output against an approved one

Refactoring a template, you want to know that what the generator writes stayed the same; changing it on purpose, you want to say that the new output is the right one. Name a folder with the output you approved in **Approved output** in Run Flow, or once for the project in `.div/outputs.json`:

```json
{"folder": "build", "approved": "tests/approved"}
```

After the run, divide compares the output folder with the approved one, the same way it compares the output folder before and after. The report says so:

```
── approved output tests/approved ──
1 not approved yet, 1 differ, 1 missing, 0 as approved
M build/page.txt
- build/old.txt
+ build/sub/new.txt
Run > Approved differences shows how; Run > Accept output as approved makes it the approved one.
```

or, when they match, `The output is the approved output (2 file(s)).`

- **Run > Approved differences** shows how the output differs, from the approved folder to the output, in the same diff window as Output changes (a window of its own). **Enter** opens the output's file.
- **Run > Accept output as approved...** makes the approved folder what the last run wrote. It asks first, with how many files will be written and deleted there, and does nothing on No. It is the only time divide writes in the approved folder. A first approval makes the folder.

Accepting is careful:

- **Both folders are looked at again first.** If either changed since the comparison, nothing is written: run the Flow again, then accept.
- **Nothing is accepted** when a file to accept is a symbolic link or could not be read, when the file limit was reached, or when a path in the approved folder leads through a link.
- **Each file is written whole** (a temporary file, then replaced), after checking that its content is the one compared. Files missing from the output are deleted first, and the folders left empty are removed.
- **The approved folder is the project's**: inside it, not the whole project and not `.div`, and neither inside the output folder nor holding it.

The approved folder says whether the output is the one you approved, not whether the Flow writes the same every time: for that, [generate twice](#generate-twice-and-compare).

## Generate twice and compare

A Flow can write another output at each run: a date, a random order, an `uniqid()`. [[Checking Templates]] warns about some of them; **Run > Generate twice and compare...** shows it. It opens the same dialog, titled **Generate Twice**, and runs the Flow two times in a sandbox, then compares what the two runs wrote.

- It needs an **output folder** that exists (run the Flow once first). **Resume** is off: both runs start over.
- **Linux only, with bubblewrap** (`bwrap`, the distribution's `bubblewrap` package). Without it, divide says why and runs nothing.

In the sandbox:

- **The project is read-only**, and so is the rest of the system.
- **Each run's output folder is an empty temporary folder**, bound in its place. The project's own output folder is not touched, and both temporary folders are deleted after the comparison.
- **`/tmp` is private** and empty, and there is **no network**.
- **Nothing is saved**: no context, no checkpoint.

A Flow that writes anywhere else, or needs a database, a mail server or an API, fails there. The report says so and shows what each run said.

The report in the Output window:

```
State: generated twice (done / done)
Sandbox: bubblewrap: the project read-only, the output folder in a temporary one, a private /tmp, no network
Each run started from an empty output folder, and nothing was saved.

── generated twice: output folder build ──
0 only in the second run, 1 differ, 0 only in the first, 1 the same
M build/stamp.txt
The window Generated twice shows how, from the first run to the second.
The project's build was not touched: both outputs were in temporary folders, now deleted.
```

When they differ, the window **Generated twice** shows how, in the same diff window as Output changes. When they match, the report says `Both runs wrote the same output (1 file(s)).`, and that **the same output twice is not proof that it is right**: compare it with an [approved output](#the-output-against-an-approved-one) for that.

Neither run is pinned: no fixed clock, no fixed random seed, since that would hide what this looks for. Because each run starts from an empty folder, a generator that reads its own earlier output can differ from a normal run.

## Limits

- Flows are trusted PHP code: activities and conditions run with your rights. Runner is not a sandbox, and neither is divide.
- divide runs a Flow from start to its end or pause: it does not step through Blocks and Steps. Its Blocks and Steps are shown and edited in the [[Flow window|Flow Structure]] (Ctrl+T), as a tree, not a diagram.
- YAML Flows only: a Flow written in PHP is a PHP script, and Ctrl+F9 runs it as one.
- One run at a time, and no scheduler, queue or job history: a run's report stays in the Output window until the next run.
- The context goes through JSON, as Runner's command line saves it: an empty object `{}` comes back as `[]`.

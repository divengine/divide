# A generator: a PHP DTO class from a JSON model

A small generator to develop in divide. It reads a model of a PHP class, a DTO, and generates the class's source
code and a README for it with [Div](https://github.com/divengine/div) templates. A
[Runner](https://github.com/divengine/runner) Flow orders the stages: validation, a check that skips generation
when nothing changed, rendering, a PHP lint and checks that the outputs say what the model says.

```bash
composer install          # divengine/div and divengine/runner, in vendor/
divide .
```

## What is where

| Path | What it is |
|---|---|
| `model/package_info.json` | The model: a namespace, a class, a description and the fields, each with a `name`, a `type` (`string`, `int`, `float` or `bool`), `nullable` and a `description` |
| `templates/dto.tpl` | The class: promoted readonly properties, `fromArray()` and `toArray()` |
| `templates/readme.tpl` | Its README: a table of the fields |
| `flows/generate_php_dto.yml` | The Flow: four Blocks, the order of the stages |
| `functions/` | What each Step does, as Runner functions: one PHP file that returns a callable each. `validate/`, `render/` and `quality/` are the Modules of the Blocks with those names |
| `lib/generator.php` | What the functions share: paths, the model as the templates read it, rendering with Div, hashes, writing |
| `generate.json` | The initial context: which model, and the output folder |
| `.div/runner.json` | divide's project setting for Runner: the function root, `functions/`, so the Designer and a run find the Functions without typing it |
| `tools/template-data.php` | The templates' data provider: prints, as JSON, the data `lib/generator.php` gives the templates for a model |
| `.div/data-files.json` | divide's project setting for the templates' data: both templates take theirs from `tools/template-data.php` |
| `schemas/model.schema.json` | The model's JSON Schema: what `validate.schema` checks when the Flow runs, for the editor |
| `.div/schemas.json` | divide's project setting for JSON Schemas: the files in `model/` follow `schemas/model.schema.json` |
| `build/` | The outputs, made by the generator and not kept in Git: `src/PackageInfo.php`, `README.md`, `manifest.json` and `report.json` |

## The Flow

| Block | Steps |
|---|---|
| `main` | `load` the model, `validate` (call), `current` (a jump when the outputs are current), `generate` (call), `verify` (call), `report` |
| `validate` | `schema`, `identifiers`, and `reject`, which ends the run in error if either found a problem, before anything is written |
| `generate` | `php` and `readme` rendered by Div, and the `manifest` of the inputs' and outputs' hashes |
| `quality` | `lint` (`php -l` on the class) and `verify` |

- The **calls** come back. `main.validate`, `main.generate` and `main.verify` each run another Block from its
  first Step, and `main` goes on with its next Step when that Block ends.
- The **jump** does not come back. `main.current` asks `outputs_current`, which compares the manifest with the
  hash of the model, the templates and the rendering code, and with the outputs on disk. When nothing changed,
  `main.current` jumps to `.verify`, over `generate`.
- `quality.verify` renders both templates again in memory and compares them with the files, byte for byte. It
  then loads the class and checks its namespace, its name, its constructor's parameters (names, order, types,
  nullability) and that `fromArray()` gives back the data `toArray()` returns. Finally, it checks that the README
  lists every field.

Open the Flow and use **Run > Flow designer** to see it as a board, and **F** there for its Modules and Functions:
which Steps use each one, and new ones made from a template (**Ins**, or **Function...** in a Step's dialog).
**Ctrl+F9** runs it: give `generate.json` as the initial context; the function root, `functions`, comes from
`.div/runner.json`. The same without divide:

```bash
php vendor/divengine/runner/bin/run.php flows/generate_php_dto.yml --context generate.json --root functions
php vendor/divengine/runner/bin/run.php flows/generate_php_dto.yml --context generate.json --root functions  # again: skipped
```

The first run says `done` and writes `build/`. The second one says `done` too and only rewrites
`build/report.json`, with `"regenerated": false` and without the `php`, `readme` and `manifest` stages. Any change
to the model, to a template, or to a file in `build/` makes the next run generate again.

Change the model and try:
- a field with `"type": "integer"`, or a field twice: `validate` stops the run and lists the problems;
- `"nullable": true` on a field: `?string` in the class and `?? null` in `fromArray()`;
- a template that writes broken PHP: `quality.lint` stops the run.

## The templates' data in divide

The templates do not render with the model as it is: `template_data()` in `lib/generator.php` adds the model file's
name and gives every field all its keys. So the templates take their data from a **provider**,
`tools/template-data.php`, which prints that data (`.div/data-files.json` says so). In divide, open
`templates/dto.tpl` and use Run > Refresh template data: divide asks you to trust the script (it is real PHP), runs
it once, and keeps what it printed. Ctrl+F9, the render trace and completion then use that data, and render the
same class as the generator. Change the script and divide shows what changed before it runs it again.

A Step's render can be seen too, without a provider: open the Functions window (F in the Flow designer), choose
`render:php_class` and Ctrl+F9; give it the context `load_model` leaves (From a run..., or the run's trace for the
context before `generate.php`, the Step), and press **Renders**. divide runs the Function under Xdebug and lists each
`new div(...)` it made: here one, `templates/dto.tpl`, called from `lib/generator.php` with the data
`template_data()` built. Trace replays it in the render trace with that data; the output is the class the Step
writes. It runs the real Function, so it writes `build/src/PackageInfo.php` as a run would.

## The model's schema in divide

`validate.schema` finds a mistake in the model only when the Flow runs. `schemas/model.schema.json` says the same as
a JSON Schema, and `.div/schemas.json` gives it to the files in `model/`. In divide, open `model/package_info.json`
and write `"integer"` as a type: once the typing pauses, the value is marked and the Messages window says
`fields[3].type: 'integer' is not one of ['string', 'int', 'float', 'bool']`. The generator still validates the
model itself; the schema is what divide checks while you edit.

The schema also completes the model: type `"` where a field's key goes and divide lists `name`, `type`, `nullable`
and `description` (the ones not written yet); type `"` after `"type": ` and it lists `string`, `int`, `float` and
`bool`. Ctrl+Space opens the list anywhere.

## Determinism and safety

- The outputs depend only on the model and the templates. No dates, random values or request data are rendered,
  and the report has no time in it, so a run on the same inputs writes the same bytes.
- Paths are relative to this folder, whatever the working directory. A path in the context that leaves it (an
  absolute path, `..`) is refused. The output must be `build/` or a folder inside it: the generator writes nowhere
  else and never touches its model, templates or code.

This is one way to build a generator, not the way. Runner orders its stages here because the Flow Designer draws
Runner Flows, but a generator needs no Runner or pipeline: a PHP script that renders a template with Div is one
too.

Flows and their functions are trusted PHP code: Runner is not a sandbox.

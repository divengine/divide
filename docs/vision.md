# Vision

## 1. Introduction

**divide: the IDE of the Divengine ecosystem.**

divide is a development environment for PHP projects that use the
[Divengine](https://github.com/divengine) libraries. It works well with PHP
and with Div templates, and specialises in the libraries themselves: their
APIs, syntax, configuration, behaviour and conventions. Today that means
mainly [Div](https://github.com/divengine/div) and
[Runner](https://github.com/divengine/runner), and now
[Ways](https://github.com/divengine/ways) and
[Nodes](https://github.com/divengine/nodes).

Generating code is a central goal of the ecosystem, and so of divide. It is
not the only one: the same libraries build other kinds of applications, and
divide serves those too.

The name joins *div* and *ide*, and keeps the meaning of the English word
*divide*. It is always written in lowercase.

The interface follows the Borland IDEs (Turbo Pascal, Turbo C, Borland
Pascal): overlapping windows, drop-down menus, dialogs with shadows and a
status line that always shows the next key. It runs in any terminal,
including over SSH.

### 1.1 Why a dedicated IDE

Generators can be written in any editor, and VS Code, JetBrains IDEs or
Neovim are perfectly able to edit the same files. divide does not compete
with them on general programming. Its value is domain knowledge: first-class
tools for the Divengine ecosystem, designed around how generators are
actually developed. Examples in the current code:

- templates highlighted and checked in their own Div dialect, with
  completion from the data they will be rendered with;
- rendering through the real Div engine, with the project's design-time Div
  setup, and the render trace of every mutation Div made up to the fixed
  point;
- dialects built and validated by Div itself, and templates translated
  between dialects with Div's own translator.

New capabilities should serve development with the Divengine libraries.
General-purpose IDE features are not added for their own sake; the ones
divide has (git, Composer, PHP support, the debugger, file management) are
there because projects built on those libraries are PHP projects and need
them.

### 1.2 What divide is not

- It is not a general-purpose IDE.
- It is not only an editor for website templates. HTML is one possible
  output among many.
- It is not an IDE for every PHP framework. It supports PHP well because
  projects on the Divengine libraries are PHP projects, and it specialises in
  those libraries. PHP is not a limit on what a generator produces.
- It is not the generator, and it is not where generators run in production
  (section 2).
- It is not an AI coding agent, and it does not replace one.

## 2. The IDE, the generator and its deployment

Three separate things:

| | What it is | Where it lives |
|---|---|---|
| **divide** | The development environment: where a generator project is designed, written, configured, tested, inspected and debugged | the developer's terminal |
| **A generator** | An independent software project. It transforms input models into source code, configuration, templates or other artifacts through explicit, reusable rules, and may use Div, Nodes, Ways, PHP and whatever else it needs. It may implement its own orchestration of stages, CLI commands, an HTTP API or an MCP server: those are capabilities of the generator project, not services of divide | its own repository |
| **Deployment** | The finished generator installed and run on another machine, a server, a container or any infrastructure, and used there by people, tools or AI coding agents through the interfaces the generator itself implements | wherever it is deployed |

A deployed generator does not depend on divide being installed or running.
An optional integration between them may be designed one day; none exists
or is decided today. Developing a generator and operating it in production
are different activities, and divide is for the first.

Generating code here is using Div: `"".(new div("code.tpl", "code.json"))`
takes a template and its data and gives code. A generator is any PHP
project that does this, organised as its developer chooses, and its entry
point is a PHP program's, so any PHP file can be one. divide does not define
what a generator is: there is no generator unit, manifest, schema or
required architecture. It helps build, check, run and debug the project, as
an IDE does, with tools made for the Divengine libraries it uses. A project
may orchestrate its stages with Runner Flows, which divide supports, or in
any other way.

Proposing project structures (scaffolding with Composer, with Div itself, or
a wizard) and helping at the level of a project's architecture may come
later. The first goal is that divide works well with each Divengine
library.

## 3. Generation with Div

Deterministic code generation is a central motivation for divide, and Div is
the engine divide supports today. It is one way of generating, not the whole
of divide's identity.

Div takes a template and a data model and produces text. That text can be
source code in any language (Python, PHP, JavaScript, TypeScript, React
components, Odoo or Drupal modules), configuration, tests, infrastructure
definitions or another template, by explicit and reusable rules. What makes
it suitable for generation, as its implementation and documentation describe
it:

- **Iteration to a fixed point.** Div does not process a template in a single
  top-down pass. It parses and transforms the whole template again and again,
  until a cycle changes nothing or a limit is reached. A template can
  therefore produce structures that later cycles evaluate: meta-templates and
  templates that write templates.
- **Output as input.** The output is plain text, so it can become another
  template, a data model (such as JSON) or part of a composed result. Div's
  documentation names three core operations, *compile*, *transform* and
  *compose*, that combine into multi-stage generation.
- **Dialects.** A dialect is a JSON file that maps another tag syntax onto
  Div's own. A template names its dialect (`@_DIALECT`), and Div translates it
  before parsing. This keeps the generator's syntax apart from the syntax of
  the code being generated (braces in JavaScript, `<% %>` in a target
  language, XML that must stay valid), which matters more when the outputs
  are themselves templates at another level.
- **Reuse.** Includes and preprocessed includes, template inheritance,
  locations, macros, custom modifiers, sub-parsers and hooks, global data and
  default replacements.

Determinism has conditions. A template and its data give the same output
only when every input that takes effect is controlled: Div can also read the
time (`div.now`), the request (`div.get`, `div.post`, `div.server`,
`div.session`), random values (`rand`, `mt_rand`, `uniqid` and random list
order) and whatever the PHP functions it is allowed to call return, besides
the files it includes. Reproducible generation comes from explicit models,
controlled execution conditions and reusable rules.

Reproducible output is not correct output by itself either: a generator is
correct only as far as its rules, its models and the checks around it are.
That is why divide puts checking, tracing and testing next to editing.

## 4. Positioning

### 4.1 The problem

| | |
|---|---|
| **The problem of** | developing generators with the Divengine libraries: templates and data models that produce other software, in a syntax that must not collide with the code it produces, and the PHP around them |
| **affects** | developers who build and maintain generators, Div's maintainers, and teams that rely on generated code |
| **the impact of which is** | in general-purpose editors, Div's constructs are plain text: errors show only at render time or silently stay in the output, the data a template sees is invisible, and the engine's fixed-point rewriting cannot be followed |
| **a successful solution would** | understand generator projects the way the Divengine libraries run them: check templates in their own dialect, complete from the real data, render and trace through the real engine, and debug the PHP around them, in one place |

### 4.2 Product position statement

For developers who build generators with the Divengine ecosystem, divide is
an IDE that works through the libraries themselves: Div renders, validates
dialects, resolves includes, decodes data and translates templates. Unlike a
general editor with a syntax file, it reads each template's dialect, checks
what Div would trip over, completes from the data, and shows how Div turned
the template into its output, step by step.

## 5. The Divengine ecosystem

The Divengine libraries are independent PHP packages, each usable on its own.
**Div is integrated directly with divide; Runner is run through its own command
line.**

| Component | What it does | In divide today |
|---|---|---|
| [Div](https://github.com/divengine/div) | Template processing and transformations: data and templates to text, iterated to a fixed point, with dialects, includes, translation between dialects | Integrated through a PHP bridge: render, include resolution, data decoding, dialect checks and loading, render trace, translation, the Div setup of a project |
| [Nodes](https://github.com/divengine/nodes) | File-based structured data management without a server: schemas, nodes and references between them, indexes for search, file locking | Tools > Nodes finds a project's databases and shows, from their files and without running PHP, their schemas, nodes and references, and Nodes' own files (statistics, each node's index record, the full-text index by word, the orders in their order); each node or file also as it is stored (PHP's `serialize()` text). A node made of arrays and scalars is edited as JSON and written back under Nodes' own lock, never over a change made meanwhile. Ctrl+E draws a database's relations from its references, with what a rename and a delete do. Debug > Divengine libraries shows the program's `nodes` objects, and the PHP editor checks and completes Nodes' calls |
| [Ways](https://github.com/divengine/ways) | Execution control points ("ways") called from HTTP, the CLI or PHP code: routing, hooks and rules | Tools > Ways reads a project's ways, controllers, hooks and rules from its PHP files, without running them, and goes to a controller's code; Debug > Divengine libraries shows, where the program stopped, what Ways registered (the current way, the ways, hooks and rules, with their code), through `ways::getRegistry()` (Ways 2.6) |
| [Runner](https://github.com/divengine/runner) | The Sequential Flow Model (SFM): Flows of Blocks and Steps (`call`, `jump`, `pause`), YAML Flows compiled to PHP, a shared context that pauses and resumes | Runs, pauses and resumes a project's YAML Flows through Runner's command line (`vendor/divengine/runner/bin/run.php`, 0.2.0 or newer); the Flow window and the Flow Designer (a board of Blocks and Steps) edit a Flow in the YAML and check it with Runner's compiler; the Functions window makes a Flow's Modules and Functions, and Test Function calls one Function for real; Flow Simulation has Runner (0.3 or newer) simulate a Flow with test doubles, no Function code running, and replays its trace on the board; a Mock Simulation of one Function runs that Function's real PHP with only its declared dependencies doubled, and is not a sandbox. A Flow is not stepped through in a debugger: a Function's PHP is, under Xdebug (Test Function > Debug) |

Each library gets two kinds of tool: static analysis, which helps while
writing code, and a view in the debugger, which detects the library in the
running program and shows what it holds in its own terms. Ways has both
since 0.15.0 (Tools > Ways, Debug > Divengine libraries). Nodes has its
data tool, Tools > Nodes (its databases viewed and edited from their files, and their relations drawn),
its view in the debugger and help in the PHP editor (checks and completion of
its calls). Some libraries will need work of their own first, done in their own
projects. A project uses a library for its own needs (Ways to expose HTTP
operations, Nodes to manage its data), and that use does not make the
library a subsystem of divide. None of these libraries was made only for
code generation.

## 6. Stakeholders and users

| Stakeholder | Role | Interest |
|---|---|---|
| Div's author and maintainer | product owner, main user | an IDE that respects Div's semantics; Div stays the source of truth, and is not changed merely to suit the IDE |
| Generator developers | users | design, write, configure, check, render, trace, test and debug generator projects, quickly and from the keyboard |
| Teams using generated code | consumers of generators | generators that are versioned, reviewed and tested like any other code |
| AI coding agents and their users | consumers of generators | use deployed generators through the interfaces those generators implement |
| Plug-in authors | extenders | add a language or a help book without touching the core |

User environment: terminals on Linux, macOS and Windows, often through SSH
and tmux, with fonts the user does not control. That is why divide keeps to
ASCII and CP437 glyphs and why it works with 16 colours as well as truecolour.

## 7. Implemented capabilities

Everything in this table exists in the current code.

| Need of a generator developer | Feature |
|---|---|
| See a template's structure | dialect-aware lexer and highlighting (`@_DIALECT`), Div JSON highlighting, outline of templates and of every other language divide colours |
| Catch errors before generating | static checks (unclosed blocks, orphan closers, broken JSON in definitions, unresolvable includes), Messages window, Alt+F8 / Alt+F7 |
| Write templates against their data | completion of variables from the data file, loop item fields, includes, Div snippets |
| Run the real engine | render through PHP and Div (unsaved edits included) into the Output window, a data file per template, the data as code or as a tree |
| Understand a generation | render trace: Div's mutations one by one up to the fixed point |
| Keep generator syntax apart from target syntax | Dialector (build, validate with Div, import, export); translation of templates between dialects with Div's `translate()` |
| Set up the Div that divide runs while you design | Options > Div setup (`.div/setup.json`): engine, paths, extensions, parser limits, dialect, global data, allowed PHP functions and modifiers, simulated request data. This is divide's design-time configuration: it does not configure the Div an application or a deployed generator runs, which keeps its own setup in its own code |
| The PHP of a generator project | PHP highlighting and `php -l`, language servers, running scripts with arguments, the Xdebug debugger, Composer packages |
| Let an AI coding agent use divide's design-time services | divide's own MCP server: over HTTP (`http://127.0.0.1:8765/mcp`), started, stopped and configured in Options > MCP server, or over stdio (`divide --mcp PROJECT`); standard library only. Tools: the project's Div setup and engine, the editor's checks of a template, a render and the render trace (paged) through the real Div engine, Div's verdict on a dialect. Confined to the project, bounded, it writes nothing and takes the user's trust decisions as they are. It works on files and on text passed in, not on divide's open editors |
| Run the SFM Flows of a generator | Ctrl+F9 on a Runner Flow (YAML): the Run Flow dialog takes an initial context, the function root and the file the resulting context is saved to, the three remembered per Flow; by default that file is one per Flow under `.div/runner/`, kept out of Git; Runner's own command line runs it; done, paused, error, stopped; Resume continues a paused run from the saved context (`_flow_state`, `_flow_stack`), never restarting it nor replacing it silently; the report (state, Runner's log, the context, stderr) in Output and Messages |
| Model the SFM Flows of a generator | Ctrl+T on a Runner Flow (YAML): the Flow window, a keyboard tree of Blocks and Steps beside the selected one's attributes, where its call and jump lead and which function file it uses; Enter edits a Step (condition, activity, module, call, jump, context, pause), Ins adds one, Del deletes one, each change one in-place edit of the YAML (comments, order and formatting kept, verified, undoable); Runner's compiler checks it without running it, and missing targets and function files are marked in the tree, the code and Messages; Ctrl+F9 runs it; Run > Flow designer draws the same Flow as a board, Blocks as columns, Steps as cards and every `call` and `jump` as a line, designed from the keyboard with the same one-edit-per-change YAML writes |
| Write and try the Functions of a Flow | the Functions window (F on the board, Run > Flow functions): the function root, its Modules and Functions, the Steps that use each, the Functions each imports; new Modules and Functions made from a template, never over an existing file. Test Function (T on a Step, Ctrl+F9 in the Functions window): one Function called as Runner calls it, `$func($context)`, with a JSON context, **for real with its real dependencies**; the report (return, context changes, stdout, stderr, expectations) in Output; Debug makes the same call under the Xdebug debugger |
| See where a Flow goes without running its Functions | Flow Simulation (Shift+F9, Run > Simulate Flow with doubles, S on the board): Runner (0.3 or newer) simulates the Flow with test doubles (its `--simulate` file); every `condition` and `activity` is answered by a double, and no Function of the project is loaded or called. Its trace is replayed on the Flow's board, event by event, forwards and backwards, and a paused simulation resumes in a new process. It never touches a run's checkpoints |
| Try one Function's PHP with its dependencies replaced | Mock Simulation of a Function (Shift+T on a Step, Function... > Simulate..., Run > Mock Simulation of a Function): **the Function's real PHP runs**, in a PHP process of its own; only what it asks its context for (other Functions through `_importer`, the logger, services under context keys) is replaced by doubles, found by a static scan and confirmed before a `null` answer is used. A scenario is refused before anything runs when it is incomplete or malformed, and is pinned to the SHA-256 of the Function's file; a project allows it once. With Xdebug, its PHP lines are recorded and replayed in the Function's own code (F7/F8 move a cursor; nothing runs again). **It is not a sandbox and not side-effect-free**, it is not Flow Simulation, and it is not the debugger |
| Try HTTP code while developing | a built-in PHP development server (`php -S`) with per-request debugging. It can help develop and test a generator that serves HTTP; it is not a generator API or an MCP platform |
| The files a generator produces | highlighting and outline of HTML, CSS, JavaScript, Markdown, SQL, XML, YAML, TOML, shell scripts and `.env`, INI and CSV |
| Version and review generators | the Git menu: changes, diffs as a code review shows them, commits, history, branches, merges, stashes, blame, pull and push; pull requests and issues of GitHub and Gitea |
| Find your way | project window, Go to file, command palette, Find / Replace, Find in files, Go to included template; a folder only when given, the Welcome window with recent folders and files |
| Learn in place | help books (divide's manual, Div's documentation) in English and Spanish, context help on F1, full-text search |
| Comfortable for hours | colour themes (Turbo Pascal, Turbo C, Free Pascal, modern dark), drop shadows, input line histories |

Inside divide, Div renders one template with its data at a time, into a
window. A generator project can chain renders, write files or run stages in
its own code; divide has no tool of its own for that yet.

## 8. Constraints

- divide uses the Divengine libraries through their existing public APIs and keeps their responsibilities apart from its own. A library is not changed merely to accommodate the IDE; any change to one is an explicit technical decision, taken in that library's project. Bugs found while building divide are reported upstream.
- What Div decides (rendering, include resolution, data decoding, dialect validation, translation) is asked of Div through PHP, never reimplemented in Python.
- Existing tools are reused before new ones are written: tree-sitter, `php -l`, Xdebug, `php -S`, language servers, git, `gh` and `tea`, Composer.
- The user manual documents divide only. It links to Div's documentation instead of copying it.
- divide's own glyphs stay ASCII or CP437 and fixed width, with no Nerd Fonts and no wide or emoji characters.
- Undecided directions are described as undecided. The documentation does not present a direction as a feature, or one architectural option as chosen.

## 9. Generators, orchestration and MCP

### 9.1 Orchestration

A single generation is data + template → output. A real generator may need
more: several stages, outputs that feed later stages, intermediate
representations, dependencies, validation between steps, related artifacts
produced together. That orchestration belongs to the project, written as
its developer chooses. Runner Flows are one way, and divide edits, runs,
simulates and tests them; a plain PHP script is another. divide defines no
pipeline format, workflow language or project schema of its own.

### 9.2 CLI, API and MCP

Two kinds of MCP exist, and neither replaces the other:

- **A project's.** A project may expose a CLI, an HTTP API or an MCP server,
  written by its developer in PHP, with or without the Divengine libraries,
  and deployed without divide. There is no required structure for it. One
  case the ecosystem cares about is an MCP server with Div behind it, so
  that LLMs can generate code through it. divide should help develop such a
  server: start it, list its tools, call them with arguments, show the
  answers and debug the PHP behind them under Xdebug. That tooling is
  planned, not built.
- **divide's own.** It is built into divide, in Python, so that an LLM can
  use divide as an IDE. Options > MCP server (HTTP) and `divide --mcp PROJECT`
  (stdio) serve the IDE's design-time services for the open project (see
  section 7): the project's Div
  setup, the editor's checks, renders and the render trace. It is a
  development tool, not a generation API: it runs no generator, orchestrates
  nothing and is not meant to be deployed. It works on the project's files
  and on text passed to it; connecting it to a running divide (open editors,
  unsaved buffers, the active template) is not built. Which further tools it
  should offer is not decided.

Otherwise divide's command line opens the IDE.

### 9.3 AI coding agents

divide is meant to complement AI coding agents (Claude Code, Codex, OpenCode
and others), not to be one. An agent should not have to write large amounts
of predictable, repetitive code when a validated generator can produce it:
the agent can interpret requirements, build models, choose generators or help
develop new ones in divide, and use deployed generators through the
interfaces they implement. Less repeated output, fewer tokens and less
variation between runs are motivations, not measured results, and a
generator's output is not correct merely because it is reproducible.

## 10. Scope and quality ranges

In scope: a single-user IDE in the terminal for developing generators with
the Divengine ecosystem, one project folder at a time (or files on their
own), git through the system's own `git`. Out of scope: running generators in
production, and defining what a generator is (section 2). Out of scope for now:
multi-root workspaces, collaborative editing, a plug-in marketplace.

Quality ranges are detailed in the [supplementary specification](supplementary-specification.md):
responsiveness while typing, modest memory use, and behaviour that is the
same in every terminal.

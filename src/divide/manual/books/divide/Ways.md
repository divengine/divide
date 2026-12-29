# Ways

**Tools > Ways...** lists the control points of a project that uses [Divengine Ways](https://github.com/divengine/ways): its ways, the controllers they run, its hooks and its rules. divide reads them from the project's PHP files without running anything, so the list is what the code says. Ways that only exist once the program runs (built in a loop, or in a file included through a computed path) are for the debugger: **Debug > Divengine libraries** shows what a run registered (see [[Debugging PHP]]).

![Tools > Ways: the ways, controllers, hooks and rules of a small project, with one way unfolded](images/ways.png)

## What it lists

- **Ways.** Each `ways::listen(...)`, and each `#listen` or `#listen@Method` comment of a controller, with:
  - its methods: `GET`, `POST`, `POST|PUT` for `post-put://...`, `any` for a pattern without a scheme (it answers the request's own method);
  - the pattern as written;
  - the controller: `home@Contact`, `home` (its `Run` method), `closure`, or a callable as written;
  - its id, when it is not the controller's (`#hello`), and its rules in brackets.

  A pattern computed at run time, such as `API_PREFIX . "/status"`, is shown as written, with `?` for its method and *(dynamic)*.
- **Controllers.** The classes that declare themselves with Ways' comment properties (`#id = home`, `#listen = /home`), read as `ways::register` reads them. After each one, the `ways::register(...)` that names it, or *not registered*.
- **Hooks.** Each `ways::hook(...)`: its moment (*before include*, *before run*, *before output*, *after run*) and its controller.
- **Rules.** Each `ways::rule(...)`.
- **Registered files not found.** A `ways::register(...)` whose file is not in the project.

divide recognises the class as `ways`, `\divengine\ways`, or a name given by `use divengine\ways as W`. It leaves out `vendor/`, `node_modules/` and hidden folders.

## Going to the code

| Key | |
|---|---|
| **Enter** / double click | on a way, its controller's code: the closure, or the method of a registered class. When the code is not known (a controller divide did not find), the place where the way is listened. On a controller, a hook or a rule, where it is written. |
| **Space**, **Right**, **Left** | unfold a way to its two places, *listened at* (or *declared at*, for a comment) and *code*, and fold it again; fold or unfold a group |
| **Ctrl+R** | read the project again |
| typing | the filter line keeps the rows that contain what you type (see [[The Desktop#filtering-a-list-or-a-tree]]) |

When a way names a method its class does not have, such as `home@About` without an `About` method, its *code* row says *method not found* and goes to the class's file.

# Data Files

`.json` files (and `.dialect` files) are **Div JSON**: everything Div's `jsonDecode()` accepts. That is JSON plus:

- references as values: `"author": $site.owner`;
- single quotes, unquoted keys, trailing commas;
- comments.

![the data as a tree: folding, a value edited, only that value changed in the JSON](images/data.gif)

## As code

The editor highlights keys, strings, numbers, constants and references, and validates as you type: an error is painted in place and the status line says `JSON [!] line 6, col 47: unexpected 'r', expected a value`. When everything is fine it says `JSON ok`, and how many references the file uses.

![a JSON error while typing](images/data-code.png)

## As a tree

**Ctrl+T** turns the same buffer into a tree. From a template, Ctrl+T opens the tree of its data file (creating `page.json` if it does not exist yet). Ctrl+T again goes back to the code.

![the data tree](images/data-tree.png)

| Key | |
|---|---|
| **Enter** | edit the item: key, type, value |
| **Ins** | add an item: inside an object or array, or after a plain value |
| **Del** | delete the item |
| **Ctrl+↑ / Ctrl+↓** | move the item up / down |
| **Ctrl+Z / Ctrl+Y** | undo / redo (through the code editor's history) |
| **F2** | save |

The edit dialog lets you change the type as well as the value: String, Number, True, False, Null, Reference, Object, Array.

![editing an item](images/data-tree-edit.png)

The tree and the code are one buffer: typing in the code rebuilds the tree (while the JSON is broken, the last good tree stays and editing is refused until it is fixed), and every tree edit is one edit of the code (Ctrl+Z takes it back). **Enter** changes only that item in the code: its value, and its key if you renamed it; the rest stays as you wrote it, comments and layout included. Adding, deleting and moving rewrite the code as standard JSON, keeping references bare; if the file uses comments, single quotes or unquoted keys, which a rewrite would drop, divide asks first.

## Against a JSON Schema

A generator's model (`model/package_info.json`) is JSON that the generator validates when the Flow runs: a type that does not exist is found only then. Give the model a [JSON Schema](https://json-schema.org/) and divide checks it as you type:

```json
{"schemas": {"model/*.json": "schemas/model.schema.json"}}
```

That is `.div/schemas.json`, in the project. Each pattern is relative to the project, with `/`: `*` and `?` stay inside a folder, and `**/` crosses any number of folders. The first pattern that matches a file names its schema, a path relative to the project. A file can also name its own schema with `"$schema"`, as a path relative to the file. That one comes first, and a `"$schema"` that is a URL is left to the patterns.

When the typing pauses, divide validates the file against its schema, in the draft the schema names (2020-12 by default). Each problem is marked on its value, with its path, and the [[Messages window|Checking Templates]] lists it:

```
model/package_info.json(9,39): Error: fields[3].type: 'integer' is not one of ['string', 'int', 'float', 'bool']
```

**Alt+F9** checks at once, and **Alt+F8** goes to the next problem. Saving a schema or `.div/schemas.json` checks the open JSON files again. `.div/schemas.json` is checked as you edit it too: a pattern that is absolute or goes out of the project, or a schema that does not exist.

The schema also completes the file as you type:

- Type `"` where a key goes and the list offers the object's properties, each with its type and *required*. Keys the object already has are left out.
- Type `"` where a value goes, or start a word there, and the list offers the values the schema allows: those of an `enum` or a `const`, and `true`, `false` and `null` when the type allows them.
- **Ctrl+Space** opens the list anywhere and writes the quotes for you.
- It works while the text is not valid JSON yet, and follows `$ref`, `allOf`, `anyOf`, `oneOf`, `items` and `patternProperties`.
- A file over 64 KiB is completed only on Ctrl+Space.

See also [[Completion|Completion#json-files-with-a-schema]].

What it reads, and what it does not:

- Only the project's files, each up to 1 MiB. A schema outside the project, through a link too, is refused, and nothing is written.
- A `$ref` to another file of the project is read. A `$ref` to a URL is never fetched: a problem says it does not resolve.
- A schema that is missing, is not JSON or is not a valid JSON Schema is one problem. It appears on the file's `"$schema"`, or on its first line when `.div/schemas.json` names the schema. A file that is not valid JSON gets its syntax error.
- `format` is not checked. A JSON file with no schema, or outside the project, is not checked.

The generator's own validation stays: the schema is what divide checks while you edit. The example generator (`examples/generator`) has one, `schemas/model.schema.json`, for the files in `model/`.

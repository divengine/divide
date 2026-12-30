# Nodes

**Tools > Nodes...** shows the [Divengine Nodes](https://github.com/divengine/nodes) databases of a project: their schemas, their nodes and Nodes' own files (statistics, references, the full-text index, the orders). It lets you edit a node. divide reads the files directly and does not run the program's PHP.

![Tools > Nodes: a database with its schemas, the files of Nodes of one schema unfolded (its index and its order by age), and a contact open as JSON](images/nodes.png)

## How Nodes stores its data

A Nodes database is a folder, the one its program gives as `DIV_NODES_ROOT`. Inside it:

- **Schemas.** Each schema is a folder, and schemas can nest: `contacts/archived` is a schema inside `contacts`.
- **Nodes.** Each node is a file named by its id, holding PHP's `serialize($node)`.
- **Nodes' own files**, next to the nodes, also serialized:
  - `.stats`: the schema's count of nodes.
  - `.references`: its links to other schemas.
  - `<id>.idx`: for each node, the places where it is indexed.
  - `.index/`: the full-text index, with a folder per letter of each word, so `peter` is `.index/p/e/t/e/r/`.
  - `.order/<tag>/`: an order, a list linked from `.first` to `.last` by `next` and `previous`.

## What it lists

- **Databases.** divide finds them by looking for folders whose subfolders are schemas: a schema has a `.stats` or a `.references` file. It leaves out `vendor/`, `node_modules/` and hidden folders.
- **Schemas.** Each one shows its number of nodes and its references, such as `contacts (3)  company -> companies`.
- **Nodes' files** of each schema, folded at first:
  - `.stats` with its count, and `.references`;
  - each node's `.idx` and how many places it is indexed in;
  - `.index` with its words, and under each word the nodes that have it;
  - each order, `.order/<tag>`, with its entries in their order (value and node), following `next` from `.first`.
- **Nodes**, by id.

## Viewing and editing

| Key | |
|---|---|
| **Enter** / double click | on a node, it opens as JSON in a window of its own, to the right of the tree. On one of Nodes' files, it opens as JSON, read-only. |
| **Ctrl+U** | the node or file **as it is stored**: the `serialize()` text of its file, read-only. A NUL byte, which PHP writes in the name of a private or protected property, is shown as `\0`. Ctrl+U works on the tree and in a node's window. |
| **Ctrl+E** | the **relations** of the database under the cursor, drawn from its references (see [Relations](#relations) below) |
| **F2** | in a node's window, writes the node back to its file |
| **Space**, **Right**, **Left** | unfold and fold a schema, a group or an order |
| **Ctrl+R** | read the databases again |
| typing | the filter line keeps the rows that contain what you type (see [[The Desktop#filtering-a-list-or-a-tree]]) |

![A node as it is stored: the serialize() text of its file, beside the tree](images/nodes_stored.png)

The JSON is a view of the stored value:
- PHP arrays with keys 0, 1, 2... in order are JSON lists, and other arrays are objects.
- Numbers, strings, booleans and null are themselves.
- An object appears with its class under `"@class"`. A private property's name starts with `-Class-`, a protected one's with `#`.

**What F2 writes.** F2 serializes the JSON as PHP's `serialize()` would and writes it to the node's file:
- It takes Nodes' own lock first, the same lock Nodes takes for a node, so a program that is using the database is not overwritten while it writes.
- The file is replaced in one step.
- If another program changed the node since you opened it, divide asks before overwriting it.

**What it does not write:**
- A node holding a PHP object, an enum or a reference opens read-only: rewriting it from JSON would change it.
- Nodes' own files are read-only.
- An edit made in divide does not run the program's triggers or indexers, which only exist while the program runs. So the full-text index and the orders are not updated: the program updates them the next time it writes the node, or when it rebuilds its index.

**Save as** writes a copy of the window's text to a file; the node stays where it was.

## Relations

**Ctrl+E** draws the relations of the database under the cursor in a read-only window beside the tree. A relation is a Nodes reference: `addReference` says that a property of a schema's nodes holds the ids of another schema's nodes, and Nodes writes it in the `.references` file of both schemas. divide reads those files, so the drawing shows what Nodes itself will enforce.

![Tools > Nodes, Ctrl+E: the orders of a shop point to its customers and its products; the notes are in no reference](images/nodes_relations.png)

Each reference is drawn as two boxes:
- On the left, the schema whose nodes point, with its fields. The property that holds the id is marked with `*`.
- On the right, the schema the ids belong to, starting with `(id)`, and an arrow from the property to it.
- Above the arrow, what a rename of the node pointed to does (`update_cascade`): **follows** means Nodes updates the property in the nodes that point to it.
- Below the arrow, what its deletion does (`delete_cascade`): **cascade** deletes the nodes that point to it, **set null** keeps them with the property set to null.

Some details:
- The fields are those of the stored nodes, from a sample of each schema, so a schema with no nodes shows only `(id)`.
- A property named by a reference but held by no node yet is still drawn and marked.
- A schema a reference names that does not exist reads **not found**.
- The schemas that are in no reference are listed after the drawing.
- Pressing Ctrl+E again draws the relations again from the files.

## Writing PHP with Nodes

In a PHP file that uses Nodes (it names `divengine\nodes`), the editor knows Nodes' calls. It reads the code and runs nothing.

![Writing PHP with Nodes: the warning on a before-add trigger that returns nothing, and the fields of the stored contacts offered in a where](images/nodes-editor.png)

**Warnings**, next to PHP's own errors (see [[Editing PHP]]):

- **A before-add trigger that returns nothing.** Nodes saves what a `DIV_NODES_TRIGGER_BEFORE_ADD` trigger returns, and takes nothing (null) as a refusal: every `addNode` is cancelled without an error, and returns `DIV_NODES_ROLLBACK_TRANSACTION`. divide marks the `function` of such a trigger. Return the node, changed or not, or `DIV_NODES_ROLLBACK_TRANSACTION` to refuse it.
- **A `where` that is empty or not PHP.** In `getNodes`, `getCount`, `delNodes` and `getRecursiveNodes`, Nodes replaces each `{field}` of the `where` with the node's value and runs the text with `eval()`, so a mistake there only shows when the program runs. divide checks the text as Nodes will run it. A `where` built with variables (`"{id} == '$x'"`) is not checked.

**Completion** inside a string (Ctrl+Space, or as you type), before the language server's:

- **Schemas**, from the project's databases: in `new nodes('...')`, in the schema argument of `addNode`, `getNode`, `setNode`, `getNodes` and the other calls that take one, and in `schema` and `foreign_schema` of `addReference`.
- **Keys** of the parameters of `getNodes`, `getCount` and `delNodes` (`where`, `order`, `order_asc`, `offset`, `limit`, `fields`) and of `addReference` (`schema`, `property`, `foreign_schema`, `update_cascade`, `delete_cascade`), with what each one does.
- **Fields**, after `{` in a `where` and as the `order`: the fields of the nodes stored in that schema, and `{id}`. The schema is the call's own schema argument, or the one its object was made with in the same file (`$db = new nodes('contacts')`). The fields come from the nodes on disk, so a new schema with no nodes offers none.

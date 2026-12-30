"""A Divengine Nodes database read and edited from its files (divide.run.nodesdb)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from divide.run import nodesdb, phpser

PHP = shutil.which("php")
NODES_PHP = os.environ.get("DIVIDE_NODES_PHP", "")  # Nodes' src/nodes.php, for the checks with Nodes itself


def make_db(root: Path) -> Path:
    """The files Nodes 3 writes for: contacts (peter, ana), contacts/archived (old), companies (acme)."""
    db = root / "app" / "data"
    for schema, nodes in {"contacts": {"peter": {"name": "Peter", "age": 25}, "ana": {"name": "Ana", "tags": ["a", "b"]}},
                          "contacts/archived": {"old": {"name": "Old"}},
                          "companies": {"acme": {"name": "Acme"}}}.items():
        folder = db / schema
        folder.mkdir(parents=True)
        (folder / ".stats").write_bytes(phpser.dumps({"count": len(nodes)}))
        for node_id, value in nodes.items():
            (folder / node_id).write_bytes(phpser.dumps(value))
    ref = {"schema": "contacts", "foreign_schema": "companies", "update_cascade": True, "delete_cascade": True,
           "property": "company"}
    for schema in ("contacts", "companies"):
        (db / schema / ".references").write_bytes(phpser.dumps([ref]))
    (db / "contacts" / "peter.idx").write_bytes(b"N;")  # an index file of a node, not a node
    (db / "contacts" / ".index").mkdir()
    (root / "vendor" / "x" / "data" / "s").mkdir(parents=True)
    (root / "vendor" / "x" / "data" / "s" / ".stats").write_bytes(b"N;")
    return db


def test_finds_the_database_and_its_schemas(tmp_path):
    db = make_db(tmp_path)
    assert nodesdb.find_databases(tmp_path) == [db]  # vendor/ is skipped
    tree = nodesdb.schemas(db)
    assert [s.path for s in tree.children] == ["companies", "contacts"]
    contacts = tree.children[1]
    assert contacts.nodes == ["ana", "peter"]
    assert [s.path for s in contacts.children] == ["contacts/archived"]
    assert contacts.children[0].nodes == ["old"]
    assert nodesdb.read_special(db, "contacts", ".stats") == {"count": 2}
    assert nodesdb.read_special(db, "contacts", ".references")[0]["foreign_schema"] == "companies"


def test_reads_and_writes_a_node(tmp_path):
    db = make_db(tmp_path)
    assert nodesdb.read_node(db, "contacts", "peter") == {"name": "Peter", "age": 25}
    nodesdb.write_node(db, "contacts", "peter", {"name": "Peter", "age": 26, "email": "p@x"})
    assert nodesdb.read_node(db, "contacts", "peter") == {"name": "Peter", "age": 26, "email": "p@x"}
    assert not (db / "contacts" / "peter.lock").exists()  # the lock file is removed, as Nodes does
    assert sorted(p.name for p in (db / "contacts").iterdir() if p.name.startswith(".peter"))  == []


def test_what_is_not_written(tmp_path):
    db = make_db(tmp_path)
    (db / "contacts" / "obj").write_bytes(b'O:7:"Contact":1:{s:4:"name";s:1:"X";}')
    with pytest.raises(nodesdb.NodesError):
        nodesdb.write_node(db, "contacts", "obj", {"name": "Y"})  # a PHP object stays as it is
    with pytest.raises(nodesdb.NodesError):
        nodesdb.write_node(db, "contacts", "nobody", {})  # no such node
    with pytest.raises(nodesdb.NodesError):
        nodesdb.write_node(db, "../..", "x", {})
    with pytest.raises(nodesdb.NodesError):
        nodesdb.read_node(db, "contacts", ".stats")


def test_a_node_changed_meanwhile_is_not_overwritten(tmp_path):
    db = make_db(tmp_path)
    read = nodesdb.read_raw(db, "contacts", "peter")
    (db / "contacts" / "peter").write_bytes(phpser.dumps({"name": "Pedro"}))  # another program
    with pytest.raises(nodesdb.NodeChanged):
        nodesdb.write_node(db, "contacts", "peter", {"name": "P"}, expected=read)
    assert nodesdb.read_node(db, "contacts", "peter") == {"name": "Pedro"}
    written = nodesdb.write_node(db, "contacts", "peter", {"name": "P"}, expected=None)
    assert written == nodesdb.read_raw(db, "contacts", "peter")


@pytest.mark.skipif(os.name == "nt", reason="flock")
def test_waits_for_the_lock_of_another_program(tmp_path):
    import fcntl
    db = make_db(tmp_path)
    lock = db / "contacts" / "peter.lock"
    with open(lock, "a+b") as other:
        fcntl.flock(other.fileno(), fcntl.LOCK_EX)
        with pytest.raises(nodesdb.NodesError, match="locked"):
            nodesdb.write_node(db, "contacts", "peter", {"name": "P"}, wait=0.3)
    assert nodesdb.read_node(db, "contacts", "peter")["name"] == "Peter"
    assert lock.exists()  # someone else's lock file is left


@pytest.mark.skipif(PHP is None or not Path(NODES_PHP).is_file(), reason="php and DIVIDE_NODES_PHP needed")
def test_with_nodes_itself(tmp_path):
    script = tmp_path / "db.php"
    script.write_text(f'''<?php
define("DIV_NODES_ROOT", __DIR__ . "/data/");
include {json.dumps(NODES_PHP)};
$db = new divengine\\nodes("contacts");
if ($argv[1] == "make") {{
    $db->addNode(["name" => "Peter", "age" => 25], "peter");
    $db->addSchema("contacts/archived");
    $db->addNode(["name" => "Old"], "old", "contacts/archived");
}} else {{
    $ids = $db->getIds();  // before getNode: Nodes 3.0 lists its own peter.lock while it holds it
    echo json_encode([$db->getNode("peter"), $ids, $db->getStats()]);
}}
''')
    subprocess.run([PHP, str(script), "make"], check=True, timeout=30)
    db = tmp_path / "data"
    assert nodesdb.find_databases(tmp_path) == [db]
    assert nodesdb.read_node(db, "contacts", "peter") == {"name": "Peter", "age": 25}
    nodesdb.write_node(db, "contacts", "peter", {"name": "Peter", "age": 26, "tags": ["x"], "7": "seven"})
    out = subprocess.run([PHP, str(script), "read"], check=True, timeout=30, capture_output=True, text=True).stdout
    node, ids, stats = json.loads(out)
    assert node == {"name": "Peter", "age": 26, "tags": ["x"], "7": "seven"}
    assert ids == ["peter"] and stats == {"count": 1}


async def test_the_nodes_window_opens_edits_and_saves_a_node(tmp_path):
    import waiting
    from divide.app import Divide
    from divide.ui.nodes import NodeWindow

    db = make_db(tmp_path)
    (db / "contacts" / "obj").write_bytes(b'O:7:"Contact":1:{s:4:"name";s:1:"X";}')
    app = Divide(tmp_path, [])
    async with app.run_test(size=(120, 40)) as pilot:
        await waiting.until(pilot, lambda: app.project_window() is not None, what="the project window")
        window = await app.open_nodes()
        await waiting.until(pilot, lambda: app.active_window() is window, what="the Nodes window on top")
        await waiting.until(pilot, lambda: window.frame is not None and window.frame.title == "Nodes: 1",
                            what="the title on the frame")
        assert window.lines[:3] == ["Database app/data", "  companies (1)", "  contacts (3)  company -> companies"]
        window.nodes_tree.cursor_line = 2
        await pilot.press("right")
        await waiting.until(pilot, lambda: "    peter" in window.lines, what=lambda: f"the contacts unfolded: {window.lines}")
        window.nodes_tree.cursor_line = window.lines.index("    peter")
        await pilot.press("enter")
        await waiting.until(pilot, lambda: isinstance(app.active_editor(), NodeWindow), what="the node's window")
        node = app.active_editor()
        assert node.title == "Nodes: contacts/peter" and not node.dirty
        assert json.loads(node.editor.text) == {"name": "Peter", "age": 25}
        node.editor.load_text('{"name": "Peter", "age": 30}\n')
        assert node.dirty
        assert await app.save(node)
        assert not node.dirty
        assert nodesdb.read_node(db, "contacts", "peter") == {"name": "Peter", "age": 30}
        other = await app.open_node(db, "contacts", "obj")
        assert other.editor.read_only and "read-only" in other.title
        assert json.loads(other.editor.text) == {"@class": "Contact", "name": "X"}

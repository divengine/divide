"""The relations of a Nodes database drawn in ASCII (divide.run.nodesdiagram) and Ctrl+E in Tools > Nodes."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from divide.run import nodesdb, nodesdiagram, phpser

PHP = shutil.which("php") or "php"
NODES_PHP = os.environ.get("DIVIDE_NODES_PHP", "")


def node(folder: Path, node_id: str, value: object) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / node_id).write_bytes(phpser.dumps(value))


def make_shop(root: Path) -> Path:
    db = root / "data"
    node(db / "shop/customers", "ada", {"name": "Ada", "email": "ada@example.com"})
    node(db / "shop/products", "pen", {"sku": "pen", "price": 2})
    node(db / "shop/orders", "o1", {"customer": "ada", "product": "pen", "qty": 2})
    node(db / "shop/notes", "n1", {"text": "hi"})
    customer = {"schema": "shop/orders", "foreign_schema": "shop/customers", "update_cascade": True,
                "delete_cascade": True, "property": "customer"}
    product = {"schema": "shop/orders", "foreign_schema": "shop/products", "update_cascade": True,
               "delete_cascade": False, "property": "product"}
    # Nodes keeps a reference in both schemas
    (db / "shop/orders/.references").write_bytes(phpser.dumps([customer, product]))
    (db / "shop/customers/.references").write_bytes(phpser.dumps([customer]))
    (db / "shop/products/.references").write_bytes(phpser.dumps([product]))
    for schema in ("shop/customers", "shop/products", "shop/orders", "shop/notes"):
        (db / schema / ".stats").write_bytes(phpser.dumps({"count": 1}))
    return db


def test_references_once_each_and_fields(tmp_path):
    db = make_shop(tmp_path)
    # shop has only subschemas, so none of Nodes' files: the references tell where the root is
    assert nodesdb.find_databases(tmp_path) == [db]
    refs = nodesdb.references(db)
    assert [(r.schema, r.property, r.foreign_schema, r.delete_cascade) for r in refs] == [
        ("shop/orders", "customer", "shop/customers", True), ("shop/orders", "product", "shop/products", False)]
    assert nodesdb.fields(db, "shop/orders") == ["customer", "product", "qty"]


def test_the_drawing(tmp_path):
    text = nodesdiagram.render(make_shop(tmp_path), "data")
    lines = text.splitlines()
    assert lines[0] == "Relations of the database data"
    arrow = next(line for line in lines if "customer *" in line)
    assert arrow.index("| customer *") == 0 and arrow.endswith("-->| (id)                 |")
    assert "rename: follows" in lines[lines.index(arrow) - 1]
    assert "delete: cascade" in lines[lines.index(arrow) + 1]
    product = next(line for line in lines if "product *" in line)
    assert "delete: set null" in lines[lines.index(product) + 1]
    assert lines[-1] == "  shop/notes  (1 node)"
    assert "In no reference:" in lines


def test_no_references(tmp_path):
    db = tmp_path / "data"
    node(db / "contacts", "peter", {"name": "Peter"})
    (db / "contacts/.stats").write_bytes(phpser.dumps({"count": 1}))
    text = nodesdiagram.render(db)
    assert "No references" in text and "  contacts  (1 node)" in text


def test_a_property_no_node_has_yet_and_a_missing_schema(tmp_path):
    db = tmp_path / "data"
    node(db / "orders", "o1", {"qty": 1})
    (db / "orders/.references").write_bytes(phpser.dumps([{"schema": "orders", "foreign_schema": "gone",
                                                            "property": "customer"}]))
    text = nodesdiagram.render(db)
    assert "| customer *" in text and "gone  (not found)" in text


@pytest.mark.skipif(not Path(NODES_PHP).is_file(), reason="DIVIDE_NODES_PHP (Nodes' src/nodes.php) needed")
def test_with_nodes_itself(tmp_path):
    script = tmp_path / "make.php"
    script.write_text(f'''<?php
define("DIV_NODES_ROOT", __DIR__ . "/data/");
include {json.dumps(NODES_PHP)};
$db = new divengine\\nodes("shop/orders");
$db->addSchema("shop/customers");
$db->addNode(["name" => "Ada"], "ada", "shop/customers");
$db->addNode(["customer" => "ada", "qty" => 2], "o1");
$db->addReference(["property" => "customer", "foreign_schema" => "shop/customers", "delete_cascade" => false]);
''')
    subprocess.run([PHP, str(script)], check=True, timeout=30)
    refs = nodesdb.references(tmp_path / "data")
    assert [(r.schema, r.property, r.foreign_schema, r.delete_cascade) for r in refs] == [
        ("shop/orders", "customer", "shop/customers", False)]
    assert "| customer *" in nodesdiagram.render(tmp_path / "data")


async def test_ctrl_e_in_the_nodes_window(tmp_path):
    import waiting
    from divide.app import Divide

    make_shop(tmp_path)
    app = Divide(tmp_path, [])
    async with app.run_test(size=(140, 40)) as pilot:
        await waiting.until(pilot, lambda: app.project_window() is not None, what="the project window")
        window = await app.open_nodes()
        await waiting.until(pilot, lambda: app.active_window() is window, what="the Nodes window on top")
        await pilot.press("ctrl+e")
        await waiting.until(pilot, lambda: getattr(app.active_editor(), "view", "") == "relations",
                            what="the relations window")
        view = app.active_editor()
        assert view.editor.read_only and "customer *" in view.editor.text
        assert view.display_name == "Nodes: relations of data"

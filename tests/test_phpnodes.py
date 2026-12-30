"""Help with Divengine Nodes while writing PHP (divide.lang.phpnodes)."""

from __future__ import annotations

from divide.lang import phpnodes
from divide.run import phpser

HEAD = "<?php\nuse divengine\\nodes;\n$db = new nodes('contacts');\n"


def at(text: str, mark: str = "|") -> tuple[str, int]:
    return text.replace(mark, ""), text.index(mark)


def labels(result) -> list[str]:
    return [item.label for item in result.items] if result is not None else []


def test_a_before_add_trigger_that_returns_nothing():
    text = HEAD + ("$db->addTrigger(DIV_NODES_TRIGGER_BEFORE_ADD, function ($node, $id) {\n"
                   "    $node['code'] = strtoupper($id);\n});\n"
                   "$db->addTrigger(DIV_NODES_TRIGGER_BEFORE_ADD, function ($node) {\n"
                   "    if ($node['price'] <= 0) { return DIV_NODES_ROLLBACK_TRANSACTION; }\n    return $node;\n});\n"
                   "$db->addTrigger(DIV_NODES_TRIGGER_AFTER_ADD, function ($node) { echo 1; });\n"
                   "$db->addTrigger(DIV_NODES_TRIGGER_BEFORE_ADD, fn($node) => $node);\n"
                   "$db->addTrigger(DIV_NODES_TRIGGER_BEFORE_ADD, function ($node) {\n"
                   "    $f = function () { return 1; };\n});\n")
    found = phpnodes.check(text)
    assert [(text[d.start:d.end], text.count("\n", 0, d.start) + 1, d.severity) for d in found] == [
        ("function", 4, "warning"), ("function", 13, "warning")]
    assert "every addNode is cancelled" in found[0].message


def test_a_where_that_is_not_php():
    text = HEAD + ("$a = $db->getNodes(['where' => '{age} > 30 &&', 'limit' => 3]);\n"
                   "$b = $db->getNodes(['where' => '{age} > 30 && {name} != \"x\"']);\n"
                   "$c = $db->getCount(['where' => '']);\n"
                   "$d = $db->delNodes(['where' => \"{id} == '$x'\"]);\n")  # interpolated: not checked
    found = phpnodes.check(text)
    assert [(text[d.start:d.end], d.severity) for d in found] == [("'{age} > 30 &&'", "error"), ("''", "error")]


def test_nothing_without_nodes():
    assert phpnodes.check("<?php\n$x->addTrigger(DIV_NODES_TRIGGER_BEFORE_ADD, function () {});\n") == []
    assert phpnodes.complete(*at("<?php\n$x->getNode(1, '|');\n"), ["a"], lambda s: []) is None


def test_schemas_where_nodes_takes_one():
    schemas = ["contacts", "contacts/archived", "companies"]
    for code in ("new nodes('c|')", "$db->addNode($n, 'id', 'c|')", "$db->getNode('id', 'c|')",
                 "$db->getNodes([], 'c|')", "$db->addReference(['foreign_schema' => 'c|'])"):
        text, offset = at(HEAD + f"$x = {code};\n")
        assert labels(phpnodes.complete(text, offset, schemas, lambda s: [])) == ["companies", "contacts", "contacts/archived"], code
    text, offset = at(HEAD + "$db->getNode('c|');\n")  # the id, not the schema
    assert phpnodes.complete(text, offset, schemas, lambda s: []) is None


def test_the_keys_of_queries_and_references():
    text, offset = at(HEAD + "$r = $db->getNodes(['o|' => 'age']);\n")
    assert labels(phpnodes.complete(text, offset, [], lambda s: [])) == ["order", "order_asc", "offset"]
    text, offset = at(HEAD + "$db->addReference(['|']);\n")
    assert labels(phpnodes.complete(text, offset, [], lambda s: [])) == list(phpnodes.REFERENCE_KEYS)


def test_fields_in_a_where_and_an_order():
    asked = []

    def fields(schema):
        asked.append(schema)
        return ["name", "age"]

    text, offset = at(HEAD + "$r = $db->getNodes(['where' => '{age} > 3 && {n|']);\n")
    result = phpnodes.complete(text, offset, [], fields)
    assert labels(result) == ["name"] and result.items[0].insert == "name}" and asked == ["contacts"]
    text, offset = at(HEAD + "$r = $db->getNodes(['where' => '{|'], 'companies');\n")
    assert labels(phpnodes.complete(text, offset, [], fields)) == ["id", "name", "age"] and asked[-1] == "companies"
    text, offset = at(HEAD + "$r = $db->getNodes(['order' => 'a|']);\n")
    assert labels(phpnodes.complete(text, offset, [], fields)) == ["age"]
    text, offset = at(HEAD + "$r = $db->getNodes(['where' => '{age} > |']);\n")  # outside a placeholder
    assert phpnodes.complete(text, offset, [], fields) is None


def test_the_project_s_schemas_and_fields(tmp_path):
    db = tmp_path / "data"
    for schema, nodes in {"contacts": {"peter": {"name": "P", "age": 2}}, "contacts/archived": {"old": {"gone": True}},
                          "companies": {"acme": {"name": "Acme", "country": "SR"}}}.items():
        (db / schema).mkdir(parents=True)
        (db / schema / ".stats").write_bytes(phpser.dumps({"count": len(nodes)}))
        for node_id, value in nodes.items():
            (db / schema / node_id).write_bytes(phpser.dumps(value))
    assert sorted(phpnodes.project_schemas(tmp_path)) == ["companies", "contacts", "contacts/archived"]
    assert phpnodes.project_fields(tmp_path, "contacts") == ["name", "age"]
    assert sorted(phpnodes.project_fields(tmp_path, None)) == ["age", "country", "gone", "name"]


async def test_in_the_editor(tmp_path, isolated_config):
    import json

    import waiting
    from divide.app import Divide

    (isolated_config / "divide").mkdir(exist_ok=True)
    (isolated_config / "divide" / "config.json").write_text(json.dumps({"lsp": {"php": "off"}}), encoding="utf-8")
    db = tmp_path / "data"
    (db / "contacts").mkdir(parents=True)
    (db / "contacts" / ".stats").write_bytes(phpser.dumps({"count": 1}))
    (db / "contacts" / "peter").write_bytes(phpser.dumps({"name": "Peter", "age": 25}))
    script = tmp_path / "index.php"
    script.write_text(HEAD + "$db->addTrigger(DIV_NODES_TRIGGER_BEFORE_ADD, function ($node) {\n    $node['x'] = 1;\n});\n"
                      "$all = $db->getNodes(['where' => '{a']);\n")
    app = Divide(tmp_path, [script])
    async with app.run_test(size=(120, 40)) as pilot:
        await waiting.until(pilot, lambda: app.active_editor() is not None, what="the file")
        ed = app.active_editor().editor
        await waiting.until(pilot, lambda: any("before-add trigger" in d.message for d in ed.diagnostics),
                            what=lambda: f"the trigger's warning: {ed.diagnostics}")
        ed.move_cursor((6, ed.document.get_line(6).index("{a") + 2))
        ed.action_complete()
        await waiting.until(pilot, lambda: ed.completing, what="the list of fields")
        assert [i.label for i in ed._popup.result.items] == ["age"]
        await pilot.press("enter")
        await waiting.until(pilot, lambda: "'{age}'" in ed.document.get_line(6), what=lambda: ed.document.get_line(6))

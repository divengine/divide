"""A JSON file completed from its JSON Schema (H6b): where a key or a value goes while the text is being
typed, the schema walked along that place ($ref, combinators, items), what is inserted, and the editor."""
import json
from pathlib import Path

from turboframe.testing import wait_for

from divide.run import schemas

SCHEMA = {
    "type": "object",
    "required": ["class", "fields"],
    "properties": {
        "class": {"type": "string"},
        "fields": {"type": "array", "items": {"$ref": "#/$defs/field"}},
        "mode": {"anyOf": [{"enum": ["fast", "safe"]}, {"$ref": "defs.json#/$defs/extra"}]},
        "pair": {"type": "array", "prefixItems": [{"enum": ["a"]}, {"type": "boolean"}]},
        "meta": {"type": "object", "patternProperties": {"^x-": {"enum": [1, 2]}}},
    },
    "additionalProperties": False,
    "$defs": {"field": {"type": "object", "required": ["name", "type"],
                        "properties": {"name": {"type": "string"}, "type": {"enum": ["string", "int"]},
                                       "nullable": {"type": ["boolean", "null"]}}}},
}


def project(tmp_path: Path, schema: object = SCHEMA) -> Path:
    (tmp_path / ".div").mkdir()
    (tmp_path / "schemas").mkdir()
    (tmp_path / "model").mkdir()
    (tmp_path / "schemas" / "model.schema.json").write_text(json.dumps(schema), encoding="utf-8")
    (tmp_path / "schemas" / "defs.json").write_text('{"$defs": {"extra": {"const": "auto"}}}', encoding="utf-8")
    (tmp_path / ".div" / "schemas.json").write_text(
        json.dumps({"schemas": {"model/*.json": "schemas/model.schema.json"}}), encoding="utf-8")
    return tmp_path


def labels(root: Path, text: str, explicit: bool = False, file: str = "model/m.json") -> list[str] | None:
    found = schemas.complete(root, root / file, text, len(text), explicit)
    return None if found is None else [c.label for c in found.items]


def test_the_place_of_the_cursor_in_text_being_typed():
    place = schemas._place('{"a": 1, "fields": [{"name": "x", "type": "st', 45)
    assert (place.path, place.role, place.prefix, place.quoted) == (("fields", 0, "type"), "value", "st", True)
    place = schemas._place('{"a": 1, "b', 11)
    assert (place.path, place.role, place.prefix, place.keys) == ((), "key", "b", frozenset({"a"}))
    text = '{"a": 1, "", "c": {"d": 2}, "e": 3}'
    place = schemas._place(text, 10)  # the keys after the cursor count too, not the nested one
    assert place.role == "key" and place.keys == frozenset({"a", "c", "e"})
    assert schemas._place('{"a": [1, {"b": tr', 18).path == ("a", 1, "b")
    assert schemas._place('{"a": 1 ', 8) is None  # after a value, before its comma
    assert schemas._place('{"a": "x\n, "b', 13).role == "key"  # a broken string ends at its line


def test_keys_where_a_key_goes_without_the_ones_written(tmp_path):
    root = project(tmp_path)
    assert labels(root, '{"') == ["class", "fields", "mode", "pair", "meta"]
    assert labels(root, '{"class": "A", "f') == ["fields"]
    assert labels(root, '{"fields": [{"name": "a", "') == ["type", "nullable"]  # through items and its $ref
    found = schemas.complete(root, root / "model/m.json", '{"', 2)
    assert [(c.insert, c.detail) for c in found.items[:2]] == [('class": ', "string, required"),
                                                               ('fields": ', "array, required")]
    assert labels(root, '{"class": "A", ') is None  # as typed, only inside a string
    assert labels(root, '{"class": "A", ', explicit=True) == ["fields", "mode", "pair", "meta"]
    found = schemas.complete(root, root / "model/m.json", '{"class": "A", ', 15, True)
    assert found.items[0].insert == '"fields": '


def test_values_from_enum_const_boolean_and_null(tmp_path):
    root = project(tmp_path)
    assert labels(root, '{"fields": [{"type": "') == ["string", "int"]
    assert labels(root, '{"mode": "') == ["fast", "safe", "auto"]  # anyOf, and a $ref to another file
    assert labels(root, '{"pair": ["a", ', explicit=True) == ["true", "false"]  # prefixItems
    assert labels(root, '{"meta": {"x-a": ', explicit=True) == ["1", "2"]  # patternProperties
    assert labels(root, '{"fields": [{"nullable": n') == ["null"]  # a word where a value goes
    text = '{"fields": [{"type": "i"}]}'
    found = schemas.complete(root, root / "model/m.json", text, text.index('i"') + 1)
    # its closing quote is there; "string" holds the "i" (after the ones that start with it)
    assert [(c.label, c.insert) for c in found.items] == [("int", "int"), ("string", "string")]
    found = schemas.complete(root, root / "model/m.json", '{"fields": [{"type": "', 22)
    assert found.items[0].insert == 'string"'


def test_no_schema_no_completion_and_only_the_projects_files(tmp_path):
    root = project(tmp_path)
    assert labels(root, '{"', file="other.json") is None  # no pattern names it
    assert labels(root, '{"', file=".div/schemas.json") is None
    outside = tmp_path.parent / "elsewhere.json"
    assert schemas.complete(root, outside, '{"', 2) is None
    own = '{"$schema": "../schemas/model.schema.json", "cl'  # its own $schema, while the text is broken
    assert labels(root, own, file="data/x.json") == ["class"]
    (tmp_path / "u").mkdir()
    url = project(tmp_path / "u", schema={"properties": {"a": {"$ref": "https://example.com/a.json"}}})
    assert labels(url, '{"a": ', explicit=True) == []  # a $ref to a URL is never fetched
    big = '{"class": "' + "x" * schemas.MAX_TYPED + '", "'  # the scan runs at each key: only when asked
    assert labels(root, big) is None and labels(root, big, explicit=True) == ["fields", "mode", "pair", "meta"]


async def test_the_editor_completes_a_model_from_its_schema(tmp_path):
    from divide.app import Divide

    root = project(tmp_path)
    model = root / "model" / "item.json"
    model.write_text("", encoding="utf-8")
    app = Divide(root, [model])
    async with app.run_test(size=(120, 40)) as pilot:
        ed = app.active_editor().editor
        await pilot.press("{", '"', "c")
        await wait_for(pilot, lambda: ed.completing, what="the list of keys")
        assert [c.label for c in ed._popup.items] == ["class"]
        await pilot.press("enter")
        await wait_for(pilot, lambda: ed.text == '{"class": ', what="the key inserted")
        for key in '"A", "fields": [{"type": "':
            await pilot.press(key if key != " " else "space")
        await wait_for(pilot, lambda: ed.completing, what="the enum's values")
        assert [c.label for c in ed._popup.items] == ["string", "int"]
        await pilot.press("down", "tab")
        await wait_for(pilot, lambda: ed.text.endswith('"type": "int"'), what="the value inserted")
        ed.text = "[]"
        await pilot.press("ctrl+@")  # Ctrl+Space where nothing is allowed: nothing to complete, no list
        await pilot.pause()
        assert not ed.completing

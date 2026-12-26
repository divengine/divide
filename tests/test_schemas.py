"""A JSON file checked against its JSON Schema (H6a): which schema, the problems and their places, the
limits (only the project's files, never a URL), .div/schemas.json's own check, and the editor's Messages."""
import json
from pathlib import Path

from turboframe.testing import wait_for

from divide.run import schemas

GENERATOR = Path(__file__).resolve().parents[1] / "examples" / "generator"
SCHEMA = {
    "type": "object",
    "required": ["class", "fields"],
    "properties": {
        "class": {"type": "string", "minLength": 1},
        "fields": {"type": "array", "items": {"$ref": "#/$defs/field"}},
    },
    "additionalProperties": False,
    "$defs": {"field": {"type": "object", "required": ["name", "type"],
                        "properties": {"name": {"type": "string"}, "type": {"enum": ["string", "int"]}},
                        "additionalProperties": False}},
}
MODEL = '{\n  "class": "Item",\n  "fields": [\n    {"name": "id", "type": "int"},\n    {"name": "n", "type": "string"}\n  ]\n}\n'


def project(tmp_path: Path, table: dict | None = None, schema: object = SCHEMA) -> Path:
    (tmp_path / ".div").mkdir()
    (tmp_path / "schemas").mkdir()
    (tmp_path / "model").mkdir()
    (tmp_path / "schemas" / "model.schema.json").write_text(json.dumps(schema), encoding="utf-8")
    (tmp_path / ".div" / "schemas.json").write_text(
        json.dumps({"schemas": table if table is not None else {"model/*.json": "schemas/model.schema.json"}}),
        encoding="utf-8")
    return tmp_path


def line_of(text: str, problem: schemas.Problem) -> int:
    return text.count("\n", 0, problem.start) + 1


def test_a_model_against_the_schema_of_its_pattern_with_each_problem_on_its_line(tmp_path):
    root = project(tmp_path)
    model = root / "model" / "item.json"
    ok = schemas.check(root, model, MODEL)
    assert ok is not None and ok.problems == [] and ok.source == ".div/schemas.json"
    assert ok.schema == root / "schemas" / "model.schema.json"
    bad = MODEL.replace('"type": "int"', '"type": "integer"').replace('"n", "type"', '"n", "size": 1, "type"')
    found = schemas.check(root, model, bad)
    assert [(line_of(bad, p), p.text) for p in found.problems] == [
        (4, "fields[0].type: 'integer' is not one of ['string', 'int']"),
        (5, "fields[1]: Additional properties are not allowed ('size' was unexpected)")]
    assert bad[found.problems[0].start:found.problems[0].end] == '"integer"'  # the value itself
    missing = schemas.check(root, model, '{"fields": []}')
    assert [p.text for p in missing.problems] == ["(root): 'class' is a required property"]


def test_which_schema_its_own_then_the_first_pattern_and_none_outside(tmp_path):
    root = project(tmp_path, {"model/**/*.json": "schemas/model.schema.json", "*.json": "nope.json"})
    nested = root / "model" / "a" / "b.json"
    assert schemas.check(root, root / "model" / "top.json", MODEL).schema is not None  # **/ is zero folders too
    assert schemas.check(root, nested, MODEL).problems == []
    assert schemas.check(root, root / "other" / "x.json", MODEL) is None  # * stays in its folder
    (root / "own.schema.json").write_text('{"required": ["mine"]}', encoding="utf-8")
    own = schemas.check(root, root / "model" / "x.json", '{"$schema": "../own.schema.json"}')
    assert own.source == "$schema" and [p.text for p in own.problems] == ["(root): 'mine' is a required property"]
    url = schemas.check(root, root / "model" / "x.json", '{"$schema": "https://json-schema.org/draft/2020-12/schema"}')
    assert url.source == ".div/schemas.json"  # a URL is not a file: the pattern decides
    outside = tmp_path.parent / f"{tmp_path.name}-out.json"
    assert schemas.check(root, outside, MODEL) is None


def test_only_the_projects_files_are_read_and_a_url_is_never_fetched(tmp_path):
    root = project(tmp_path, schema={"properties": {"a": {"$ref": "defs.json#/$defs/n"},
                                                    "b": {"$ref": "https://example.com/b.json"}}})
    (root / "schemas" / "defs.json").write_text('{"$defs": {"n": {"type": "integer"}}}', encoding="utf-8")
    model = root / "model" / "m.json"
    assert [p.text for p in schemas.check(root, model, '{"a": "x"}').problems] == ["a: 'x' is not of type 'integer'"]
    [remote] = schemas.check(root, model, '{"a": 1, "b": 2}').problems
    assert "https://example.com/b.json does not resolve" in remote.text and "never a URL" in remote.text
    [far] = schemas.check(root, model, '{"$schema": "../../escape.json"}').problems
    assert "outside the project" in far.text
    text = '{"$schema": "../schemas/gone.json"}'
    [gone] = schemas.check(root, model, text).problems
    assert gone.text == "schemas/gone.json does not exist" and text[gone.start:gone.end] == '"../schemas/gone.json"'


def test_a_bad_schema_or_bad_json_is_said_not_crashed(tmp_path):
    root = project(tmp_path, schema={"type": "nothing"})
    model = root / "model" / "m.json"
    [bad] = schemas.check(root, model, "{}").problems
    assert bad.text.startswith("Schema of .div/schemas.json: schemas/model.schema.json is not a valid JSON Schema")
    [syntax] = schemas.check(root, model, '{\n  "class": \n}').problems
    assert syntax.text == "Not valid JSON: Expecting value" and syntax.start == 14  # the "}" where a value was expected
    assert schemas.check(root, root / "unmapped.json", "{oops") is None


def test_the_projects_file_names_what_cannot_be_used(tmp_path):
    root = project(tmp_path)
    text = '{"schemas": {"/abs/*.json": "s.json", "../up/*.json": "s.json", "m/*.json": "nope.json", "k": 3}}'
    found = schemas.check(root, root / ".div" / "schemas.json", text)
    assert found.schema is None and [p.text for p in found.problems] == [
        "The pattern /abs/*.json must be relative to the project, with /",
        "The pattern ../up/*.json cannot go out of the project (..)",
        "nope.json does not exist",
        "The schema of k must be a path"]
    assert [p.text for p in schemas.check(root, root / ".div" / "schemas.json", "[]").problems] == [
        '"schemas" must be an object: a pattern of files -> the schema they follow']
    assert schemas.project_schemas(root) == [("model/*.json", "schemas/model.schema.json")]


def test_the_example_generators_model_follows_its_schema():
    model = GENERATOR / "model" / "package_info.json"
    text = model.read_text(encoding="utf-8")
    assert schemas.check(GENERATOR, model, text).problems == []
    found = schemas.check(GENERATOR, model, text.replace('"type": "int"', '"type": "integer"'))
    assert [p.text for p in found.problems] == ["fields[3].type: 'integer' is not one of ['string', 'int', 'float', 'bool']"]


async def test_the_editor_lists_a_models_problems_and_follows_its_schema(tmp_path):
    from divide.app import Divide

    root = project(tmp_path)
    model = root / "model" / "item.json"
    model.write_text(MODEL.replace('"type": "int"', '"type": "integer"'), encoding="utf-8")
    app = Divide(root, [model])
    async with app.run_test(size=(120, 40)) as pilot:
        win = app.active_editor()
        assert win is not None
        await wait_for(pilot, lambda: win.editor.diagnostics, what="the schema's problem")
        assert win.editor.checked and win.editor.schema_checked
        texts = [item.text for item in app.message_items()]  # what the Messages window lists
        assert any("item.json(4," in t and "fields[0].type: 'integer' is not one of" in t for t in texts), texts
        # The schema accepts it now: once saved, the open model looks again.
        schema = json.loads((root / "schemas" / "model.schema.json").read_text(encoding="utf-8"))
        schema["$defs"]["field"]["properties"]["type"]["enum"].append("integer")
        await app.open_file(root / "schemas" / "model.schema.json")
        other = app.active_editor()
        other.editor.text = json.dumps(schema)
        await app.save(other)
        await wait_for(pilot, lambda: not win.editor.diagnostics, what="the model checked again")
        assert win.editor.schema_checked

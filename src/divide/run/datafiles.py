"""The data file chosen for each template of a project, kept in ``.div/data-files.json``.

Run > Data file chooses the file a template renders with. Without a choice, Div's convention
applies: ``page.tpl`` takes ``page.json`` (:func:`divide.run.workbench.data_file`). A choice is
remembered here, so it holds when the project is opened again::

    {"templates": {"templates/dto.tpl": "fixtures/dto.json"}}

Both paths are relative to the project, with ``/``. Only paths: no data, nothing to run. A
template or data file outside the project is not remembered (the choice lasts for the session).

The file is read and changed one entry at a time, keeping every other entry and key as it is.
A file that is not valid JSON, or not this shape, is never overwritten: :func:`choose` refuses
and says why. An entry that is not two project paths is skipped when read, and kept in the file.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from divide.i18n import _

FILE = Path(".div") / "data-files.json"


@dataclass
class Choices:
    chosen: dict[Path, Path] = field(default_factory=dict)  # template -> data file, both absolute
    problems: list[str] = field(default_factory=list)


def relative(root: Path, path: Path) -> str | None:
    """``path`` as the file keeps it (relative to ``root``, with ``/``), None outside ``root``."""
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return None


def _inside(root: Path, text: object) -> Path | None:
    if not isinstance(text, str) or not text or text.startswith(("/", "\\")) or ":" in text:
        return None
    if ".." in text.replace("\\", "/").split("/"):
        return None
    path = (root / text).resolve()
    return path if relative(root, path) is not None else None


def _read(root: Path) -> tuple[dict, str | None]:
    """The file's JSON object ({} when there is none), or a problem."""
    path = root / FILE
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}, None
    except (OSError, UnicodeDecodeError) as e:
        return {}, _('{file}: cannot be read ({error})').format(file=FILE.as_posix(), error=e)
    try:
        value = json.loads(text)
    except ValueError as e:
        return {}, _('{file}: not valid JSON ({error})').format(file=FILE.as_posix(), error=e)
    if not isinstance(value, dict) or not isinstance(value.get("templates", {}), dict):
        return {}, _('{file}: expected {{"templates": {{"template": "data file"}}}}').format(file=FILE.as_posix())
    return value, None


def load(root: Path) -> Choices:
    value, problem = _read(root)
    choices = Choices(problems=[problem] if problem else [])
    for template, data in value.get("templates", {}).items():
        t, d = _inside(root, template), _inside(root, data)
        if t is None or d is None:
            choices.problems.append(_('{file}: skipped {template!r}: {data!r} (not two paths inside the project)')
                                    .format(file=FILE.as_posix(), template=template, data=data))
            continue
        choices.chosen[t] = d
    return choices


def _write(root: Path, value: dict) -> str | None:
    path = root / FILE
    text = json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    temporary = path.with_name(path.name + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_text(text, encoding="utf-8")
        os.replace(temporary, path)
    except OSError as e:
        return _('{file}: cannot be written ({error})').format(file=FILE.as_posix(), error=e)
    return None


def choose(root: Path, template: Path, data: Path | None) -> str | None:
    """Remembers ``data`` for ``template`` (``None``: forgets the choice, back to the convention).

    Returns a problem, or None once the file says so. Paths outside ``root`` are refused."""
    key = relative(root, template)
    if key is None:
        return _('{name} is outside the project: its data file is chosen for this session only').format(name=template.name)
    target = relative(root, data) if data is not None else None
    if data is not None and target is None:
        return _('{name} is outside the project: it is used for this session only').format(name=data.name)
    value, problem = _read(root)
    if problem:
        return problem + _(': not changed')
    templates = dict(value.get("templates", {}))
    if target is None:
        if key not in templates:
            return None
        del templates[key]
    elif templates.get(key) == target:
        return None
    else:
        templates[key] = target
    value = {**value, "templates": templates}
    return _write(root, value)


def moved(root: Path, old: Path, new: Path) -> str | None:
    """A file or folder of the project moved from ``old`` to ``new``: entries that name it follow."""
    value, problem = _read(root)
    if problem or not value.get("templates"):
        return problem
    o, n = relative(root, old), relative(root, new)
    if o is None:
        return None

    def follow(text: str) -> str | None:
        if text == o or text.startswith(o + "/"):
            return None if n is None else n + text[len(o):]
        return text

    templates: dict = {}
    for template, data in value["templates"].items():
        t = follow(template) if isinstance(template, str) else template
        d = follow(data) if isinstance(data, str) else data
        if t is not None and d is not None:
            templates[t] = d
    if templates == value["templates"]:
        return None
    return _write(root, {**value, "templates": templates})

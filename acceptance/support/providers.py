"""What the template data provider scenarios (AT-019 to AT-023, RT-005) share."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

TEMPLATE = "templates/dto.tpl"
SCRIPT = "tools/template-data.php"
SNAPSHOTS = Path(".div") / "data-snapshots"


def expected_dto(root: Path) -> str:
    """templates/dto.tpl as the generator itself renders it (lib/generator.php, its render()), with PHP
    started by the test: what a refresh and a render in divide must give."""
    code = ('require "lib/generator.php"; $m = "model/package_info.json"; '
            'echo generator\\render("dto.tpl", ["model" => $m, "dto" => json_decode(generator\\read($m), true)]);')
    return subprocess.run(["php", "-r", code], cwd=root, capture_output=True, text=True, check=True, timeout=60).stdout


def set_provider(root: Path, template: str = TEMPLATE, **provider) -> None:
    """The project's .div/data-files.json gives ``template`` this provider (written before divide opens)."""
    path = root / ".div" / "data-files.json"
    value = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"templates": {}}
    value["templates"][template] = {"provider": provider}
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")


def snapshots(root: Path) -> list[Path]:
    folder = root / SNAPSHOTS
    return sorted(p for p in folder.glob("*.json")) if folder.is_dir() else []


def snapshot(root: Path) -> dict | None:
    found = snapshots(root)
    return json.loads(found[0].read_text(encoding="utf-8")) if found else None


async def settled(pilot) -> None:
    """No progress box left: a finished one closes on a key or by itself."""
    from support.pilot import screen, until
    if "press any key" in screen(pilot.app):
        await pilot.press("escape")
    await until(pilot, lambda: "press any key" not in screen(pilot.app) and "Refreshing template data" not in screen(pilot.app)
                and "Rendering" not in screen(pilot.app), "the progress box to close")


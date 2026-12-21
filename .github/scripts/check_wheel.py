"""What a wheel of divide installs, checked in a clean environment (the package job of tests.yml).

    /tmp/clean/bin/python .github/scripts/check_wheel.py [CHECKOUT]

Run it with the clean environment's Python, from outside the checkout, so ``import divide`` finds the installed
package and nothing else. CHECKOUT (default: $GITHUB_WORKSPACE, else this script's repository) is only read for
what the wheel should hold:

- every file of src/divide that pyproject.toml's package-data names (the PHP helpers, the help books and their
  search indexes, the compiled catalogues), installed beside the package;
- the metadata: the license expression, the README as the description, the Python versions and the links.

Prints what it checked and exits 1 with the problems if any.
"""
from __future__ import annotations

import os
import sys
import tomllib
from importlib.metadata import metadata
from pathlib import Path


def expected(checkout: Path) -> set[str]:
    """The package-data files of the checkout, relative to src/divide."""
    project = tomllib.loads((checkout / "pyproject.toml").read_text(encoding="utf-8"))
    patterns = project["tool"]["setuptools"]["package-data"]["divide"]
    source = checkout / "src" / "divide"
    return {str(f.relative_to(source).as_posix()) for pattern in patterns for f in source.glob(pattern) if f.is_file()}


def problems(checkout: Path, installed: Path, meta) -> list[str]:
    found: list[str] = []
    if checkout.resolve() in installed.resolve().parents:
        found.append(f"divide was imported from the checkout ({installed}), not from the wheel")
    files = expected(checkout)
    if not files:
        found.append("pyproject.toml's package-data names no file of src/divide")
    found += [f"missing from the wheel: {name}" for name in sorted(files) if not (installed / name).is_file()]
    wanted = {"License-Expression": "GPL-3.0-or-later", "Requires-Python": ">=3.11",
              "Description-Content-Type": "text/markdown"}
    found += [f"metadata {key}: {meta.get(key)!r}, expected {value!r}" for key, value in wanted.items()
              if meta.get(key) != value]
    if not (meta.get("Description") or meta.get_payload() or "").lstrip().startswith("# divide"):
        found.append("metadata: the description is not the README")
    if not any(url.startswith("Repository, https://github.com/divengine/divide") for url in meta.get_all("Project-URL") or []):
        found.append("metadata: no Repository link")
    return found


def main(argv: list[str]) -> int:
    default = os.environ.get("GITHUB_WORKSPACE") or Path(__file__).resolve().parents[2]
    checkout = Path(argv[0] if argv else default)
    import divide
    installed = Path(divide.__file__).parent
    meta = metadata("divide")
    print(f"divide {meta['Version']} from {installed}: {len(expected(checkout))} package-data files expected")
    found = problems(checkout, installed, meta)
    for line in found:
        print(f"::error::{line}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

"""User settings in ``$XDG_CONFIG_HOME/divide/config.json`` (default ``~/.config``, on Windows too).

TurboFrame's ``JsonStore`` reads and writes it; this module is the store divide
hands to TurboFrame's components (any object with ``load()`` and ``save(dict)``).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from turboframe.config import JsonStore

store = JsonStore("divide", appdata=False)  # ~/.config on Windows too, where divide has always kept it


def config_path() -> Path:
    return store.path


def load() -> dict[str, Any]:
    return store.load()


def save(settings: dict[str, Any]) -> None:
    store.save(settings)


def set_value(key: str, value: Any) -> None:
    """``key`` kept; on a read-only home it is kept for nothing, without an error."""
    store.set_value(key, value)

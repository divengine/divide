"""The interface in other languages (divide.i18n): catalogues, hotkeys, placeholders, glyphs."""

from pathlib import Path

import pytest
from turboframe.testing.i18n import catalogue_problems, local_underscore_problems
from turboframe.testing.i18n import unique_hotkeys as repeated_hotkeys

from divide import i18n
from divide.app import Divide
from divide.ui.dialogs import DialogScreen

SRC = Path(i18n.__file__).parent
CATALOGUES = sorted(i18n.LOCALE_DIR.glob("*/LC_MESSAGES/divide.po"))


def test_catalogues_exist():
    assert {p.parent.parent.name for p in CATALOGUES} == {"es"}
    assert "es" in i18n.available() and i18n.available()[0] == "en"


@pytest.mark.parametrize("po", CATALOGUES, ids=lambda p: p.parent.parent.name)
def test_the_catalogue_has_every_marked_text_translated(po):
    """Every text marked in divide (``_``, ``N_``, ``ngettext``) and no other, translated, with its
    placeholders, its hotkey marks, one cell per character, and compiled: TurboFrame's check
    (``python -m turboframe.i18n_tools --domain divide --src src/divide all`` makes it pass)."""
    assert catalogue_problems(po, src=SRC) == []


def unique_hotkeys(items: list[str], where: str) -> None:
    repeated = repeated_hotkeys(items)
    assert not repeated, f"{where}: {repeated} in {items}"


@pytest.mark.parametrize("language", ["en", "es"])
def test_menu_hotkeys_are_unique(language):
    i18n.use(language)
    try:
        bar = Divide.__new__(Divide).init_menu_bar()
        unique_hotkeys([m.name for m in bar.items], "menu bar")
        for menu in bar.items:
            unique_hotkeys([i.name for i in menu.sub_menu.items if not i.is_separator], menu.plain_name)
    finally:
        i18n.use("en")


def dialog_texts(dialog) -> list[str]:
    texts = []
    for widget in dialog.walk_children():
        if isinstance(getattr(widget, "_text", None), str):
            texts.append(widget._text)
        items = getattr(widget, "_items", None)
        if isinstance(items, list) and all(isinstance(i, str) for i in items):
            texts.extend(items)
    return texts


def test_dialogs_in_spanish():
    """divide started in Spanish (texts are made at import, so in a process of its own)."""
    import os
    import subprocess
    import sys

    env = {**os.environ, "DIVIDE_LANGUAGE": "es"}
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", __file__, "-k", "spanish_process"],
                          env=env, capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stdout[-3000:]


@pytest.mark.skipif(i18n.current != "es", reason="run by test_dialogs_in_spanish, in a process started in Spanish")
async def test_spanish_process(tmp_path):
    """The main dialogs open in Spanish, each with its own hotkeys."""
    page = tmp_path / "page.tpl"
    page.write_text("{$title}\n", encoding="utf-8")
    app = Divide(tmp_path, [page])
    async with app.run_test(size=(110, 34)) as pilot:
        for _ in range(8):
            await pilot.pause()
        for keys in (["f3"], ["ctrl+f"], ["ctrl+r"], ["shift+f2"], ["ctrl+g"], ["alt+o", "c"], ["alt+o", "i"]):
            await pilot.press(*keys)
            for _ in range(8):
                await pilot.pause()
            screen = app.screen
            assert isinstance(screen, DialogScreen), keys
            texts = dialog_texts(screen.dialog)
            assert texts and any(t != i18n.SOURCE for t in texts)
            unique_hotkeys(texts, f"{keys}: {screen.dialog.title}")
            await pilot.press("escape")
            for _ in range(6):
                await pilot.pause()
        assert app.menu_bar.menu.items[0].name == "~A~rchivo"


def test_language_choice(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    for name in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG", "DIVIDE_LANGUAGE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LANG", "es_ES.UTF-8")
    assert i18n.system_language() == "es" and i18n.chosen() == "es"
    monkeypatch.setenv("LANGUAGE", "fr_FR:en")
    assert i18n.system_language() == "fr"
    (tmp_path / "divide").mkdir()
    (tmp_path / "divide" / "config.json").write_text('{"language": "en"}', encoding="utf-8")
    assert i18n.chosen() == "en"  # Options > Language over the system's
    monkeypatch.setenv("DIVIDE_LANGUAGE", "es")
    assert i18n.chosen() == "es"  # the environment over all
    assert i18n.argv_language(["/usr/bin/divide", "--language", "es"]) == "es"
    assert i18n.argv_language(["divide", "--language=en", "x"]) == "en"
    assert i18n.argv_language(["pytest", "--language", "es"]) is None
    try:
        assert i18n.use("fr") == "en"  # no catalogue: English
        assert i18n.use("es_ES") == "es" and i18n._("Cancel") == "Cancelar"
    finally:
        i18n.use("en")


def test_no_local_underscore_hides_gettext():
    """``x, _ = ...`` in a function that also calls ``_("...")`` breaks it at run time."""
    assert local_underscore_problems(SRC) == []

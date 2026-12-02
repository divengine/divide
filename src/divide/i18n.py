"""The languages of divide's interface: gettext catalogues.

divide's own texts (menus, dialogs, hints, messages) are written in English
and marked ``_("...")``; ``locale/<lang>/LC_MESSAGES/divide.mo`` holds each
translation, made from ``divide.po`` (TurboFrame's catalogue tool extracts,
updates and compiles them with Babel: ``python -m turboframe.i18n_tools --domain
divide --src src/divide all``). What other programs say (Div, PHP, Xdebug, the
language servers) is shown as they say it.

The language is chosen once, when divide starts, the first one of:

- ``DIVIDE_LANGUAGE`` in the environment (the tests and the screenshots use ``en``),
- ``--language`` on the command line (read from ``sys.argv`` at import: see ``argv_language``),
- ``language`` in the config (Options > Language: it applies at the next start),
- the system's: ``LANGUAGE``, ``LC_ALL``, ``LC_MESSAGES``, ``LANG``.

A language without a catalogue is English. Translations keep the menus'
``~hotkey~`` marks (a letter unique in its menu or dialog) and the
``{placeholders}``; ``tests/test_i18n.py`` checks both, and that every text
is translated.
"""

from __future__ import annotations

from pathlib import Path

from turboframe.i18n import N_, Domain, choose_language, system_language
from turboframe.i18n import argv_language as _argv_language

from divide import config

__all__ = ["DOMAIN", "LOCALE_DIR", "SOURCE", "N_", "available", "argv_language", "chosen", "current",
           "system_language", "use", "_", "ngettext"]

DOMAIN = "divide"
LOCALE_DIR = Path(__file__).parent / "locale"
SOURCE = "en"  # the language the texts are written in

domain = Domain(DOMAIN, LOCALE_DIR, SOURCE)  # divide's texts; its use() switches TurboFrame's too
_ = domain.gettext  # ``text`` in the interface's language
ngettext = domain.ngettext
available = domain.available  # English and the languages with a compiled catalogue
current = SOURCE


def argv_language(argv: list[str] | None = None) -> str | None:
    """``--language X`` given to the divide command. The texts are made when the modules are
    imported, before ``main`` parses its arguments, so the language is read here first."""
    return _argv_language("divide", argv)


def chosen() -> str:
    """The language to use, by the order above."""
    return choose_language(env="DIVIDE_LANGUAGE", program="divide", setting=config.load().get("language", "auto"))


def use(language: str) -> str:
    """Translate into ``language`` from now on, divide's texts and TurboFrame's (English when there is no
    catalogue). Returns it."""
    global current
    current = domain.use(language)
    return current


use(chosen())

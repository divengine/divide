"""Options > Language: the language of divide's interface, from the next start.

TurboFrame's dialog over divide's settings (``language``) and catalogues. The
texts are made when divide starts (see divide.i18n), so the choice applies the
next time; ``--language`` and ``DIVIDE_LANGUAGE`` choose for one run without
changing it. Each language is named in itself (English, Español), so anyone
finds theirs.
"""

from __future__ import annotations

from turboframe.ui.dialogs import information
from turboframe.ui.language import LanguageMixin as _LanguageMixin

from divide import config, i18n
from divide.i18n import _


class LanguageMixin(_LanguageMixin):
    """Options > Language (mixed into the Divide app)."""

    language_store = config
    language_domain = i18n.domain

    async def language_saved(self, code: str) -> None:
        await self.run_dialog(information(_("Interface language"), _("divide will speak the language chosen the next time it starts.")))

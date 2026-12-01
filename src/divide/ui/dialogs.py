"""Turbo Vision dialogs: message boxes and the file open / save-as dialog.

The dialogs are TurboFrame's (``turboframe.ui.dialogs``): ``TVDialog`` (``_Dialog``, the name divide uses),
``MessageBox``, ``FileDialog``, ``SearchDialog``, ``GotoLineDialog``, ``InputDialog`` and their helpers.
divide adds its own boxes: the question before closing a modified file, and About.
"""

from __future__ import annotations

from textual_vision.constants import Command
from turboframe.ui.dialogs import (CM_BROWSE, CM_CHANGE_ALL, DialogScreen, FileDialog, FileList, GotoLineDialog,
                                   InputDialog, MessageBox, SearchDialog, TVDialog, _Dialog, browse_into, confirm,
                                   file_info, information, replace_prompt, shown_path)

from divide.i18n import _

__all__ = ["CM_BROWSE", "CM_CHANGE_ALL", "DialogScreen", "FileDialog", "FileList", "GotoLineDialog",
           "InputDialog", "MessageBox", "SearchDialog", "TVDialog", "_Dialog", "about_box", "browse_into",
           "confirm", "confirm_save", "file_info", "information", "replace_prompt", "shown_path"]


def confirm_save(name: str) -> MessageBox:
    return MessageBox(
        _('Confirm'),
        _('{name} has been modified. Save?').format(name=name),
        [(_('~Y~es'), Command.YES, "yes"), (_('~N~o'), Command.NO, "no"), (_('~C~ancel'), Command.CANCEL, "cancel")],
    )


def about_box(version: str) -> MessageBox:
    return MessageBox(
        _('About'),
        _('divide {version}\n\nAn IDE for developing generators\nwith the Divengine ecosystem.\nhttps://github.com/divengine').format(version=version),
        [(_('O~K~'), Command.OK, "ok")],
        width=48,
    )

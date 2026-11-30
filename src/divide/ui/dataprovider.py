"""Run > Refresh template data and Run > Template data provider (H1b), mixed into the Divide app.

A provider (:mod:`divide.run.dataprovider`) runs only from here, when the user asks: never while a
project opens, nor for typing, completion, checks, the render trace or divide's MCP server. The
first refresh asks for trust; a script that changed since the snapshot is shown before it runs.
"""
from __future__ import annotations

import json
from pathlib import Path

from divide.i18n import _
from divide.run import dataprovider as dp
from divide.run.datafiles import Provider
from divide.run.script import php_messages
from divide.ui.dialogs import MessageBox, information
from divide.ui.progress import ProgressDialog, run_with_progress
from divide.ui.runner import message_items
from divide.ui.windows import MessageItem
from textual_vision.constants import Command

CM_DATA_REFRESH = Command.USER + 54  # Run > Refresh template data (its key: chosen at the UI review)
CM_DATA_PROVIDER = Command.USER + 55  # Run > Template data provider...
CM_DP_TRUST = Command.USER + 56  # the trust box: trust and refresh
CM_DP_REVOKE = Command.USER + 57  # the provider box: withdraw the trust
CM_DP_REMOVE = Command.USER + 58  # the provider box: remove the snapshot

DIFF_LINES = 14  # lines of a script's changes shown in the box (the rest: counted)


def trust_text(root: Path, provider: Provider, review: dp.Review) -> str:
    args = " ".join(provider.args) if provider.args else _('(none)')
    text = _("The data of {template} comes from a PHP script of this project. Refreshing it runs that script "
             "for real, with this project's PHP, on this computer: it can read and change files and do anything "
             "PHP can. It is not a sandbox.\n\n"
             "Script: {script}\nArguments: {args}\nFolder: {folder}\nLimits: {seconds:g} s, {mb} MB of output\n\n"
             "Trust it in this project? You are asked again if the script or its arguments change in "
             "data-files.json; Run > Template data provider withdraws it.").format(
        template=provider.template, script=provider.php, args=args, folder=root,
        seconds=provider.timeout, mb=dp.STDOUT_MAX // 1_000_000)
    if review.changed:
        text += "\n\n" + changes_text(review)
    return text


def changes_text(review: dp.Review) -> str:
    if review.previous_unknown:
        return _('The script changed since the last refresh (its earlier text was too large to keep).')
    body = [line for line in review.diff[2:]]  # without the ---/+++ header
    shown = body[:DIFF_LINES]
    more = len(body) - len(shown)
    text = _('The script changed since the last refresh:') + "\n" + "\n".join(shown)
    if more > 0:
        text += "\n" + _('... and {count} more lines').format(count=more)
    return text


def moment(stamp: str | None) -> str:
    """``2026-11-30T00:13:50+00:00`` as ``2026-11-30 00:13 UTC``."""
    if not stamp:
        return "?"
    return stamp[:16].replace("T", " ") + (" UTC" if stamp.endswith("+00:00") else "")


def snapshot_text(provider: Provider, snap: dp.Snapshot, trusted: bool) -> str:
    rows = [_('Template: {template}').format(template=provider.template),
            _('Script: {script}').format(script=provider.php),
            _('Arguments: {args}').format(args=" ".join(provider.args) if provider.args else _('(none)')),
            _('Trusted: {answer}').format(answer=_('yes') if trusted else _('no'))]
    if snap.usable:
        state = _('valid') if snap.state == "valid" else _('stale: the script changed since')
        rows.append(_('Snapshot: {state}, from {when}').format(state=state, when=moment(snap.refreshed_at)))
    else:
        rows.append(_('Snapshot: none') + (f" ({snap.problem})" if snap.problem else ""))
    if snap.failure:
        rows.append(_('Last refresh failed: {message}').format(message=snap.failure.get("message") or snap.failure.get("status")))
    return "\n".join(rows)


class DataProviderMixin:
    """Template data providers in the app (``data_providers`` comes from ``.div/data-files.json``)."""

    data_providers: dict[Path, Provider]
    provider_messages: dict[Path, list[MessageItem]]  # template -> its last refresh's diagnostics
    invalid_providers: dict[Path, str]  # template -> why its provider entry is not valid (it has no data)
    provider_template: Path | None = None  # the template last refreshed: Refresh again from Messages or Output

    def provider_target(self) -> Path | None:
        """The template a provider command is about: the render's target, else the one last refreshed."""
        return self.render_target() or self.provider_template  # type: ignore[attr-defined]

    def provider_for(self, template: Path | None) -> Provider | None:
        return self.data_providers.get(template) if template is not None else None  # type: ignore[union-attr]

    def provider_snapshot(self, template: Path) -> dp.Snapshot | None:
        """The template's snapshot, when it has a provider (None: it has none). Runs nothing."""
        found = self.provider_for(template)
        if found is None or self.folder is None:  # type: ignore[attr-defined]
            return None
        return dp.read(self.folder, found)  # type: ignore[attr-defined]

    def provider_data(self, template: Path) -> tuple[Path, str] | None:
        """The provider's script and its snapshot's data (JSON text), for a render; None: no valid snapshot."""
        found = self.provider_for(template)
        snap = self.provider_snapshot(template)
        if found is None or snap is None or not snap.usable:
            return None
        if snap.state == "stale":
            self.notify(_('{template}: the data is from before {script} changed: Run > Refresh template data').format(  # type: ignore[attr-defined]
                template=template.name, script=found.php), severity="warning", timeout=5)
        return self.folder / found.php, json.dumps(snap.data, ensure_ascii=False)  # type: ignore[attr-defined]

    async def no_snapshot(self, title: str, template: Path) -> bool:
        """A template whose provider has no valid snapshot has no data (never another file's):
        the user may refresh it now. True when it has data afterwards."""
        found = self.provider_for(template)
        snap = self.provider_snapshot(template)
        why = snap.problem if snap is not None and snap.problem else _('it has not been refreshed yet')
        box = MessageBox(title, _('The data of {template} comes from its provider, {script}, which has no valid '
                                  'snapshot ({why}). It is not rendered with another file.\n\nRefresh it now? '
                                  'This runs the script.').format(template=template.name, script=found.php if found else "?", why=why),
                         [(_('~R~efresh now'), CM_DATA_REFRESH, "refresh"), (_('Cancel'), Command.CANCEL, "cancel")], width=64)
        if await self.run_dialog(box) != CM_DATA_REFRESH:  # type: ignore[attr-defined]
            return False
        return await self.refresh_template_data(template)

    async def refresh_template_data(self, template: Path | None = None) -> bool:
        """Run > Refresh template data: run the template's provider once (asked, trusted). True when it succeeded."""
        title = _('Refresh template data')
        template = template or self.provider_target()
        found = self.provider_for(template)
        root = self.folder  # type: ignore[attr-defined]
        if template is None or found is None or root is None:
            await self.run_dialog(information(title, _(  # type: ignore[attr-defined]
                'The template has no data provider. A provider is set in the project\'s .div/data-files.json:\n'
                '{{"templates": {{"templates/page.tpl": {{"provider": {{"php": "tools/data.php"}}}}}}}}')))
            return False
        try:
            review = dp.review(root, found)
        except (dp.ProviderError, OSError) as e:
            await self.run_dialog(information(title, str(e)))  # type: ignore[attr-defined]
            return False
        if not dp.trusted(root, found):
            box = MessageBox(title, trust_text(root, found, review),
                             [(_('~T~rust and refresh'), CM_DP_TRUST, "trust"), (_('Cancel'), Command.CANCEL, "cancel")],
                             width=72, default=1)  # Cancel: Enter alone never runs the script
            if await self.run_dialog(box) != CM_DP_TRUST:  # type: ignore[attr-defined]
                return False
            dp.trust(root, found)
        elif review.changed:
            box = MessageBox(title, changes_text(review) + "\n\n" + _('Refresh with the script as it is now?'),
                             [(_('~R~efresh'), CM_DATA_REFRESH, "refresh"), (_('Cancel'), Command.CANCEL, "cancel")], width=72)
            if await self.run_dialog(box) != CM_DATA_REFRESH:  # type: ignore[attr-defined]
                return False
        self.provider_template = template
        dialog = ProgressDialog(_('Refreshing template data'), [
            (_('Template'), found.template),
            (_('Script'), found.php),
            (_('Limit'), f"{found.timeout:g} s"),
        ])
        try:
            done = await run_with_progress(self, dialog, dp.refresh(root, found, reviewed=review.sha256), self._refresh_verdict)
        except dp.ProviderError as e:
            await self.run_dialog(information(title, str(e)))  # type: ignore[attr-defined]
            return False
        if done is None:  # stopped with Esc: PHP was killed, the last valid data is kept
            self.show_refresh(template, found, dp.Refresh("cancelled", _('stopped')))
            return False
        self.show_refresh(template, found, done)
        return done.ok

    @staticmethod
    def _refresh_verdict(done: dp.Refresh) -> tuple[str, bool, list[tuple[str, str]]]:
        rows = [(_('Data'), f"{done.stdout_bytes:,} B"),
                (_('Exit code'), str(done.exit_code) if done.exit_code is not None else "-")]
        if done.ok:
            return _('Success'), True, rows
        return _('Failed'), False, rows + [(_('Why'), done.message)]

    def show_refresh(self, template: Path, found: Provider, done: dp.Refresh) -> None:
        """A refresh's diagnostics: the Messages window, and its standard error in Output."""
        from divide.ui.windows import OutputWindow

        root = self.folder  # type: ignore[attr-defined]
        state = _('refreshed') if done.ok else _('failed')
        summary = _('{template} data · {state} · {seconds:.2f}s · exit {code} · {size}').format(
            template=template.name, state=state, seconds=done.seconds,
            code=done.exit_code if done.exit_code is not None else "-", size=f"{done.stdout_bytes:,} B")
        items = [MessageItem(_('── template data of {name}: {script} ──').format(name=template.name, script=found.php))]
        if not done.ok:
            items.append(MessageItem(_('Error: {message}').format(message=done.message)))
            if root is not None and dp.read(root, found).usable:
                items.append(MessageItem(_('The last valid data is kept')))
        if done.kept:
            items.append(MessageItem(_('Error: {message}').format(message=done.kept)))
        items += message_items(php_messages(done.stderr), self._text_of)  # type: ignore[attr-defined]
        if done.ok and len(items) == 1:
            items.append(MessageItem(_('{template}: data refreshed ({size})').format(template=template.name, size=f"{done.stdout_bytes:,} B")))
        self.provider_messages[template] = items  # this template's: another template's stay its own
        text = done.stderr if done.stderr.strip() else _('(nothing on standard error)')
        if done.stderr_bytes > len(done.stderr.encode("utf-8", errors="replace")):
            text += "\n" + _('... standard error cut at {kb} KB of {total:,} bytes').format(kb=dp.STDERR_KEPT // 1024, total=done.stderr_bytes)
        self.refresh_messages(template)  # type: ignore[attr-defined]
        self.notify(summary, severity="information" if done.ok else "error", timeout=4)  # type: ignore[attr-defined]
        if done.ok and not done.stderr.strip():
            return  # the template stays in front, ready for Ctrl+F9
        previous = self.active_window()  # type: ignore[attr-defined]
        output = self.output_window()  # type: ignore[attr-defined]
        if output is None:
            output = OutputWindow(number=self._free_number())  # type: ignore[attr-defined]
            self.insert_window(output)  # type: ignore[attr-defined]
        output.show(root / found.php if root is not None else template, text, summary)
        if done.ok:  # what it said on standard error, behind the template
            if previous is not None and previous.is_attached:
                self.raise_window(previous)  # type: ignore[attr-defined]
            return
        messages = self.messages_window() or self._open_messages_window()  # type: ignore[attr-defined]
        self.refresh_messages(template)  # type: ignore[attr-defined]
        self.raise_window(messages)  # type: ignore[attr-defined]

    async def data_provider_box(self) -> None:
        """Run > Template data provider: its state, and withdrawing the trust or removing the snapshot."""
        title = _('Template data provider')
        template = self.provider_target()
        found = self.provider_for(template)
        root = self.folder  # type: ignore[attr-defined]
        if template is None or found is None or root is None:
            await self.refresh_template_data(template)  # says how a provider is set
            return
        trusted = dp.trusted(root, found)
        snap = dp.read(root, found)
        buttons = [(_('~R~efresh'), CM_DATA_REFRESH, "refresh")]
        if trusted:
            buttons.append((_('~W~ithdraw trust'), CM_DP_REVOKE, "revoke"))
        if snap.usable or snap.failure:
            buttons.append((_('Remo~v~e snapshot'), CM_DP_REMOVE, "remove"))
        buttons.append((_('Close'), Command.CANCEL, "cancel"))
        command = await self.run_dialog(MessageBox(title, snapshot_text(found, snap, trusted), buttons, width=78))  # type: ignore[attr-defined]
        if command == CM_DATA_REFRESH:
            await self.refresh_template_data(template)
        elif command == CM_DP_REVOKE:
            dp.revoke(root, found)
            self.notify(_('{script} is no longer trusted in this project').format(script=found.php), timeout=3)  # type: ignore[attr-defined]
        elif command == CM_DP_REMOVE:
            dp.remove(root, found.template)
            self.notify(_('The snapshot of {template} was removed: it has no data until it is refreshed').format(  # type: ignore[attr-defined]
                template=template.name), timeout=4)

    def provider_items(self, template: Path | None) -> list[MessageItem]:
        if template is None:
            return []
        if template in self.invalid_providers:
            return [MessageItem(_('Error: {problem}').format(problem=self.invalid_providers[template]))]
        return list(self.provider_messages.get(template, [])) if self.provider_for(template) is not None else []

    async def invalid_provider(self, title: str, template: Path) -> None:
        """A template whose provider entry is not valid has no data: never Div's convention instead."""
        await self.run_dialog(information(title, _(  # type: ignore[attr-defined]
            'The data of {template} is meant to come from a provider, but its entry in .div/data-files.json is not '
            'valid, so it has no data and is not rendered with another file:\n\n{problem}').format(
            template=template.name, problem=self.invalid_providers[template])))

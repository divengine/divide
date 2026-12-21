"""The Mock Simulation's progress box, once the run ended, gives the Function's output as the playback's
Output section does (#39): the checkout Function echoes "sent: yes\\n", 10 bytes and 1 line, with the
line trace and without it. Before, a traced run never counted its output (the box kept its opening
"0 bytes, 0 lines"), and an untraced run counted the whole PHP process's stdout and stderr (the
harness's result after the Function's output among them).

While the run goes, no row passes for the Function's output (#51): untraced, the live row is the process's
output, under that name; traced, nothing comes live, so the Output row says it comes when the run ends.

Needs php; the traced case needs Xdebug (php.ini or DIVIDE_XDEBUG=path/xdebug.so).
"""

import json

import pytest

from divide.run import funcsim as fs
from test_funcsim_ui import CONTEXT, DOUBLES, dialog_of, needs_xdebug, open_dialog, playback, project, wait  # noqa: F401

OUTPUT = "10 bytes, 1 line"  # "sent: yes\n"


def record_live(monkeypatch) -> tuple[list[dict[str, str]], list[tuple[str, str]]]:
    """The progress box's rows as it opens, and each row changed while the run goes."""
    from divide.ui.progress import ProgressDialog
    opened: list[dict[str, str]] = []
    changed: list[tuple[str, str]] = []
    init, set_row = ProgressDialog.__init__, ProgressDialog.set

    def recorded_init(self, *args, **kwargs):
        init(self, *args, **kwargs)
        opened.append(dict(self.rows))

    def recorded_set(self, label, value):
        set_row(self, label, value)
        if self.running:
            changed.append((label, value))
    monkeypatch.setattr(ProgressDialog, "__init__", recorded_init)
    monkeypatch.setattr(ProgressDialog, "set", recorded_set)
    return opened, changed


def record_finish(monkeypatch) -> list[dict[str, str]]:
    """The progress box's rows as each run ends (whatever closes the box after)."""
    from divide.ui.progress import ProgressDialog
    ended: list[dict[str, str]] = []
    finish = ProgressDialog.finish

    def recorded(self, *args, **kwargs):
        finish(self, *args, **kwargs)
        ended.append(dict(self.rows))
    monkeypatch.setattr(ProgressDialog, "finish", recorded)
    return ended


@pytest.mark.parametrize("traced", [pytest.param(True, marks=needs_xdebug), False], ids=["traced", "untraced"])
async def test_the_ended_run_counts_the_functions_output_as_the_playback_does(project, monkeypatch, traced):
    from divide.app import Divide
    from divide.run import dbgp
    from divide.ui.dialogs import MessageBox

    if not traced:
        async def no_xdebug(*args, **kwargs):
            return None
        monkeypatch.setattr(dbgp, "xdebug_ini", no_xdebug)
    ended = record_finish(monkeypatch)
    opened, changed = record_live(monkeypatch)
    fs.trust(project)
    app = Divide(project, [project / "functions" / "checkout.php"])
    async with app.run_test(size=(120, 34)) as pilot:
        dialog = await open_dialog(app, pilot, project)
        dialog.context_input.data = json.dumps(CONTEXT)
        dialog.doubles_input.data = json.dumps(DOUBLES)
        await pilot.press("alt+m")
        if not traced:
            await wait(pilot, lambda: dialog_of(app, MessageBox) and "Xdebug" in dialog_of(app, MessageBox)._text, "no Xdebug question")
            await pilot.press("w")
        await wait(pilot, lambda: ended, "the run did not end")
        await wait(pilot, lambda: playback(app) is not None, "no playback window")
        win = playback(app)
        await wait(pilot, lambda: "Output (" in str(win.info.render()), "no Output section in the playback")
        assert win.traced is traced and win.trace.status == "returned"
        assert win.trace.result["stdout"] == "sent: yes\n"
        assert "Output (10 bytes)" in str(win.info.render())
        assert len(ended) == 1 and ended[0]["Output"] == OUTPUT, ended
        box = next(rows for rows in opened if "Time limit" in rows)  # the Mock Simulation's box
        if traced:  # nothing live: the row says when the output comes, not a 0 that reads as a measurement
            assert box["Output"] == "when the run ends" and "Process output" not in box, box
            assert changed == [], changed
        else:  # live: what the process wrote, named so; the Function's output only at the end
            assert "Output" not in box and box["Process output"].startswith("0 bytes"), box
            assert {label for label, _value in changed} <= {"Process output"}, changed
            assert "Process output" in ended[0]  # both stay, each under its own name

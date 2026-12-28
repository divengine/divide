"""The progress box's bar, in Norton Commander's style, and the indexing bar."""

import asyncio

import waiting
from divide.app import Divide
from divide.ui.progress import BLOCK, ProgressDialog, ProgressScreen, run_with_progress


async def test_the_box_shows_how_far_the_job_is(tmp_path):
    app = Divide(tmp_path, [])
    async with app.run_test(size=(100, 30)) as pilot:
        for _ in range(4):
            await pilot.pause()
        dialog = ProgressDialog("Working", [("Files", "3")], width=52)
        step = asyncio.Event()
        result: list[int] = []

        async def job() -> int:
            await step.wait()
            return 3

        def run() -> None:
            async def go():
                result.append(await run_with_progress(app, dialog, job(), lambda r: ("Success", False, [])))
            app.run_worker(go())

        run()
        # the box is laid out before its bar is read: a slow runner had it on screen at width 0 (#47, section 4)
        await waiting.until(pilot, lambda: isinstance(app.screen, ProgressScreen)
                            and dialog.query_one(".progress-bar").size.width > 0, what="the progress box was never laid out")
        bar = dialog._bar().plain
        assert len(bar) == dialog.query_one(".progress-bar").size.width and BLOCK in bar  # it cannot say: the block goes back and forth
        dialog.progress(0.5)
        half = dialog._bar().plain
        assert half.endswith("  50%") and len(half) == len(bar) and half.count("█") * 2 + half.count("▓") == len(bar) - 5
        step.set()
        await waiting.until(pilot, lambda: result == [3] and dialog._bar().plain.endswith(" 100%"), what="the job never ended")
        done = dialog._bar().plain
        assert result == [3] and done.endswith(" 100%") and "░" not in done  # ended: full, whatever the verdict


async def test_indexing_bar_in_the_status_line(tmp_path):
    app = Divide(tmp_path, [])
    async with app.run_test(size=(100, 30)) as pilot:
        for _ in range(4):
            await pilot.pause()
        app._lsp_progress_changed("phpactor", "t1", "Indexing", None)
        assert app.status_line._hint_text.endswith("phpactor: Indexing...")
        app._lsp_progress_changed("phpactor", "t1", "Indexing", 42)
        assert app.status_line._hint_text.endswith("phpactor: Indexing ████░░░░░░ 42%")
        app._lsp_progress_changed("phpactor", "t1", None, None)
        assert not app.lsp_working and "Indexing" not in app.status_line._hint_text

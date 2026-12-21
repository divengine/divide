"""tests/waiting.py: the shared waits on TurboFrame's public test helpers, their bounds and what a failure says."""

import time

import pytest
from textual.app import App
from textual.widgets import Static

import waiting


@pytest.fixture(autouse=True)
def no_evidence(monkeypatch):
    """These waits run out on purpose: their screens are not a failure's evidence (the CI sets
    DIVIDE_TEST_EVIDENCE, and uploads that folder when a job fails). The test of the evidence sets its own."""
    monkeypatch.delenv("DIVIDE_TEST_EVIDENCE", raising=False)


class Tiny(App):
    def compose(self):
        yield Static("hello")


async def test_until_returns_as_soon_as_the_condition_holds():
    async with Tiny().run_test() as pilot:
        start = time.monotonic()
        assert await waiting.until(pilot, lambda: True, tries=200) is True  # for the tests that assert on it
        assert time.monotonic() - start < 1


async def test_a_wait_that_runs_out_says_what_and_the_state_of_the_app():
    async with Tiny().run_test() as pilot:
        start = time.monotonic()
        with pytest.raises(AssertionError) as failure:
            await waiting.until(pilot, lambda: False, tries=2, message=lambda: "the detail")
        took = time.monotonic() - start
        text = str(failure.value)
        assert f"timed out after {2 * 0.05 * waiting.SLACK}s" in text  # tries * step * SLACK
        assert took >= 2 * 0.05 * waiting.SLACK  # never shorter than the old loop's least time
        assert "the detail" in text and "screen stack:" in text and "child processes: []" in text


async def test_wait_gives_the_app_a_turn_before_the_first_look():
    async with Tiny().run_test() as pilot:
        looks = []
        await waiting.wait(pilot, lambda: looks.append(time.monotonic()) or True, "never")
        assert len(looks) == 1
        with pytest.raises(AssertionError, match="the dialog never came"):
            await waiting.wait(pilot, lambda: False, lambda: "the dialog never came", tries=1)


async def test_the_screen_is_kept_as_evidence_when_asked(tmp_path, monkeypatch):
    monkeypatch.setenv("DIVIDE_TEST_EVIDENCE", str(tmp_path))
    async with Tiny().run_test() as pilot:
        with pytest.raises(AssertionError):
            await waiting.until(pilot, lambda: False, tries=1)
    names = sorted(p.suffix for p in tmp_path.iterdir())
    assert names == [".svg", ".txt"]

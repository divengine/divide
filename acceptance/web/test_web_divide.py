"""divide served to a web browser (TurboFrame's web mode): ``divide --web 127.0.0.1:PORT [--res ...] PROJECT``,
opened in Chromium through Playwright with the address divide printed.

The command is ``divide_command()``, as in the real-terminal scenarios: the installed ``divide`` launcher
(``divide.exe`` on Windows, which starts Python as its child), or the packaged binary when
``DIVIDE_ACCEPTANCE_COMMAND`` names it. So these scenarios check that each of them can start the sessions of the
web mode, each session being divide started again by the server.

Not collected by the unit suite: ``pytest acceptance/web``. Needs ``pip install -r acceptance/requirements.txt``
(Playwright among them) and ``python -m playwright install chromium``; skipped otherwise, failed instead with
``DIVIDE_ACCEPTANCE_STRICT=1`` (CI).

WEB-001 menus, mouse, keys, the editor, the clipboard, F5 and Alt+X with unsaved changes, at a fixed size.
WEB-002 the automatic size, a second tab as a second divide, a closed tab and a stopped server ending theirs.
"""
from __future__ import annotations

import os
import re
import signal
import socket
import subprocess
import sys
import time

import pytest

from support.terminal import divide_command

STRICT = os.environ.get("DIVIDE_ACCEPTANCE_STRICT") == "1"
WAIT = 60.0 if sys.platform == "win32" else 30.0
SESSION = "TURBOFRAME_WEB_CHILD"  # TurboFrame sets it in a session's processes


def _need(module: str):
    try:
        return __import__(module, fromlist=["_"])
    except ImportError as exc:
        if STRICT:
            raise
        pytest.skip(f"{module} is not installed: {exc}", allow_module_level=True)


playwright = _need("playwright.sync_api")
psutil = _need("psutil")


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class Served:
    """``divide --web 127.0.0.1:PORT [--res RES] PROJECT`` running in the box; ``url`` is what it printed."""

    def __init__(self, box, res: str | None) -> None:
        self.port = free_port()
        command = [divide_command(), "--web", f"127.0.0.1:{self.port}", *(["--res", res] if res else []),
                   str(box.root)]
        env = box.env()
        env.update(PYTHONUNBUFFERED="1", DIVIDE_LANGUAGE="en")
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
        self.proc = subprocess.Popen(command, cwd=box.root, env=env, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True, creationflags=flags)
        self.url = ""
        self.said: list[str] = []
        end = time.monotonic() + WAIT
        while time.monotonic() < end and not self.url:
            line = self.proc.stdout.readline()
            if not line:
                break
            self.said.append(line.rstrip())
            found = re.search(r"(http://127\.0\.0\.1:\d+/\?token=\S+)", line)
            self.url = found.group(1) if found else ""
        assert self.url, "divide --web did not print its address:\n" + "\n".join(self.said)

    def sessions(self) -> list:
        """The sessions' first processes (a launcher and the Python it starts count once)."""
        found = []
        try:
            below = psutil.Process(self.proc.pid).children(recursive=True)
        except psutil.NoSuchProcess:
            return []
        for proc in below:
            try:
                if proc.environ().get(SESSION) and not proc.parent().environ().get(SESSION):
                    found.append(proc)
            except (psutil.NoSuchProcess, psutil.AccessDenied, OSError):
                continue
        return found

    def stop(self) -> int | None:
        """Ctrl+C on the server (Ctrl+Break on Windows); its exit status."""
        if self.proc.poll() is None:
            self.proc.send_signal(signal.CTRL_BREAK_EVENT if sys.platform == "win32" else signal.SIGINT)
            try:
                self.proc.wait(WAIT)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        return self.proc.returncode


def until(predicate, what: str, page=None, timeout: float = WAIT) -> None:
    """Wait for an observable condition, looking every 0.1 s; fail after ``timeout`` seconds with the screen."""
    end = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() >= end:
            shown = "\n".join(screen(page)) if page is not None and not page.is_closed() else ""
            raise AssertionError(f"timed out waiting for {what}\n{shown}")
        time.sleep(0.1)


def screen(page) -> list[str]:
    return page.evaluate("""(() => { const t = window.__turboframe.term, b = t.buffer.active, rows = [];
        for (let i = 0; i < t.rows; i++) rows.push(b.getLine(i).translateToString(true)); return rows; })()""")


def on_screen(page, text: str) -> bool:
    return any(text in row for row in screen(page))


def size(page) -> tuple[int, int]:
    return tuple(page.evaluate("[window.__turboframe.term.cols, window.__turboframe.term.rows]"))


def gone(proc) -> bool:
    try:
        return proc.status() == psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return True


def click_cell(page, col: float, row: int) -> None:
    """A click on the cell (col, row) of divide's screen."""
    box = page.locator(".xterm-screen").bounding_box()
    cols, rows = size(page)
    page.mouse.click(box["x"] + (col + 0.5) * box["width"] / cols, box["y"] + (row + 0.5) * box["height"] / rows)


@pytest.fixture(scope="module")
def browser():
    with playwright.sync_playwright() as p:
        try:
            chromium = p.chromium.launch()
        except Exception as exc:  # noqa: BLE001 - no browser installed here
            if STRICT:
                raise
            pytest.skip(f"Chromium is not installed for Playwright: {exc}")
        yield chromium
        chromium.close()


def test_web_001_menus_keys_editor_clipboard_and_alt_x(browser, box, evidence, checkpoint, no_process_left):
    """--res 120x40: menus by keys and by mouse, Escape, Go to file, typing Unicode in the editor, Ctrl+C to the
    system clipboard, F5 as divide's key (the page is not reloaded), and Alt+X asking about unsaved changes."""
    (box.root / "page.tpl").write_text("<h1>{$title}</h1>\n", encoding="utf-8")
    served = Served(box, "120x40")
    try:
        context = browser.new_context(viewport={"width": 1280, "height": 900},
                                      permissions=["clipboard-read", "clipboard-write"])
        page = context.new_page()
        page.goto(served.url)
        assert "token=" not in page.url  # the token left the address: a cookie holds the session
        until(lambda: on_screen(page, "page.tpl") and "Alt+X Exit" in screen(page)[39], "divide's project", page)
        assert size(page) == (120, 40)
        [session] = served.sessions()

        page.keyboard.press("F10")  # the menu bar by key
        until(lambda: any("Open file" in r for r in screen(page)[1:8]), "the File menu (F10)", page)
        page.keyboard.press("Escape")
        until(lambda: not any("Open file" in r for r in screen(page)[1:8]), "the menu closed (Escape)", page)
        search_at = screen(page)[0].index("Search")
        click_cell(page, search_at + 2, 0)  # the menu bar by mouse
        until(lambda: any("Find in files" in r for r in screen(page)[1:16]), "the Search menu (a click)", page)
        page.keyboard.press("Escape")
        until(lambda: not any("Find in files" in r for r in screen(page)[1:16]), "the Search menu closed (Escape)", page)
        page.keyboard.press("Alt+f")  # Alt+letter
        until(lambda: any("Open file" in r for r in screen(page)[1:8]), "the File menu (Alt+F)", page)
        page.keyboard.press("Escape")
        # each key waits for the screen the previous one leads to: once, on Windows, Ctrl+P reached divide with
        # the File menu still open and Go to File never left "Reading the folder's files..." (#47)
        until(lambda: not any("Open file" in r for r in screen(page)[1:8]), "the File menu closed (Escape)", page)

        page.keyboard.press("Control+p")  # Go to file
        until(lambda: on_screen(page, "Go to File"), "Go to file", page)
        until(lambda: not on_screen(page, "Reading the folder"), "Go to file listed the folder", page)
        page.keyboard.type("page")
        page.keyboard.press("Enter")
        until(lambda: on_screen(page, "<h1>{$title}</h1>"), "page.tpl in an editor", page)
        page.keyboard.press("Control+Home")
        page.keyboard.type("é ñ → ")  # Unicode typed in the browser reaches the editor
        until(lambda: on_screen(page, "é ñ → <h1>{$title}</h1>"), "the Unicode typed", page)

        page.evaluate("navigator.clipboard.writeText('before')")
        page.keyboard.press("Home")
        page.keyboard.press("Shift+End")
        page.keyboard.press("Control+c")  # divide's copy reaches the system clipboard
        until(lambda: page.evaluate("navigator.clipboard.readText()") == "é ñ → <h1>{$title}</h1>",
              "the selection on the system clipboard", page)

        page.keyboard.press("F5")  # divide's Zoom: the browser does not reload the page
        time.sleep(0.5)
        assert not gone(session) and served.sessions() == [session], "F5 started another session"
        assert on_screen(page, "é ñ →")
        checkpoint_shot(page, evidence, "web-001-edited")

        page.keyboard.press("Alt+x")  # unsaved changes: divide asks
        until(lambda: on_screen(page, "has been modified"), "the question about unsaved changes", page)
        page.keyboard.press("n")
        until(lambda: page.locator("#ended").is_visible(), "the page to say the session ended", page)
        until(lambda: gone(session), "the session's divide to end")
        assert (box.root / "page.tpl").read_text(encoding="utf-8") == "<h1>{$title}</h1>\n"  # not saved: No
        context.close()
    finally:
        code = served.stop()
    assert code == 0, "\n".join(served.said)


def test_web_002_automatic_size_tabs_and_the_server_stopped(browser, box, evidence, checkpoint, no_process_left):
    """--res auto: divide follows the window; a second tab is a second divide; closing a tab ends its divide;
    stopping the server (Ctrl+C) ends every session and leaves no process."""
    (box.root / "index.php").write_text("<?php echo 1;\n", encoding="utf-8")
    served = Served(box, None)
    try:
        context = browser.new_context(viewport={"width": 1000, "height": 700})
        page = context.new_page()
        page.goto(served.url)
        until(lambda: on_screen(page, "index.php") and on_screen(page, "Alt+X Exit"), "divide's project", page)
        first = size(page)
        page.set_viewport_size({"width": 1400, "height": 900})
        until(lambda: size(page)[0] > first[0] and size(page)[1] > first[1], "the screen to follow the window", page)
        rows = size(page)[1]
        until(lambda: "Alt+X Exit" in screen(page)[rows - 1], "the status line on the new last row", page)

        other = context.new_page()  # the same browser: its cookie lets it in
        other.goto(served.url.split("?")[0])
        until(lambda: on_screen(other, "index.php"), "a second divide in the second tab", other)
        until(lambda: len(served.sessions()) == 2, "two sessions")
        sessions = served.sessions()
        other.close()  # its divide ends with it
        until(lambda: sum(gone(p) for p in sessions) == 1, "the closed tab's divide to end")
        assert on_screen(page, "index.php")  # the first tab's divide goes on
        checkpoint_shot(page, evidence, "web-002-auto")
        context.close()
    finally:
        code = served.stop()
    assert code == 0, "\n".join(served.said)
    until(lambda: all(gone(p) for p in sessions), "every session to end with the server")


def checkpoint_shot(page, evidence, name: str) -> None:
    """A screenshot of the page in the test's evidence folder (kept by CI on a failure)."""
    try:
        page.screenshot(path=str(evidence / f"{name}.png"))
    except Exception:  # noqa: BLE001 - evidence only
        pass

"""RT-002 Exiting divide stops what it started: no hang, no process left (UC12, UC1).

Preconditions: a project with ``index.php``; PHP installed; a free local port; no settings.
Actions: ``divide PROJECT``; Run > Web server (Alt+R, W); empty the address and type a free one;
Tab three times to "Open in the browser" and Space to clear it; Enter (Start); fetch a page over
HTTP from outside divide; Alt+X.
Expected: the page is served by divide's ``php -S`` (the server is a real child process, carrying
the test's mark); divide exits with code 0 within 15 s of Alt+X; no process of the test is left,
the server included.
"""
import asyncio
import socket
import time
import urllib.request


import turboframe.testing.terminal as tf

from support.terminal import divide_command, selected

SERVE_TIMEOUT = 20.0  # seconds php -S may take to listen on a loaded CI machine

def free_address() -> str:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return f"127.0.0.1:{s.getsockname()[1]}"


async def test_exit_stops_the_web_server_and_leaves_nothing(php, box, evidence, checkpoint, no_process_left, terminal):
    (box.root / "index.php").write_text("<?php echo 'served by divide';\n", encoding="utf-8")
    address = free_address()
    await tf.start(terminal, divide_command(), box, str(box.root))
    await terminal.get_by_text("Alt+X Exit").expect()

    await tf.alt(terminal, "r")                            # Run menu
    await terminal.get_by_text("Web server...").expect()
    await terminal.press("w")
    await terminal.get_by_text("Address (host:port)").expect()
    # The field is selected once the dialog has refreshed: a key typed before that is selected with the
    # rest and replaced by the next key (#381; a run here lost "127"). The selection on the screen says
    # the dialog is ready; the field is then emptied explicitly rather than typed over.
    await selected(terminal, "127.0.0.1:8000")
    await terminal.press("End")
    await terminal.press(*["Backspace"] * 40)
    await terminal.type(address)
    await terminal.get_by_text(f" {address} ").expect()
    await terminal.press("Tab", "Tab", "Tab")                # Document root, Router script, the check box
    await terminal.press("Space")                            # "Open in the browser": off
    await terminal.get_by_text("[ ] Open in the browser").expect()
    await checkpoint.terminal(terminal, "web-server-dialog", "Run > Web server, with a free address and no browser")
    await terminal.press("Enter")                            # Start

    body = None
    deadline = time.monotonic() + SERVE_TIMEOUT              # the server answers: the condition, bounded in time
    while body is None and time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"http://{address}/", timeout=0.5) as answer:
                body = answer.read().decode()
        except OSError:                                      # not listening yet: refused at once
            await asyncio.sleep(0.1)                         # yields to the session between tries
    assert body == "served by divide", f"no answer from divide's php -S in {SERVE_TIMEOUT:.0f} s"
    assert any("php" in " ".join(p.cmdline()) for p in tf.marked(box.mark, box.run_id)), "no php -S of the test"
    await checkpoint.terminal(terminal, "serving", "divide's php -S answered a request from outside divide")

    await tf.alt(terminal, "x")
    await terminal.wait_exit(timeout=15_000)
    assert await tf.exit_code(terminal) == 0
    # Checked while the terminal is still open: closing it would end what is still attached to it.
    left = tf.left_behind(box.mark, box.run_id, evidence, timeout=10)  # described in the evidence
    assert left == [], "left behind:\n" + tf.describe(left)

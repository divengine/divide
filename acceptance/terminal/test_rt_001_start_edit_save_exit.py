"""RT-001 divide starts in a real terminal, takes keys, saves and exits cleanly (UC1, UC2).

Preconditions: a project with ``page.tpl`` holding ``Hello``; no settings; the installed ``divide``.
Actions: ``divide PROJECT page.tpl`` in a 120x34 terminal; type ``World ``; F2; Alt+X.
Expected: the window title and the status line are drawn; the typed text shows; after F2 the file
on disk holds ``World Hello``; divide exits with code 0; no process of the test is left.
"""
from support import processes
from support import terminal as term


async def test_start_edit_save_exit(box, evidence, checkpoint, no_process_left, terminal):
    page = box.root / "page.tpl"
    page.write_text("Hello\n", encoding="utf-8")
    await term.start(terminal, box, str(box.root), str(page))
    await terminal.get_by_text("page.tpl").expect()
    await terminal.get_by_text("Alt+X Exit").expect()      # the status line: the whole screen is drawn
    await checkpoint.terminal(terminal, "started", "divide started in a real terminal with page.tpl")

    await terminal.type("World ")
    await terminal.get_by_text("World Hello").expect()
    await terminal.press("F2")
    await terminal.get_by_text("Saved page.tpl").expect()   # divide says so...
    assert page.read_text(encoding="utf-8") == "World Hello\n"  # ...and the disk agrees
    await checkpoint.terminal(terminal, "saved", "F2 saved World Hello, and divide said so")

    await term.alt(terminal, "x")
    await terminal.wait_exit(timeout=15_000)
    assert await term.exit_code(terminal) == 0
    # Checked while the terminal is still open: closing it would end what is still attached to it.
    left = processes.left_behind(box.run_id, evidence, timeout=10)  # described in the evidence
    assert left == [], "left behind:\n" + processes.describe(left)

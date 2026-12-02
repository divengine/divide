"""RT-006 A language server and its children end with divide (UC3, UC12).

Preconditions: a project with ``a.php``; PHP and phpactor installed; no settings (Options > Language servers:
automatic, the first server found).
Actions: ``divide PROJECT PROJECT/a.php``; wait until the server runs (a process of the test); Alt+X.
Expected: the language server is a real child of divide (it carries the test's mark); divide exits with
code 0 within 15 s of Alt+X; the server and every process it started (its children, at any depth) are gone;
no process of the test is left.
"""
import asyncio
import shutil
import time

import turboframe.testing.terminal as tf

from support.terminal import divide_command

START_TIMEOUT = 60.0  # seconds phpactor may take to start on a loaded CI machine


def servers(box) -> list:
    return [p for p in tf.marked(box.mark, box.run_id) if "phpactor" in " ".join(p.cmdline())]


def serving(box) -> bool:
    return bool(servers(box))


def tree_of(processes) -> dict[int, str]:
    """The processes and all their children, by pid: what must end with divide."""
    found = {}
    for process in processes:
        for each in [process, *process.children(recursive=True)]:
            try:
                found[each.pid] = " ".join(each.cmdline())[:120]
            except Exception:  # gone meanwhile
                pass
    return found


async def test_the_language_server_ends_with_divide(php, box, evidence, checkpoint, no_process_left, terminal):
    tf.need(bool(shutil.which("phpactor")), "needs phpactor in the PATH")
    page = box.root / "a.php"
    page.write_text("<?php\nfunction total(int $a): int {\n    return $a + 1;\n}\necho total(1);\n", encoding="utf-8")
    await tf.start(terminal, divide_command(), box, str(box.root), str(page))
    await terminal.get_by_text("Alt+X Exit").expect()

    deadline = time.monotonic() + START_TIMEOUT              # the server starts: the condition, bounded in time
    while not serving(box) and time.monotonic() < deadline:
        await asyncio.sleep(0.1)                             # yields to the session between looks
    assert serving(box), f"no language server of the test after {START_TIMEOUT:.0f} s"
    server_tree = tree_of(servers(box))  # the server and what it started
    await checkpoint.terminal(terminal, "serving", "a.php open, phpactor running as divide's child")

    await tf.alt(terminal, "x")
    await terminal.wait_exit(timeout=15_000)
    assert await tf.exit_code(terminal) == 0
    # Checked while the terminal is still open: closing it would end what is still attached to it.
    left = tf.left_behind(box.mark, box.run_id, evidence, timeout=10)  # described in the evidence
    assert left == [], "left behind:\n" + tf.describe(left)
    import psutil

    alive = {pid: line for pid, line in server_tree.items() if psutil.pid_exists(pid)
             and psutil.Process(pid).status() != psutil.STATUS_ZOMBIE}
    assert alive == {}, f"the server's processes still running: {alive}"

"""RT-006 A language server and its children end with divide (UC3, UC12).

Preconditions: a project with ``a.php``; PHP and phpactor installed; no settings (Options > Language servers:
automatic, the first server found).
Actions: ``divide PROJECT PROJECT/a.php``; wait until the server runs (a process of the test); Alt+X.
Expected: the language server is a real child of divide (it carries the test's mark); divide exits with
code 0 within 15 s of Alt+X; no process of the test is left, the server and whatever it started included.
"""
import shutil

import turboframe.testing.terminal as tf

from support.terminal import divide_command


def serving(box) -> bool:
    return any("phpactor" in " ".join(p.cmdline()) for p in tf.marked(box.mark, box.run_id))


async def test_the_language_server_ends_with_divide(php, box, evidence, checkpoint, no_process_left, terminal):
    tf.need(bool(shutil.which("phpactor")), "needs phpactor in the PATH")
    page = box.root / "a.php"
    page.write_text("<?php\nfunction total(int $a): int {\n    return $a + 1;\n}\necho total(1);\n", encoding="utf-8")
    await tf.start(terminal, divide_command(), box, str(box.root), str(page))
    await terminal.get_by_text("Alt+X Exit").expect()

    for _ in range(300):                                     # the server starts: the condition, bounded
        if serving(box):
            break
        await terminal.get_by_text("Alt+X Exit").expect()    # yields to the session between tries
    assert serving(box), "no language server of the test"
    await checkpoint.terminal(terminal, "serving", "a.php open, phpactor running as divide's child")

    await tf.alt(terminal, "x")
    await terminal.wait_exit(timeout=15_000)
    assert await tf.exit_code(terminal) == 0
    # Checked while the terminal is still open: closing it would end what is still attached to it.
    left = tf.left_behind(box.mark, box.run_id, evidence, timeout=10)  # described in the evidence
    assert left == [], "left behind:\n" + tf.describe(left)

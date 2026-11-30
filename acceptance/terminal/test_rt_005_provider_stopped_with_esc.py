"""RT-005 In a real terminal, a slow provider is stopped with Esc, and divide exits leaving nothing (UC6, UC1).

Preconditions: a project with templates/page.tpl whose provider, tools/slow.php, sleeps for 60 s (its
time limit 60 s); PHP installed; no settings.
Actions: ``divide PROJECT templates/page.tpl``; Run > Refresh template data (Alt+R, H); Trust and refresh
(T); once the progress box shows, Esc; then Alt+X.
Expected: the provider's PHP (a child of divide, carrying the test's mark) is gone after Esc, long
before its 60 s; the progress box says it was stopped; divide exits with 0; no process of the test is left.
"""
import json

from support import processes
from support import terminal as term


def provider_php(run_id: str) -> list:
    return [p for p in processes.marked(run_id) if "slow.php" in " ".join(p.cmdline())]


async def test_esc_stops_a_slow_provider(php, box, evidence, checkpoint, no_process_left, terminal):
    (box.root / "templates").mkdir()
    (box.root / "tools").mkdir()
    (box.root / ".div").mkdir()
    (box.root / "templates" / "page.tpl").write_text("Hello {$name}\n", encoding="utf-8")
    (box.root / "tools" / "slow.php").write_text("<?php sleep(60); echo '{\"name\": \"late\"}';\n", encoding="utf-8")
    (box.root / ".div" / "data-files.json").write_text(json.dumps({"templates": {"templates/page.tpl": {
        "provider": {"php": "tools/slow.php", "timeout_seconds": 60}}}}), encoding="utf-8")
    await term.start(terminal, box, str(box.root), "templates/page.tpl")
    await terminal.get_by_text("Alt+X Exit").expect()

    await term.alt(terminal, "r")
    await terminal.get_by_text("Refresh template data").expect()
    await terminal.press("h")
    await terminal.get_by_text("It is not a sandbox").expect()
    await terminal.press("t")                               # Trust and refresh
    await terminal.get_by_text("Refreshing template data").expect()
    for _ in range(100):                                    # PHP has started: the condition, bounded
        if provider_php(box.run_id):
            break
        await terminal.get_by_text("Refreshing template data").expect()
    assert provider_php(box.run_id), "the provider's PHP never started"
    await checkpoint.terminal(terminal, "refreshing", "The slow provider runs under the progress box")
    await terminal.press("Escape")
    await terminal.get_by_text("Stopped").expect()
    for _ in range(100):
        if not provider_php(box.run_id):
            break
        await terminal.get_by_text("Stopped").expect()
    assert not provider_php(box.run_id), "the provider's PHP outlived Esc"
    await checkpoint.terminal(terminal, "stopped", "Esc stopped it: the box says Stopped, and its PHP is gone")

    await terminal.press("Escape")                          # close the progress box
    await term.alt(terminal, "x")
    await terminal.wait_exit(timeout=15_000)
    assert await term.exit_code(terminal) == 0
    left = processes.left_behind(box.run_id, evidence, timeout=10)
    assert left == [], "left behind:\n" + processes.describe(left)

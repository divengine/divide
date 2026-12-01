"""TurboFrame's diff viewer as divide sets it up (divide.ui.git): its editor's colours. The viewer itself
is tested in TurboFrame."""

from textual.app import App, ComposeResult

import divide.ui.git  # noqa: F401  (sets DiffView up for divide)
from turboframe.ui.diffview import DiffView

DIFF = "\n".join([
    "diff --git a/index.tpl b/index.tpl", "index 1..2 100644", "--- a/index.tpl", "+++ b/index.tpl",
    "@@ -1,4 +1,5 @@ <main>", " <main>", "-  <h1>{$title}</h1>", "+  <h1 class=\"t\">{$title}</h1>",
    "+  <p>{$tagline}</p>", "   {% footer %}", " </main>",
    "@@ -20,2 +21,2 @@", " a", "-b", "+c",
    "diff --git a/logo.png b/logo.png", "Binary files a/logo.png and b/logo.png differ", "",
])


class Host(App):
    def __init__(self) -> None:
        super().__init__()
        self.view = DiffView()
        self.chosen = []

    def compose(self) -> ComposeResult:
        yield self.view

    def on_diff_view_line_chosen(self, message) -> None:
        self.chosen.append((message.path, message.line))


async def test_the_code_keeps_the_editor_s_colours(monkeypatch):
    monkeypatch.setattr(DiffView, "store", None)  # nothing kept
    app = Host()
    async with app.run_test(size=(100, 30)) as pilot:
        view = app.view
        view.side_by_side = False
        view.show(DIFF)
        await pilot.pause()
        added = next(r for r in view.rows if r.kind == "line" and r.left.kind == "+")
        kinds = {kind for _s, _e, kind in added.left_syntax}
        assert "div.var" in kinds and any(k.startswith("html.") for k in kinds)  # a Div template's colours
        removed = next(r for r in view.rows if r.kind == "line" and r.left.kind == "-")
        assert removed.left_syntax  # the old side is coloured too
        binary = next(r for r in view.rows if r.kind == "file" and r.file.status == "binary")
        assert binary is not None



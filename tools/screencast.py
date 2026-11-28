"""Screencasts of divide: a scene, recorded frame by frame, as a GIF and an MP4.

    .venv/bin/python tools/screencast.py --out DIR [--engine autoload.php] [--music file] [scene]

A scene drives the real app on examples/shop with Textual's pilot, as the
wiki's screenshots do (see wiki_shots.py: same size, palette and drawing).
Each step is a frame with how long it stays on screen; captions are timed
with them. Then ffmpeg makes:

- DIR/<scene>.gif: the captions drawn on the picture (a GIF has no text track),
  a palette of its own and no dithering: a text screen has flat colours;
- DIR/<scene>.mp4: H.264, the captions drawn too, and music under it (--music,
  or a soft chord made by ffmpeg, as a placeholder);
- DIR/<scene>.srt: the captions, for a player or YouTube.

Nothing is saved in the example project. Needs php, a Div engine, rsvg-convert
and ffmpeg (with libass and libx264).
"""

from __future__ import annotations

import argparse
import asyncio
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import wiki_shots  # noqa: E402  (sets the interface's language before divide is imported)
from wiki_shots import DEMO, SIZE, PALETTE, rasterise, settle, until  # noqa: E402

from divide.app import Divide  # noqa: E402
from divide.ui.progress import ProgressScreen  # noqa: E402

FONT = "Liberation Sans"


@dataclass
class Recorder:
    """The frames of a scene, each with its time on screen, and the captions."""

    app: Divide
    pilot: object
    work: Path
    frames: list[list] = field(default_factory=list)  # [png, seconds, svg]
    captions: list[list] = field(default_factory=list)  # [start, end, text]
    time: float = 0.0

    async def snap(self, seconds: float, settle_first: int = 4) -> None:
        """The screen as it is now, for ``seconds`` (a frame like the one before only lasts longer)."""
        await settle(self.pilot, settle_first)
        svg = self.app.export_screenshot(title="divide")
        if self.frames and self.frames[-1][2] == svg:
            self.frames[-1][1] += seconds
        else:
            png = self.work / f"f{len(self.frames):04d}.png"
            rasterise(svg, png, self.work)
            self.frames.append([png, seconds, svg])
        self.time += seconds

    async def press(self, *keys: str, hold: float = 0.6) -> None:
        for key in keys:
            await self.pilot.press(key)
            await self.snap(hold)

    async def type(self, text: str, per: float = 0.12) -> None:
        """Typed letter by letter, as a person types."""
        for char in text:
            await self.pilot.press(char)
            await self.snap(per, 3)

    async def until(self, pred, step: float = 0.25, tries: int = 80) -> None:
        """Frames while the app works, until ``pred()``."""
        for _ in range(tries):
            if pred():
                return
            await self.snap(step, 2)
        import inspect
        raise SystemExit(f"timed out waiting for the app: lines {[f.lineno for f in inspect.stack()[1:3]]}, screen {self.app.screen!r}")

    async def go_to_file(self, name: str) -> None:
        """Ctrl+P and the file's name, as a person opens one."""
        await self.pilot.press("ctrl+p")
        await self.snap(0.4)
        await self.type(name, 0.08)
        await self.snap(0.6)
        await self.pilot.press("enter")

    async def box(self, hold: float = 1.2) -> None:
        """The progress box until its verdict, then closed by a key."""
        await self.until(lambda: isinstance(self.app.screen, ProgressScreen) and not self.app.screen.dialog.running)
        await self.snap(hold)
        await self.pilot.press("escape")

    def caption(self, text: str) -> None:
        """From now until the next caption (or the end)."""
        if self.captions and self.captions[-1][1] is None:
            self.captions[-1][1] = self.time
        self.captions.append([self.time, None, text])

    def finish(self) -> None:
        if self.captions and self.captions[-1][1] is None:
            self.captions[-1][1] = self.time


# ------------------------------------------------------------------ scenes
async def outline(rec_dir: Path) -> Recorder:
    """A template: its outline, a jump to its loop, a render, the project window's members."""
    app = Divide(DEMO, [DEMO / "index.tpl"])
    async with app.run_test(size=SIZE) as pilot:
        await settle(pilot, 10)
        rec = Recorder(app, pilot, rec_dir)
        rec.caption(tr("An IDE for developing generators with the Divengine ecosystem.", "Un IDE para desarrollar generadores con el ecosistema Divengine."))
        await rec.snap(3.0, 10)

        rec.caption(tr("Ctrl+O: the outline of the template, as a tree", "Ctrl+O: el esquema de la plantilla, como un árbol"))
        await pilot.press("ctrl+o")
        await rec.snap(2.5)
        await rec.press("down", "down", hold=0.7)

        rec.caption(tr("Enter jumps to the tag in the editor", "Enter salta a la etiqueta en el editor"))
        await pilot.press("enter")
        await rec.snap(2.5)

        rec.caption(tr("Ctrl+F9 renders the template with Div itself", "Ctrl+F9 renderiza la plantilla con el propio Div"))
        await pilot.press("ctrl+f9")
        for _ in range(40):  # the progress box, while Div works
            await rec.snap(0.25, 2)
            if isinstance(app.screen, ProgressScreen) and not app.screen.dialog.running:
                break
        await rec.snap(1.5)
        await pilot.press("escape")
        rec.caption(tr("The output, beside the template", "La salida, junto a la plantilla"))
        await rec.snap(3.0, 8)

        rec.caption(tr("Ctrl+B: the project window unfolds each file into its members", "Ctrl+B: la ventana del proyecto despliega cada archivo en sus miembros"))
        await pilot.press("ctrl+b")
        await rec.snap(1.5, 8)
        tree = app.project_window().project_tree
        target = next(c for c in tree.root.children if c.label.plain == "index.tpl")
        while tree.cursor_node is not target:
            await rec.press("down", hold=0.25)
        await rec.press("right", hold=3.0)
        rec.finish()
        await settle(pilot)
    return rec


async def tour(rec_dir: Path) -> Recorder:
    """The fundamentals, for the README: completion from the data, errors before
    rendering, a render, the render trace, the data tree, the outline, the dialector."""
    from divide.ui.tracer import TraceWindow
    index = DEMO / "index.tpl"
    app = Divide(DEMO, [index])
    async with app.run_test(size=SIZE) as pilot:
        await settle(pilot, 10)
        app.toggle_project()
        await settle(pilot)
        app.raise_window(app.window_for(index))
        await settle(pilot, 10)
        rec = Recorder(app, pilot, rec_dir)
        rec.caption(tr("An IDE for developing generators with the Divengine ecosystem.", "Un IDE para desarrollar generadores con el ecosistema Divengine."))
        await rec.snap(3.0, 10)

        rec.caption(tr("Completion from your data: {$ offers the keys of index.json", "Completado desde tus datos: {$ ofrece las claves de index.json"))
        ed = app.window_for(index).editor
        original = ed.text
        ed.move_cursor((8, 21))
        await pilot.press("end", "enter")
        await rec.snap(0.4)
        await rec.type("<p>{$")
        await rec.snap(1.6, 8)
        await rec.press("down", "down", hold=0.5)
        await pilot.press("enter")
        await rec.snap(1.8)
        for _ in range(20):  # back to the template as it was, off camera
            if ed.text == original:
                break
            await pilot.press("ctrl+z")
            await settle(pilot, 2)
        if ed.text != original:
            ed.load_text(original)
        ed.move_cursor((10, 2))

        rec.caption(tr("Errors before you render: checkout.tpl is broken on purpose", "Errores antes de renderizar: checkout.tpl está roto a propósito"))
        await rec.go_to_file("checkout")
        await rec.until(lambda: app.window_for(DEMO / "checkout.tpl") is not None)
        await rec.snap(2.0, 10)
        rec.caption(tr("Alt+F9 checks it; Alt+F8 walks through the errors", "Alt+F9 lo verifica; Alt+F8 recorre los errores"))
        await pilot.press("alt+f9")
        await rec.box()
        await rec.snap(1.5, 6)
        await rec.press("alt+f8", "alt+f8", hold=1.0)

        rec.caption(tr("Ctrl+F9 renders with the real Div engine, unsaved edits included", "Ctrl+F9 renderiza con el motor Div real, cambios sin guardar incluidos"))
        await rec.go_to_file("index.tpl")
        await rec.snap(0.8, 6)
        await pilot.press("ctrl+f9")
        await rec.box()
        await rec.snap(3.0, 8)

        rec.caption(tr("F7: the render trace replays how Div rewrote the template", "F7: la traza de render repite cómo Div reescribió la plantilla"))
        app.raise_window(app.window_for(index))
        await rec.snap(0.5, 6)
        await pilot.press("f7")
        await rec.until(lambda: isinstance(app.active_window(), TraceWindow), tries=120)
        await rec.snap(0.4)
        if isinstance(app.screen, ProgressScreen):
            await rec.box(0.6)
        await rec.snap(1.2, 6)
        await rec.press("f8", "f8", "f8", "f8", hold=0.9)
        await rec.press("space", hold=1.6)

        rec.caption(tr("Ctrl+T: the data, as code or as a tree", "Ctrl+T: los datos, como código o como árbol"))
        await rec.go_to_file("index.json")
        await rec.snap(1.2, 8)
        await pilot.press("ctrl+t")
        await rec.snap(0.8, 6)
        await rec.press("down", "down", "down", hold=0.3)
        await rec.press("space", "down", "space", hold=0.6)
        await rec.snap(1.2)

        rec.caption(tr("Ctrl+O: the outline of a template; Enter jumps to it", "Ctrl+O: el esquema de una plantilla; Enter salta a él"))
        for window in list(app.windows()):  # a tidy desktop again
            if window is not app.window_for(index) and window is not app.project_window():
                app.raise_window(window)
                await settle(pilot, 2)
                await pilot.press("alt+f3")
                await settle(pilot, 4)
        app.raise_window(app.window_for(index))
        await rec.snap(0.5, 6)
        await pilot.press("ctrl+o")
        await rec.snap(1.6, 8)
        await rec.press("down", "down", hold=0.5)
        await pilot.press("enter")
        await rec.snap(1.8)

        rec.caption(tr("Tools > Dialector: your own Div dialect, checked by Div as you build it", "Herramientas > Dialector: tu propio dialecto Div, verificado por Div mientras lo construyes"))
        await rec.go_to_file("erb.dialect")
        await rec.snap(1.0, 8)
        await pilot.press(wiki_shots.key("tools"))
        await rec.snap(0.8)
        await pilot.press("d")
        await rec.snap(0.4, 8)
        win = app.active_window()
        await rec.until(lambda: getattr(win, "verdict", None) is not None)
        await rec.press("down", "down", "down", "down", hold=0.6)
        await rec.snap(3.0, 8)
        rec.finish()
        await settle(pilot)
    return rec


def tr(en: str, es: str) -> str:
    """A caption in the interface's language (the Spanish manual gets Spanish pictures)."""
    return es if wiki_shots.LANGUAGE == "es" else en


async def wait(rec: Recorder, pred, step: float = 0.15, seconds: float = 120.0) -> None:
    """Frames while the app works on something slow (composer, the network), short on screen."""
    import time
    end = time.monotonic() + seconds
    while not pred():
        if time.monotonic() > end:
            dialog = getattr(rec.app.screen, "dialog", None)
            raise SystemExit(f"timed out: screen {rec.app.screen!r}, "
                             + ", ".join(f"{k}={getattr(dialog, k, None)!r}" for k in ("chosen", "found"))
                             + f", status {str(getattr(dialog, 'status', '') and dialog.status.render())!r}")
        await rec.pilot.pause(0.4)
        await rec.snap(step, 2)


async def completion(rec_dir: Path) -> Recorder:
    """Completion.md: the data's keys, nested keys, the templates to include, Div's tags."""
    index = DEMO / "index.tpl"
    app = Divide(DEMO, [index])
    async with app.run_test(size=SIZE) as pilot:
        await settle(pilot, 10)
        ed = app.window_for(index).editor
        ed.move_cursor((8, 21))
        await pilot.press("end", "enter")
        rec = Recorder(app, pilot, rec_dir)
        rec.caption(tr("{$ offers the keys of the template's data (index.json)",
                       "{$ ofrece las claves de los datos de la plantilla (index.json)"))
        await rec.snap(0.8, 8)
        await rec.type("<p>{$")
        await rec.snap(1.8, 8)
        await rec.press("down", hold=0.6)  # shop
        await pilot.press("enter")
        await rec.snap(0.8)
        await rec.type("</p>")
        await rec.snap(0.8)

        rec.caption(tr("A dot goes inside: the keys of cart", "Un punto entra: las claves de cart"))
        await pilot.press("enter")
        await rec.type("<p>{$cart.")
        await rec.snap(1.8, 8)
        await rec.press("down", hold=0.6)  # cart.items
        await pilot.press("enter")
        await rec.snap(0.6)
        await rec.type("</p>")
        await rec.snap(0.8)

        rec.caption(tr("{% offers the templates you can include, folder by folder",
                       "{% ofrece las plantillas que puedes incluir, carpeta a carpeta"))
        await pilot.press("enter")
        await rec.type("{% ")
        await rec.snap(1.8, 8)
        await pilot.press("enter")  # components/
        await rec.snap(1.6, 8)
        await pilot.press("enter")
        await rec.snap(1.4, 8)

        rec.caption(tr("Ctrl+Space: every Div tag of the template's dialect", "Ctrl+Espacio: todas las etiquetas Div del dialecto de la plantilla"))
        await pilot.press("end", "enter")
        await rec.type("{")
        await pilot.press("ctrl+@")
        await rec.snap(2.2, 8)
        await rec.press("down", "down", "down", hold=0.5)
        await rec.snap(1.0)
        await pilot.press("enter")
        await rec.snap(2.5, 8)
        rec.finish()
        await settle(pilot)
    return rec


async def checking(rec_dir: Path) -> Recorder:
    """Checking-Templates.md: errors as you type, Div's own check, the Messages window, a fix."""
    checkout = DEMO / "checkout.tpl"
    app = Divide(DEMO, [checkout])
    async with app.run_test(size=SIZE) as pilot:
        await settle(pilot, 10)
        ed = app.window_for(checkout).editor
        await until(pilot, lambda: ed.include_targets)
        await settle(pilot, 6)
        rec = Recorder(app, pilot, rec_dir)
        rec.caption(tr("checkout.tpl is broken on purpose: divide marks it as you type",
                       "checkout.tpl está roto a propósito: divide lo marca mientras escribes"))
        await rec.snap(3.0, 8)
        rec.caption(tr("Alt+F9 asks Div itself; the Messages window lists what is wrong",
                       "Alt+F9 le pregunta al propio Div; la ventana Mensajes lista lo que está mal"))
        await pilot.press("alt+f9")
        await rec.box()
        app.raise_window(app.window_for(checkout))  # the status line: the template's errors
        await rec.snap(2.5, 8)
        rec.caption(tr("Alt+F8 goes from one error to the next; the status line says why",
                       "Alt+F8 va de un error al siguiente; la línea de estado dice por qué"))
        await rec.press("alt+f8", hold=1.6)
        await rec.press("alt+f8", hold=1.6)
        await rec.press("alt+f8", hold=1.6)
        rec.caption(tr("[/$orders] closes a loop never opened: completion offers the one that is",
                       "[/$orders] cierra un bucle nunca abierto: el completado ofrece el que sí"))
        app.raise_window(app.window_for(checkout))
        ed.move_cursor((8, 3))
        await rec.snap(0.8, 6)
        for _ in range(6):
            await rec.press("delete", hold=0.12)
        await rec.type("c")
        await rec.snap(1.6, 8)
        await pilot.press("enter")
        await rec.snap(1.5, 10)
        rec.caption(tr("Alt+F9 again: two errors gone, the loop is closed",
                       "Alt+F9 otra vez: dos errores menos, el bucle está cerrado"))
        await pilot.press("alt+f9")
        await rec.box()
        app.raise_window(app.window_for(checkout))
        await rec.snap(3.5, 8)
        rec.finish()
        await settle(pilot)
    return rec


async def rendering(rec_dir: Path) -> Recorder:
    """Rendering.md: Ctrl+F9 with the real Div, the output beside the template, a save renders again."""
    with tempfile.TemporaryDirectory() as work:
        root = wiki_shots.shop_copy(Path(work))
        index = root / "index.tpl"
        app = Divide(root, [index])
        async with app.run_test(size=SIZE) as pilot:
            await settle(pilot, 10)
            rec = Recorder(app, pilot, rec_dir)
            rec.caption(tr("Ctrl+F9 renders the template with the real Div engine and its data",
                           "Ctrl+F9 renderiza la plantilla con el motor Div real y sus datos"))
            await rec.snap(1.5, 8)
            await pilot.press("ctrl+f9")
            await rec.box()
            await rec.snap(3.0, 8)
            rec.caption(tr("Edit the template and save (F2): the output follows",
                           "Edita la plantilla y guarda (F2): la salida la sigue"))
            app.raise_window(app.window_for(index))
            ed = app.window_for(index).editor
            ed.move_cursor((7, 15))  # inside <h1>
            await rec.snap(0.8, 6)
            await rec.type(" - {$shop}")
            await rec.snap(0.8)
            await pilot.press("f2")
            await rec.until(lambda: "Divengine" in (app.output_window().view.text if app.output_window() else ""))
            await rec.snap(3.0, 8)
            rec.caption(tr("The data too: change index.json, save, and it renders again",
                           "Los datos también: cambia index.json, guarda, y se renderiza otra vez"))
            await rec.go_to_file("index.json")
            await rec.until(lambda: app.window_for(root / "index.json") is not None)
            data = app.window_for(root / "index.json").editor
            data.move_cursor((1, 12))
            await rec.snap(0.8, 8)
            await rec.type("all of ")
            await rec.snap(0.6)
            await pilot.press("f2")
            await rec.until(lambda: "all of the divide shop" in app.output_window().view.text)
            app.raise_window(app.output_window())
            await rec.snap(3.5, 8)
            rec.finish()
            await settle(pilot)
    return rec


async def trace(rec_dir: Path) -> Recorder:
    """Render-Trace.md: F7 replays how Div rewrote the template, step by step, before and after."""
    from divide.ui.tracer import TraceWindow
    index = DEMO / "index.tpl"
    app = Divide(DEMO, [index])
    async with app.run_test(size=SIZE) as pilot:
        await settle(pilot, 10)
        rec = Recorder(app, pilot, rec_dir)
        rec.caption(tr("F7: the render trace records every step Div takes",
                       "F7: la traza de render graba cada paso que da Div"))
        await rec.snap(1.5, 8)
        await pilot.press("f7")
        await rec.until(lambda: isinstance(app.active_window(), TraceWindow), tries=160)
        if isinstance(app.screen, ProgressScreen):
            await rec.box(0.6)
        await rec.snap(2.0, 8)
        rec.caption(tr("F8 steps through it: what Div wrote in each step is green",
                       "F8 la recorre: lo que Div escribió en cada paso va en verde"))
        for _ in range(6):
            await rec.press("f8", hold=1.1)
        rec.caption(tr("Space: the template just before that step, what Div took away in red",
                       "Espacio: la plantilla justo antes de ese paso, lo que Div quitó en rojo"))
        await rec.press("space", hold=2.2)
        await rec.press("space", hold=1.6)
        rec.caption(tr("The row where Div decides a condition says what it found",
                       "La fila donde Div decide una condición dice qué encontró"))
        window = app.active_window()
        row = next((i for i, m in enumerate(window.rows) if "true" in m.label or "verdad" in m.label), None)
        if row is not None:
            window.list.focus_item(row)
        await rec.snap(3.5, 8)
        rec.finish()
        await settle(pilot)
    return rec


async def div_setup(rec_dir: Path) -> Recorder:
    """Div-Setup.md: a global set in Options > Div setup, saved, completed and rendered in a template."""
    from divide.ui.dialogs import DialogScreen
    from divide.ui.divsetup import DivSetupWindow
    with tempfile.TemporaryDirectory() as work, wiki_shots.own_engine():
        root = wiki_shots.shop_copy(Path(work))
        index = root / "index.tpl"
        app = Divide(root, [index])
        async with app.run_test(size=SIZE) as pilot:
            await settle(pilot, 10)
            rec = Recorder(app, pilot, rec_dir)
            rec.caption(tr("Options > Div setup: how Div is set up for this project, while you design",
                           "Opciones > Configuración de Div: cómo se configura Div para este proyecto mientras diseñas"))
            await rec.snap(1.2, 8)
            await pilot.press(wiki_shots.key("options"))
            await rec.snap(0.9)
            await pilot.press(wiki_shots.key("div-setup"))
            await rec.until(lambda: isinstance(app.active_window(), DivSetupWindow))
            win = app.active_window()
            await rec.until(lambda: win.check is not None, tries=200)
            await rec.snap(2.0, 8)
            rec.caption(tr("Data: a global every template gets", "Datos: un global que recibe cada plantilla"))
            await rec.press("down", "down", "down", "down", hold=0.5)
            await pilot.press("enter")
            await rec.until(lambda: isinstance(app.screen, DialogScreen))
            await rec.snap(1.0, 8)
            app.screen.dialog.inputs["data.globals"].focus()
            await rec.type('{"site": "The divide shop"}', 0.06)
            await rec.snap(1.2)
            await pilot.press("enter")
            await rec.until(lambda: not isinstance(app.screen, DialogScreen))
            await rec.snap(1.8, 8)
            rec.caption(tr("F2 saves .div/setup.json: every render, check and completion uses it",
                           "F2 guarda .div/setup.json: cada render, verificación y completado lo usa"))
            await pilot.press("f2")
            await rec.until(lambda: (root / ".div" / "setup.json").exists())
            await rec.snap(2.0, 10)
            rec.caption(tr("{$ in any template now offers it", "{$ en cualquier plantilla ya lo ofrece"))
            app.raise_window(app.window_for(index))
            ed = app.window_for(index).editor
            ed.move_cursor((8, 21))
            await pilot.press("end", "enter")
            await rec.snap(0.6, 6)
            await rec.type("<p>{$si")
            await rec.snap(2.0, 8)
            await pilot.press("enter")
            await rec.type("</p>")
            await rec.snap(0.6)
            rec.caption(tr("And Div renders it", "Y Div lo renderiza"))
            await pilot.press("ctrl+f9")
            await rec.box()
            await rec.snap(3.5, 8)
            rec.finish()
            await settle(pilot)
    return rec


async def composer(rec_dir: Path) -> Recorder:
    """Composer.md: Tools > Composer packages, Ins, Packagist searched, a package added by composer."""
    from divide.ui.composer import ComposerWindow
    from divide.ui.dialogs import DialogScreen
    with tempfile.TemporaryDirectory() as work:
        root = wiki_shots.shop_copy(Path(work))
        app = Divide(root, [root / "index.tpl"])
        async with app.run_test(size=SIZE) as pilot:
            await settle(pilot, 10)
            rec = Recorder(app, pilot, rec_dir)
            rec.caption(tr("Tools > Composer packages: what the project requires and what is installed",
                           "Herramientas > Paquetes Composer: lo que el proyecto requiere y lo instalado"))
            await rec.snap(1.0, 8)
            await pilot.press(wiki_shots.key("tools"))
            await rec.snap(0.9)
            await pilot.press(wiki_shots.key("composer"))
            await rec.until(lambda: isinstance(app.active_window(), ComposerWindow))
            win = app.active_window()
            await rec.snap(1.5, 8)
            rec.caption(tr("By vendor: bright what composer.json requires, dim what came with it",
                           "Por vendor: brillante lo que pide composer.json, tenue lo que vino"))
            await rec.press("down", hold=0.6)
            await rec.press("down", hold=2.5)
            rec.caption(tr("Ins: search Packagist as you type", "Ins: busca en Packagist mientras escribes"))
            await pilot.press("insert")
            await rec.until(lambda: isinstance(app.screen, DialogScreen))
            dialog = app.screen.dialog
            dialog.query_input.focus()
            await rec.snap(0.8, 6)
            await rec.type("divengine")
            await wait(rec, lambda: bool(dialog.found) and bool(dialog.version_input.data))
            await rec.snap(1.5, 6)
            rec.caption(tr("Choose one: the version is suggested from its newest stable one",
                           "Elige uno: la versión se sugiere a partir de la estable más nueva"))
            index = next(i for i, f in enumerate(dialog.found) if f.name == "divengine/matrix")
            await rec.press("tab", hold=0.5)  # to the packages
            for _ in range(index):
                await rec.press("down", hold=0.4)
            await wait(rec, lambda: dialog.chosen == "divengine/matrix" and dialog.version_input.data.startswith("^1"))
            await rec.snap(2.2, 6)
            rec.caption(tr("Add: composer require does it, under the progress box",
                           "Añadir: lo hace composer require, bajo el cuadro de progreso"))
            await pilot.press("enter")
            await wait(rec, lambda: all(w.is_finished for w in app.workers if w.group == "composer")
                       or (isinstance(app.screen, ProgressScreen) and not app.screen.dialog.running), step=0.2, seconds=300)
            await rec.snap(1.2, 6)
            if isinstance(app.screen, ProgressScreen):
                await pilot.press("escape")
            await wait(rec, lambda: all(w.is_finished for w in app.workers if w.group == "composer"))
            rec.caption(tr("The new package, installed", "El paquete nuevo, instalado"))
            app.raise_window(win)
            win.focus_package("divengine/matrix")
            await rec.snap(4.0, 10)
            rec.finish()
            await settle(pilot)
    return rec


SCENES = {"outline": outline, "tour": tour, "completion": completion, "checking": checking, "rendering": rendering,
          "trace": trace, "div-setup": div_setup, "composer": composer}


async def clear_and_type(rec: Recorder, line, text: str, per: float = 0.1) -> None:
    """An input line emptied as a person would (a click on it, End, Backspace...), then typed.
    (A click: inside a Turbo Vision dialog, focus() alone does not take the keys there.)"""
    await rec.pilot.click(line)
    await rec.pilot.press("end")
    for _ in range(len(line.data)):
        await rec.pilot.press("backspace")
    await rec.snap(0.3, 3)
    await rec.type(text, per)


async def dialector(rec_dir: Path) -> Recorder:
    """Dialector.md: a dialect's sections, a section edited with its preview and Div's verdict as you type."""
    from divide.ui.dialector import DialectorWindow, SectionDialog
    from divide.ui.dialogs import DialogScreen
    app = Divide(DEMO, [DEMO / "erb.dialect"])
    async with app.run_test(size=SIZE) as pilot:
        await settle(pilot, 10)
        rec = Recorder(app, pilot, rec_dir)
        rec.caption(tr("Tools > Dialector on erb.dialect: its sections, an example in it, Div's verdict",
                       "Herramientas > Dialector sobre erb.dialect: sus secciones, un ejemplo en él, el veredicto de Div"))
        await rec.snap(1.0, 8)
        await pilot.press(wiki_shots.key("tools"))
        await rec.snap(0.8)
        await pilot.press("d")
        await rec.until(lambda: isinstance(app.active_window(), DialectorWindow))
        win = app.active_window()
        await rec.until(lambda: win.verdict is not None, tries=200)
        await rec.snap(2.0, 8)
        await rec.press("down", "down", "down", "down", hold=0.5)  # Loops and iterations
        await rec.snap(1.5)
        rec.caption(tr("Enter edits the section: the preview follows every key",
                       "Enter edita la sección: la vista previa sigue cada tecla"))
        await pilot.press("enter")
        await rec.until(lambda: isinstance(app.screen, DialogScreen) and isinstance(app.screen.dialog, SectionDialog))
        dialog = app.screen.dialog
        await rec.snap(2.0, 10)
        first, second = list(dialog.inputs.values())[:2]
        await clear_and_type(rec, first, "<% for $")
        await rec.snap(2.5, 10)
        rec.caption(tr("End like the beginning: the preview marks it in red, and Div says it is not valid",
                       "El final igual que el principio: la vista previa lo marca en rojo y Div dice que no es válido"))
        end_prefix = dialog.inputs.get("DIV_TAG_LOOP_END_PREFIX")
        if end_prefix is not None:
            await clear_and_type(rec, end_prefix, "<% for $")
            await rec.until(lambda: dialog.verdict.has_class("-bad"), tries=200)
            await rec.snap(3.5, 10)
            rec.caption(tr("Fixed, and OK: the dialect file changes (F2 saves it)",
                           "Arreglada, y Aceptar: el archivo del dialecto cambia (F2 lo guarda)"))
            await clear_and_type(rec, end_prefix, "<% next $")
            await rec.until(lambda: not dialog.verdict.has_class("-bad"), tries=200)
            await rec.snap(2.0, 10)
        await pilot.press("enter")
        await rec.until(lambda: not isinstance(app.screen, DialogScreen))
        await rec.snap(3.0, 10)
        rec.finish()
        await settle(pilot)
    return rec


async def translate(rec_dir: Path) -> Recorder:
    """Translating-Templates.md: index.tpl into the ERB dialect, previewed, then opened beside it."""
    from divide.ui.dialogs import DialogScreen
    index = DEMO / "index.tpl"
    app = Divide(DEMO, [index])
    async with app.run_test(size=SIZE) as pilot:
        await settle(pilot, 10)
        rec = Recorder(app, pilot, rec_dir)
        rec.caption(tr("Tools > Translate: a template from one dialect to another, by Div",
                       "Herramientas > Traducir: una plantilla de un dialecto a otro, con Div"))
        await rec.snap(1.2, 8)
        await pilot.press(wiki_shots.key("tools"))
        await rec.snap(0.8)
        await pilot.press("t")
        await rec.until(lambda: isinstance(app.screen, DialogScreen))
        dialog = app.screen.dialog
        await rec.until(lambda: dialog.text is not None, tries=200)
        await rec.snap(1.5, 8)
        rec.caption(tr("The dialect to translate to: erb.dialect, and the preview",
                       "El dialecto de destino: erb.dialect, y la vista previa"))
        await pilot.click(dialog.target_input)
        await rec.type("erb.dialect", 0.08)
        await pilot.press("enter")
        await rec.until(lambda: "<% each" in (dialog.text or ""), tries=200)
        await rec.snap(3.0, 8)
        rec.caption(tr("Open: the translation in an editor, beside the original",
                       "Abrir: la traducción en un editor, junto al original"))
        await pilot.click("#open")
        await rec.until(lambda: not isinstance(app.screen, DialogScreen), tries=200)
        await rec.snap(0.8, 8)
        app.desktop.tile()
        await rec.snap(4.0, 10)
        rec.finish()
        await settle(pilot)
    return rec


async def data_files(rec_dir: Path) -> Recorder:
    """Data-Files.md: the data as code and as a tree; a value edited in the tree shows in the JSON."""
    data = DEMO / "index.json"
    app = Divide(DEMO, [data])
    async with app.run_test(size=SIZE) as pilot:
        await settle(pilot, 10)
        rec = Recorder(app, pilot, rec_dir)
        rec.caption(tr("index.json, the data of index.tpl: checked as you type",
                       "index.json, los datos de index.tpl: verificados mientras escribes"))
        await rec.snap(2.0, 8)
        rec.caption(tr("Ctrl+T: the same data as a tree; Space folds and unfolds",
                       "Ctrl+T: los mismos datos como un árbol; Espacio pliega y despliega"))
        await pilot.press("ctrl+t")
        await rec.snap(1.2, 8)
        await rec.press("down", "down", "down", "down", hold=0.4)  # products
        await rec.press("space", hold=0.8)
        await rec.press("down", hold=0.4)
        await rec.press("space", hold=0.8)
        await rec.press("down", "down", hold=0.5)  # price
        rec.caption(tr("Enter edits a value", "Enter edita un valor"))
        await pilot.press("enter")
        await rec.snap(1.2, 8)
        await pilot.press("end")
        for _ in range(4):
            await pilot.press("backspace")
        await rec.type("1.25")
        await rec.snap(0.8)
        await pilot.press("enter")
        await rec.snap(2.0, 8)
        rec.caption(tr("Ctrl+T again: only that value changed in the code (Ctrl+Z takes it back)",
                       "Ctrl+T otra vez: en el código solo cambió ese valor (Ctrl+Z lo deshace)"))
        await pilot.press("ctrl+t")
        await rec.snap(3.5, 8)
        rec.finish()
        await settle(pilot)
    return rec


def _xdebug_config() -> None:
    """The debugger's scenes need Xdebug: $DIVIDE_SHOT_XDEBUG (its xdebug.so) or Xdebug in php.ini."""
    import json
    config = Path(os.environ["XDG_CONFIG_HOME"]) / "divide" / "config.json"
    config.write_text(json.dumps({"palette": PALETTE, "xdebug": os.environ.get("DIVIDE_SHOT_XDEBUG") or None}), encoding="utf-8")


async def debugging(rec_dir: Path) -> Recorder:
    """Debugging-PHP.md: a breakpoint, stepping, a watch, the output."""
    _xdebug_config()
    script = DEMO / "index.php"
    app = Divide(DEMO, [script])
    async with app.run_test(size=SIZE) as pilot:
        await settle(pilot, 10)
        ed = app.window_for(script).editor
        rec = Recorder(app, pilot, rec_dir)
        rec.caption(tr("Ctrl+F8: a breakpoint", "Ctrl+F8: un punto de parada"))
        await rec.snap(1.2, 8)
        ed.move_cursor((15, 0))  # echo new div(...)
        await rec.snap(0.5)
        await rec.press("ctrl+f8", hold=1.5)
        rec.caption(tr("F8 starts the script with Xdebug and stops at its first line",
                       "F8 arranca el script con Xdebug y para en su primera línea"))
        await pilot.press("f8")
        await rec.until(lambda: app.paused, tries=400)
        await rec.snap(2.0, 8)
        rec.caption(tr("F8 steps over a line; Ctrl+F9 runs to the breakpoint",
                       "F8 pasa una línea; Ctrl+F9 corre hasta el punto de parada"))
        await pilot.press("f8")
        await rec.until(lambda: app.paused and ed.execution_row not in (None, 8), tries=400)
        await rec.snap(1.2, 6)
        await pilot.press("ctrl+f9")
        await rec.until(lambda: app.paused and ed.execution_row == 15, tries=400)
        await rec.snap(2.0, 8)
        rec.caption(tr("Ctrl+F7: a watch, shown at every stop", "Ctrl+F7: una expresión vigilada, en cada parada"))
        ed.move_cursor((13, 1))  # on $data
        await pilot.press("ctrl+f7")
        await rec.snap(1.0, 8)  # the word at the cursor, $data, already in it
        await pilot.press("end")
        await rec.type("['today']", 0.08)
        await rec.snap(0.6)
        await pilot.press("enter")
        await rec.until(lambda: app.watches_window() is not None, tries=200)
        await rec.snap(3.0, 10)
        rec.caption(tr("Ctrl+F9 runs on to the end: the page is in the Output window",
                       "Ctrl+F9 sigue hasta el final: la página queda en la ventana Salida"))
        await pilot.press("ctrl+f9")
        await rec.until(lambda: not app.paused and app.output_window() is not None, tries=400)
        await rec.snap(3.5, 10)
        rec.finish()
        await app.debug_reset()
        await settle(pilot)
    return rec


async def web_server(rec_dir: Path) -> Recorder:
    """Web-Server.md: php -S from divide, a request stopped at a breakpoint, then answered."""
    import socket
    from divide.ui.webserver import WebServerDialog
    _xdebug_config()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    script = DEMO / "index.php"
    app = Divide(DEMO, [script])
    app.open_url = lambda url, **kw: None  # no browser in a recording
    async with app.run_test(size=SIZE) as pilot:
        await settle(pilot, 10)
        ed = app.window_for(script).editor
        rec = Recorder(app, pilot, rec_dir)
        rec.caption(tr("Run > Web server: PHP's own server (php -S) on the project",
                       "Ejecutar > Servidor web: el servidor de PHP (php -S) sobre el proyecto"))
        await rec.snap(1.0, 8)
        await pilot.press(wiki_shots.key("run"))
        await rec.snap(0.8)
        await pilot.press("w")
        await rec.until(lambda: isinstance(getattr(app.screen, "dialog", None), WebServerDialog), tries=200)
        app.screen.dialog.address_input.data = f"127.0.0.1:{port}"
        await rec.snap(2.0, 8)
        await pilot.press("enter")
        await rec.until(lambda: app.serving, tries=200)
        await rec.snap(2.0, 10)
        rec.caption(tr("A breakpoint, and a request from the browser (/?page=2) stops there",
                       "Un punto de parada, y una petición del navegador (/?page=2) se detiene ahí"))
        app.raise_window(app.window_for(script))
        ed.move_cursor((13, 0))  # $data['today'] = ...
        await rec.press("ctrl+f8", hold=1.0)
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(b"GET /?page=2 HTTP/1.0\r\nHost: localhost\r\n\r\n")
        await writer.drain()
        await rec.until(lambda: app.paused, tries=400)
        app._web_tick()
        await rec.snap(2.0, 10)
        rec.caption(tr("The request's own data: $_GET in a watch", "Los datos de la petición: $_GET vigilado"))
        app.watches.append("$_GET")
        app.show_watches()
        await app.refresh_debug_windows()
        await rec.snap(3.0, 10)
        rec.caption(tr("Ctrl+F9: the page goes to the browser; the server's log keeps the request",
                       "Ctrl+F9: la página va al navegador; el registro del servidor guarda la petición"))
        await pilot.press("ctrl+f9")
        await reader.read()
        writer.close()
        await settle(pilot, 10)
        watches = app.watches_window()
        if watches is not None:  # nothing to watch once the request is answered
            app.raise_window(watches)
            await settle(pilot, 4)
            await pilot.press("alt+f3")
        app.watches.clear()
        app._web_tick()
        log = app.server_log_window()
        if log is not None:
            app.raise_window(log)
        await rec.snap(3.5, 10)
        rec.finish()
        await app.web_stop()
        await settle(pilot)
    return rec


SCENES.update({"dialector": dialector, "translate": translate, "data": data_files,
               "debugging": debugging, "web-server": web_server})


async def project_window(rec_dir: Path) -> Recorder:
    """Project-Window.md: the project's tree, a folder unfolded, a new file in it, the file type marks."""
    from divide.ui.dialogs import DialogScreen
    with tempfile.TemporaryDirectory() as work:
        root = wiki_shots.shop_copy(Path(work))
        app = Divide(root, [root / "index.tpl"])
        async with app.run_test(size=SIZE) as pilot:
            await settle(pilot, 10)
            rec = Recorder(app, pilot, rec_dir)
            rec.caption(tr("Ctrl+B: the project window, the project's files as a tree",
                           "Ctrl+B: la ventana del proyecto, sus archivos como un árbol"))
            await rec.snap(1.0, 8)
            await pilot.press("ctrl+b")
            await rec.snap(1.5, 8)
            tree = app.project_window().project_tree
            target = next(c for c in tree.root.children if c.label.plain.endswith("components"))
            while tree.cursor_node is not target:
                await rec.press("down", hold=0.3)
            rec.caption(tr("Right unfolds a folder; a template unfolds into its tags",
                           "Derecha despliega una carpeta; una plantilla se despliega en sus etiquetas"))
            await rec.press("right", hold=1.0)
            await rec.press("down", hold=0.5)
            await rec.press("right", hold=1.8)
            rec.caption(tr("Ins: a new file in that folder, opened at once",
                           "Ins: un archivo nuevo en esa carpeta, abierto al momento"))
            await pilot.press("insert")
            await rec.until(lambda: isinstance(app.screen, DialogScreen))
            await rec.snap(0.8, 8)
            await rec.type("badge.tpl", 0.1)
            await rec.snap(0.8)
            await pilot.press("enter")
            await rec.until(lambda: app.window_for(root / "components" / "badge.tpl") is not None, tries=120)
            await rec.snap(2.0, 10)
            rec.caption(tr("Options > File type marks: each kind of file with its mark",
                           "Opciones > Marcas de tipo de archivo: cada tipo de archivo con su marca"))
            app.raise_window(app.project_window())
            await rec.snap(0.6, 6)
            await pilot.press(wiki_shots.key("options"))
            await rec.snap(0.9)
            await pilot.press(wiki_shots.key("marks"))
            await rec.snap(3.5, 10)
            rec.finish()
            await settle(pilot)
    return rec


async def finding(rec_dir: Path) -> Recorder:
    """Finding-Files-and-Commands.md: go to a file, the command palette, find in files."""
    from divide.ui.dialogs import DialogScreen
    app = Divide(DEMO, [DEMO / "index.tpl"])
    async with app.run_test(size=SIZE) as pilot:
        await settle(pilot, 10)
        rec = Recorder(app, pilot, rec_dir)
        rec.caption(tr("Ctrl+P: a few letters of a file's name, Enter opens it",
                       "Ctrl+P: unas letras del nombre de un archivo, Enter lo abre"))
        await rec.snap(1.0, 8)
        await rec.go_to_file("card")
        await rec.until(lambda: app.window_for(DEMO / "components" / "card.tpl") is not None)
        await rec.snap(1.8, 8)
        rec.caption(tr("A > first: every command of the menus, by its name",
                       "Un > delante: cada orden de los menús, por su nombre"))
        await pilot.press("ctrl+p")
        await rec.snap(0.5)
        await rec.type(">" + tr("tile", "mosaico"), 0.12)
        await rec.snap(1.8, 8)
        await pilot.press("enter")
        await rec.snap(2.0, 10)
        rec.caption(tr("Shift+F2: find in files; the results in a window, Enter goes to each one",
                       "Mayús+F2: buscar en archivos; los resultados en una ventana, Enter va a cada uno"))
        await pilot.press("shift+f2")
        await rec.until(lambda: isinstance(app.screen, DialogScreen))
        await pilot.press("ctrl+a")
        await rec.type("product", 0.1)
        await rec.snap(1.0)
        await pilot.press("enter")
        await rec.until(lambda: app.find_results_window() is not None, tries=200)
        await rec.snap(1.8, 8)
        await rec.press("down", "down", hold=0.6)
        await pilot.press("enter")
        await rec.snap(3.0, 10)
        rec.finish()
        await settle(pilot)
    return rec


async def desktop(rec_dir: Path) -> Recorder:
    """The-Desktop.md: windows tiled and cascaded, the themes previewed live."""
    from divide.ui.dialogs import DialogScreen
    app = Divide(DEMO, [DEMO / "index.tpl", DEMO / "components" / "card.tpl", DEMO / "index.json"])
    async with app.run_test(size=SIZE) as pilot:
        await settle(pilot, 10)
        rec = Recorder(app, pilot, rec_dir)
        rec.caption(tr("A Turbo Vision desktop: Window > Tile puts every window side by side",
                       "Un escritorio Turbo Vision: Ventana > Mosaico pone cada ventana lado a lado"))
        await rec.snap(1.5, 8)
        await pilot.press(wiki_shots.key("window"))
        await rec.snap(0.9)
        await pilot.press(wiki_shots.key("tile"))
        await rec.snap(2.0, 8)
        rec.caption(tr("F6 goes to the next window; F5 zooms it, and back",
                       "F6 pasa a la siguiente ventana; F5 la amplía, y vuelve"))
        await rec.press("f6", hold=1.0)
        await rec.press("f6", hold=1.0)
        await rec.press("f5", hold=1.6)
        await rec.press("f5", hold=1.0)
        rec.caption(tr("Window > Cascade", "Ventana > Cascada"))
        await pilot.press(wiki_shots.key("window"))
        await rec.snap(0.9)
        await pilot.press(wiki_shots.key("cascade"))
        await rec.snap(2.0, 8)
        rec.caption(tr("Options > Colors: each theme on the whole desktop as you choose it",
                       "Opciones > Colores: cada tema en todo el escritorio mientras lo eliges"))
        await pilot.press(wiki_shots.key("options"))
        await rec.snap(0.8)
        await pilot.press(wiki_shots.key("colors"))
        await rec.until(lambda: isinstance(app.screen, DialogScreen))
        await rec.snap(1.2, 8)
        for theme in ("m", "p", "c", "f"):  # Modern dark, Turbo Pascal, Turbo C, Free Pascal
            await pilot.press(theme)
            await rec.snap(1.8, 10)
        await pilot.press("escape")
        await rec.snap(1.0, 8)
        rec.finish()
        await settle(pilot)
    return rec


async def php_lsp(rec_dir: Path) -> Recorder:
    """Editing-PHP.md and Language-Servers.md: phpactor's completion with documentation, then a signature.
    Needs phpactor in the PATH (or $DIVIDE_SHOT_LSP="name command...") and composer install in examples/shop."""
    import json
    spec = os.environ.get("DIVIDE_SHOT_LSP", "phpactor phpactor language-server").split()
    name, command = spec[0], spec[1:]
    if not shutil.which(command[0]):
        raise SystemExit(f"{command[0]} not found: set DIVIDE_SHOT_LSP")
    config = Path(os.environ["XDG_CONFIG_HOME"]) / "divide" / "config.json"
    config.write_text(json.dumps({"palette": PALETTE, "lsp": {"php": name}, "lsp_commands": {name: command}}), encoding="utf-8")
    script = DEMO / "index.php"
    app = Divide(DEMO, [script])
    async with app.run_test(size=SIZE) as pilot:
        await settle(pilot, 10)
        for _ in range(1200):  # the server starts and indexes, off camera
            if app.lsp_session("php") is not None and not app.lsp_working:
                break
            await pilot.pause(0.1)
        await settle(pilot, 10)
        ed = app.window_for(script).editor
        ed.move_cursor((16, len("echo new div('index.tpl', $data);")))
        rec = Recorder(app, pilot, rec_dir)
        rec.caption(tr("A language server (phpactor) completes PHP: Div's own methods, documented",
                       "Un servidor de lenguaje (phpactor) completa PHP: los métodos de Div, documentados"))
        await rec.snap(1.0, 8)
        await pilot.press("enter")
        await rec.type("$tpl = new div('index.tpl', $data);", 0.04)
        await pilot.press("enter")
        await rec.type("$tpl->", 0.1)
        await rec.type("par", 0.25)
        await rec.until(lambda: ed.completing and ed._doc is not None and ed._doc.display, tries=200)
        await rec.snap(3.0, 8)
        await rec.press("down", hold=1.2)
        await rec.press("up", hold=0.8)
        rec.caption(tr("Its signature over the line, the argument you are typing marked",
                       "Su firma sobre la línea, el argumento que escribes marcado"))
        await pilot.press("escape")
        await rec.type("se(", 0.15)
        await rec.until(lambda: ed.signature_shown, tries=200)
        await rec.snap(1.8, 8)
        await rec.type("true, ", 0.15)
        await rec.until(lambda: ed.signature_shown and ed._signature.mark is not None and ed._signature.mark[1] > 20, tries=200)
        await rec.snap(3.0, 8)
        rec.finish()
        await app.lsp_stop_all()
        await settle(pilot)
    return rec


async def filtering(rec_dir: Path) -> Recorder:
    """The-Desktop.md: the filter over a tree or a list: the project window, then the outline."""
    from divide.ui.outline import OutlineWindow
    with tempfile.TemporaryDirectory() as work:
        root = wiki_shots.shop_copy(Path(work))
        app = Divide(root, [root / "index.tpl"])
        async with app.run_test(size=SIZE) as pilot:
            await settle(pilot, 10)
            rec = Recorder(app, pilot, rec_dir)
            await pilot.press("ctrl+b")
            tree = app.project_window().project_tree
            rec.caption(tr("Every tree and list has a filter line above it: type, and only what holds it stays",
                           "Cada árbol y lista tiene una línea de filtro encima: escribe y solo queda lo que coincide"))
            await rec.snap(2.0, 8)
            await rec.type("card", 0.3)
            await rec.until(lambda: tree.cursor_node is not None and "card" in tree.cursor_node.label.plain, tries=120)
            await rec.snap(1.0, 8)
            rec.caption(tr("The project window looks in the whole project, folders never opened too",
                           "La ventana del proyecto busca en todo el proyecto, también en carpetas nunca abiertas"))
            await rec.snap(2.5, 8)
            rec.caption(tr("Backspace takes a letter back; Escape empties it",
                           "Retroceso quita una letra; Escape lo vacía"))
            for _ in range(4):
                await rec.press("backspace", hold=0.25)
            await rec.type("head", 0.3)
            await rec.until(lambda: tree.cursor_node is not None and "header" in tree.cursor_node.label.plain, tries=120)
            await rec.snap(1.8, 8)
            await rec.press("escape", hold=1.6)
            rec.caption(tr("The same in the outline, the data tree, Composer, the messages...",
                           "Lo mismo en el esquema, el árbol de datos, Composer, los mensajes..."))
            app.raise_window(app.window_for(root / "index.tpl"))
            await rec.snap(0.6, 6)
            await pilot.press("ctrl+o")
            await rec.until(lambda: isinstance(app.active_window(), OutlineWindow))
            outline = app.active_window().outline_tree
            await rec.until(lambda: outline.filter_counts()[1] > 0)
            await rec.snap(1.5, 8)
            await rec.type("product", 0.25)
            await rec.snap(3.5, 8)
            rec.finish()
            await settle(pilot)
    return rec


async def moving(rec_dir: Path) -> Recorder:
    """Project-Window.md: moving files: cut and paste, Move to... from the local menu, a drag onto a folder."""
    from textual import events
    from divide.ui.dialogs import DialogScreen
    with tempfile.TemporaryDirectory() as work:
        root = wiki_shots.shop_copy(Path(work))
        app = Divide(root, [root / "index.tpl"])
        async with app.run_test(size=SIZE) as pilot:
            await settle(pilot, 10)
            rec = Recorder(app, pilot, rec_dir)
            await pilot.press("ctrl+b")
            tree = app.project_window().project_tree
            await tree.reveal(root / "index.tpl")
            await rec.snap(1.2, 8)
            rec.caption(tr("Ctrl+X cuts a file: it stays dim until it is pasted (Esc: never mind)",
                           "Ctrl+X corta un archivo: queda tenue hasta pegarlo (Esc: olvidarlo)"))
            await rec.press("ctrl+x", hold=1.8)
            rec.caption(tr("Ctrl+V on another folder moves it there; its window follows",
                           "Ctrl+V en otra carpeta lo mueve allí; su ventana lo sigue"))
            layout = tree._node_for(root / "layout")
            while tree.cursor_node is not layout:
                await rec.press("up" if tree.cursor_line > layout.line else "down", hold=0.3)
            await rec.snap(0.6)
            await pilot.press("ctrl+v")
            await rec.until(lambda: tree.selected_path == root / "layout" / "index.tpl", tries=120)
            await rec.snap(2.5, 8)
            rec.caption(tr("Alt+F10 > Move to...: a folder typed or chosen with Browse, made if missing",
                           "Alt+F10 > Mover a...: una carpeta escrita o elegida con Examinar, creada si falta"))
            await tree.reveal(root / "components" / "card.tpl")
            await rec.snap(1.0, 8)
            await rec.press("alt+f10", hold=1.4)
            await pilot.press("m")
            await rec.until(lambda: isinstance(app.screen, DialogScreen))
            await rec.snap(0.8, 6)
            await clear_and_type(rec, app.screen.dialog.input, "parts", 0.15)
            await rec.snap(0.8)
            await pilot.press("enter")
            await rec.until(lambda: tree.selected_path == root / "parts" / "card.tpl", tries=120)
            await rec.snap(2.5, 8)
            rec.caption(tr("Or drag it with the mouse onto a folder: divide asks first",
                           "O arrástralo con el ratón sobre una carpeta: divide pregunta antes"))
            await tree.reveal(root / "checkout.tpl")
            await rec.snap(1.0, 8)
            source, folder = tree._node_for(root / "checkout.tpl"), tree._node_for(root / "layout")
            top = tree.scroll_offset.y
            mouse = lambda kind, line: kind(tree, 12, line - top, 0, 0, 1, False, False, False)
            tree.on_mouse_down(mouse(events.MouseDown, source.line))
            step = -1 if folder.line < source.line else 1
            for line in range(source.line + step, folder.line + step, step):
                tree.on_mouse_move(mouse(events.MouseMove, line))
                await rec.snap(0.25, 4)
            await rec.snap(1.2, 6)
            tree.on_mouse_up(mouse(events.MouseUp, folder.line))
            await rec.until(lambda: isinstance(app.screen, DialogScreen))
            await rec.snap(1.8, 6)
            await pilot.press("enter")
            await rec.until(lambda: tree.selected_path == root / "layout" / "checkout.tpl", tries=120)
            await rec.snap(3.0, 10)
            rec.finish()
            await settle(pilot)
    return rec


async def git_scene(rec_dir: Path) -> Recorder:
    """Git.md: the marks, Git > Changes and its diff, a commit, the history, the branches (wiki_shots.git_shop)."""
    from divide.ui import git as gitui
    from divide.ui.dialogs import DialogScreen
    letters = {"changes": tr("c", "c"), "history": tr("h", "h"), "branches": tr("b", "r")}
    with tempfile.TemporaryDirectory() as work:
        root = wiki_shots.git_shop(Path(work))
        app = Divide(root, [])
        async with app.run_test(size=SIZE) as pilot:
            await settle(pilot, 10)
            if app.project_window() is None:
                app.toggle_project()
            app.open_file(root / "index.tpl")
            await settle(pilot, 10)
            rec = Recorder(app, pilot, rec_dir)
            tree = app.project_window().project_tree
            await tree.reveal(root / "layout" / "footer.tpl")
            editor = app.window_for(root / "index.tpl")
            await rec.until(lambda: tree.git_files and editor.editor.change_rows, tries=120)
            app.raise_window(editor)
            rec.caption(tr("In a git repository the project window and the margin mark what changed",
                           "En un repositorio git, la ventana del proyecto y el margen marcan lo que cambió"))
            await rec.snap(3.5, 10)
            app._remove_window(app.project_window())
            rec.caption(tr("Git > Changes: the files by area, and the diff of the one under the bar",
                           "Git > Cambios: los archivos por área y el diff del que está bajo la barra"))
            await rec.press("alt+g", hold=1.2)
            await pilot.press(letters["changes"])
            await rec.until(lambda: any(isinstance(w, gitui.GitChangesWindow) for w in app.windows()))
            win = next(w for w in app.windows() if isinstance(w, gitui.GitChangesWindow))
            await rec.until(lambda: win.git_tree.last_line > 4 and win.diff.rows_text(), tries=120)
            while not (win.change is not None and win.change.path == "index.tpl"):
                await rec.press("down", hold=0.5)
                await rec.until(lambda: win.diff.rows_text())
            win.diff.side_by_side = False
            win.diff._build()
            await rec.snap(3.5, 8)
            rec.caption(tr("Tab goes to the diff; S shows it side by side (and back)",
                           "Tab pasa al diff; S lo muestra lado a lado (y vuelta)"))
            await rec.press("tab", hold=0.8)
            await rec.press("s", hold=3.5)
            await rec.press("tab", hold=0.6)
            rec.caption(tr("Space stages the file; Ctrl+K commits what is staged",
                           "Espacio lo prepara; Ctrl+K hace commit de lo preparado"))
            await rec.press("space", hold=1.8)
            await pilot.press("ctrl+k")
            await rec.until(lambda: isinstance(app.screen, DialogScreen))
            await rec.snap(0.6)
            await rec.type(tr("Classes on the home page", "Clases en la portada"), 0.07)
            await rec.snap(1.2)
            await pilot.press("ctrl+j")
            await rec.until(lambda: not isinstance(app.screen, DialogScreen), tries=120)
            await rec.until(lambda: "index.tpl" not in str(win.git_tree.root.children and
                                                            [n.label for g in win.git_tree.root.children for n in g.children]),
                            tries=120)
            await rec.snap(2.5, 8)
            rec.caption(tr("Git > History: every branch as a graph; Enter, a commit's diff",
                           "Git > Historial: todas las ramas como grafo; Enter, el diff de un commit"))
            await rec.press("alt+g", hold=0.8)
            await pilot.press(letters["history"])
            await rec.until(lambda: any(isinstance(w, gitui.GitHistoryWindow) for w in app.windows()))
            hist = next(w for w in app.windows() if isinstance(w, gitui.GitHistoryWindow))
            await rec.until(lambda: hist.git_tree.last_line > 4, tries=120)
            await rec.snap(2.0, 8)
            for _ in range(3):
                await rec.press("down", hold=0.7)
            await rec.snap(1.0, 8)
            await pilot.press("enter")
            await rec.until(lambda: any(isinstance(w, gitui.DiffWindow) for w in app.windows()), tries=120)
            await rec.snap(3.5, 10)
            await pilot.press("alt+f3")
            await rec.snap(0.6, 6)
            rec.caption(tr("Git > Branches: Enter switches to one, Ins makes one; the stashes below",
                           "Git > Ramas: Enter cambia a una, Ins crea otra; los stashes debajo"))
            await rec.press("alt+g", hold=0.8)
            await pilot.press(letters["branches"])
            await rec.until(lambda: any(isinstance(w, gitui.GitBranchesWindow) for w in app.windows()))
            await rec.snap(1.5, 10)
            await rec.press("down", hold=0.8)
            await rec.press("down", hold=3.5)
            rec.finish()
            await settle(pilot)
    return rec


SCENES.update({"project": project_window, "finding": finding, "desktop": desktop, "php-lsp": php_lsp,
                "filter": filtering, "moving": moving, "git": git_scene})


async def flow_functions(rec_dir: Path) -> Recorder:
    """Flow-Functions.md: on a copy of examples/generator (composer install there), a Module and a
    Function made from the Flow Designer, its PHP written, a new Step that uses it, the Flow run."""
    from divide.app import CM_FLOW_DESIGN
    from divide.ui.flow import FlowDialog, save_flow_settings
    from divide.ui.flowboard import FlowDesignWindow
    from divide.ui.flowfunctions import FunctionDialog, FunctionsWindow, ModuleDialog
    from divide.ui.flowmodel import StepDialog
    from divide.ui.windows import EditorWindow
    example = Path(__file__).resolve().parent.parent / "examples" / "generator"
    if not (example / "vendor" / "divengine" / "runner" / "bin" / "run.php").is_file():
        sys.exit("composer install in examples/generator first")
    root = rec_dir.parent / "generator"
    shutil.copytree(example, root, ignore=shutil.ignore_patterns("*.context.json", "build"))
    flow = root / "flows" / "generate_php_dto.yml"
    save_flow_settings(flow.resolve(), {"context": "generate.json", "root": "", "save": ""})
    app = Divide(root, [flow])

    def dialog(kind):
        return isinstance(getattr(app.screen, "dialog", None), kind)

    async with app.run_test(size=SIZE) as pilot:
        await settle(pilot, 10)
        app.run_command(CM_FLOW_DESIGN)
        await until(pilot, lambda: isinstance(app.active_window(), FlowDesignWindow), tries=200)
        designer = app.active_window()
        await until(pilot, lambda: id(designer.source.editor) in app._flow_checks, tries=300)
        rec = Recorder(app, pilot, rec_dir)
        rec.caption(tr("The generator's Flow: its Steps name Functions, PHP files in Modules",
                       "El Flow del generador: sus Steps nombran Functions, archivos PHP en Modules"))
        await rec.snap(2.0, 8)
        rec.caption(tr("F: the Modules, the Functions and the Steps that use each one",
                       "F: los Modules, las Functions y los Steps que usan cada una"))
        await pilot.press("f")
        await rec.until(lambda: isinstance(app.active_window(), FunctionsWindow) and app.active_window().catalog is not None)
        await rec.snap(1.2, 8)
        await rec.press("down", "down", "down", "down", "down", "down", "down", hold=0.35)
        await rec.press("right", hold=1.0)
        await rec.press("right", hold=1.6)

        rec.caption(tr("Shift+Ins: a new Module, a folder of the function root",
                       "Shift+Ins: un Module nuevo, una carpeta de la raíz de funciones"))
        await pilot.press("shift+insert")
        await rec.until(lambda: dialog(ModuleDialog))
        await rec.snap(0.6)
        await rec.type("publish")
        await rec.snap(1.4)
        await pilot.press("enter")
        await rec.until(lambda: not dialog(ModuleDialog))
        await rec.snap(1.2, 8)

        rec.caption(tr("Ins: a Function in it, an activity or a condition, from a template",
                       "Ins: una Function dentro, activity o condition, desde una plantilla"))
        await pilot.press("insert")
        await rec.until(lambda: dialog(FunctionDialog))
        await rec.snap(0.6)
        await rec.type("stamp")
        await rec.snap(2.2)
        await pilot.press("enter")
        await rec.until(lambda: isinstance(app.active_window(), EditorWindow) and app.active_window().path.name == "stamp.php")
        await rec.snap(2.2, 8)

        rec.caption(tr("Ordinary PHP in the PHP editor: write it, F2 saves it",
                       "PHP normal en el editor de PHP: escríbelo, F2 lo guarda"))
        await rec.press("down", "end", hold=0.3)
        for _ in range(5):
            await pilot.press("backspace")
        await rec.snap(0.3)
        await rec.type("'stamped';", 0.08)
        await rec.press("f2", hold=1.4)

        rec.caption(tr("A new Step that uses it: Down offers the Module's Functions",
                       "Un Step nuevo que la usa: Abajo ofrece las Functions del Module"))
        app.raise_window(designer)
        designer.select(("step", "main", "report"))
        await rec.snap(1.0, 8)
        await pilot.press("insert")
        await rec.until(lambda: dialog(StepDialog))
        await rec.type("stamp", 0.1)
        step = app.screen.dialog
        step.inputs["module"].focus()
        await rec.snap(0.4)
        await rec.type("publish", 0.08)
        step.inputs["activity"].focus()
        await rec.snap(0.4)
        await rec.press("down", hold=1.4)
        await rec.press("enter", hold=1.0)
        await rec.snap(0.8)
        await pilot.press("alt+k")
        await rec.until(lambda: not dialog(StepDialog))
        await rec.snap(2.2, 8)

        rec.caption(tr("Ctrl+F9: Runner runs it, the new Step's result in the context",
                       "Ctrl+F9: Runner lo ejecuta, el resultado del Step nuevo en el contexto"))
        await pilot.press("ctrl+f9")
        await rec.until(lambda: dialog(FlowDialog), tries=200)
        await rec.snap(1.4)
        await pilot.press("enter")
        await rec.box()
        await rec.until(lambda: app.output_window() is not None and '"stamp":' in app.output_window().view.text, tries=400)
        out = app.output_window()
        lines = out.view.text.split("\n")
        row = next((i for i, line in enumerate(lines) if line.strip().startswith('"stamp":')), 0)
        if hasattr(out.view, "move_cursor"):
            out.view.move_cursor((row, 0), center=True)
        else:
            out.view.scroll_to(y=max(0, row - 8), animate=False)
        await rec.snap(4.0, 8)
        rec.finish()
        await settle(pilot)
    return rec


SCENES["flow-functions"] = flow_functions


async def function_test(rec_dir: Path) -> Recorder:
    """Flow-Functions.md, Test a Function: T on a Step, a JSON context, Run and its report, then
    Debug: stopped in the Function, a step, on to the same report (Xdebug: DIVIDE_XDEBUG or php.ini)."""
    from divide import config as _config
    from divide.app import CM_FLOW_DESIGN
    from divide.ui.flowboard import FlowDesignWindow
    from divide.ui.functest import FunctionTestDialog
    example = Path(__file__).resolve().parent.parent / "examples" / "generator"
    if not (example / "vendor" / "divengine" / "runner" / "bin" / "run.php").is_file():
        sys.exit("composer install in examples/generator first")
    if os.environ.get("DIVIDE_XDEBUG"):
        settings = _config.load()
        settings["xdebug"] = os.environ["DIVIDE_XDEBUG"]
        _config.save(settings)
    root = rec_dir.parent / "generator"
    shutil.copytree(example, root, ignore=shutil.ignore_patterns("*.context.json", "build"))
    app = Divide(root, [root / "flows" / "generate_php_dto.yml"])

    def dialog():
        return getattr(app.screen, "dialog", None) if isinstance(getattr(app.screen, "dialog", None), FunctionTestDialog) else None

    async with app.run_test(size=SIZE) as pilot:
        await settle(pilot, 10)
        app.run_command(CM_FLOW_DESIGN)
        await until(pilot, lambda: isinstance(app.active_window(), FlowDesignWindow), tries=200)
        designer = app.active_window()
        await until(pilot, lambda: id(designer.source.editor) in app._flow_checks, tries=300)
        designer.select(("step", "validate", "identifiers"))
        rec = Recorder(app, pilot, rec_dir)
        rec.caption(tr("T on a Step: test its Function on its own, with a JSON context",
                       "T en un Step: probar su Function sola, con un contexto JSON"))
        await rec.snap(1.6, 8)
        await pilot.press("t")
        await rec.until(lambda: dialog() is not None)
        await rec.snap(1.0)
        text = '{"dto": {"class": "package", "fields": [{"name": "id"}, {"name": "id"}]}, "problems": [], "trail": []}'
        for end in range(8, len(text) + 8, 8):  # as typed (JSON's punctuation has no key names)
            dialog().context_input.data = text[:end]
            await rec.snap(0.12, 2)
        await rec.snap(0.8)
        rec.caption(tr("What it should return, if you like; and a warning: this is real PHP",
                       "Lo que debería devolver, si quieres; y un aviso: es PHP real"))
        dialog().return_input.tv_select_self()
        await rec.snap(0.3)
        await rec.type("2")
        await rec.snap(2.4)
        rec.caption(tr("Run: the return, the context's changes, stdout and stderr, apart",
                       "Ejecutar: lo devuelto, los cambios del contexto, stdout y stderr, por separado"))
        dialog().query_one("#run").press()
        await rec.until(lambda: app.output_window() is not None and "validate:identifiers" in app.output_window().view.text, tries=400)
        await rec.snap(0.4, 8)
        from divide.ui.progress import ProgressScreen
        if isinstance(app.screen, ProgressScreen):
            await pilot.press("escape")
        await rec.snap(4.0, 8)
        rec.caption(tr("Debug: the same call in the debugger, stopped in the Function",
                       "Depurar: la misma llamada en el depurador, parada en la Function"))
        app.raise_window(designer)
        designer.board_view.focus()
        await rec.snap(0.8, 6)
        await pilot.press("t")
        await rec.until(lambda: dialog() is not None)
        await rec.snap(1.0)
        dialog().query_one("#debug").press()
        await rec.until(lambda: app.paused, tries=400)
        await rec.snap(2.0, 8)
        rec.caption(tr("F8 steps, Ctrl+F9 goes on: the report again when it ends",
                       "F8 avanza, Ctrl+F9 sigue: el informe otra vez al terminar"))
        await rec.press("f8", "f8", "f8", hold=0.9)
        await pilot.press("ctrl+f9")
        await rec.until(lambda: app.session is None, tries=400)
        await rec.snap(3.5, 8)
        rec.finish()
        await settle(pilot)
    return rec


SCENES["function-test"] = function_test


async def flow_simulation(rec_dir: Path) -> Recorder:
    """Flow-Simulation.md: S on the board, the doubles ready, Simulate; the playback from the start with
    F8, the call and the jump that retries, the pause; Ctrl+F9 resumes it in a new process."""
    from divide.app import CM_FLOW_DESIGN
    from divide.ui.flowboard import FlowDesignWindow
    from divide.ui.progress import ProgressScreen
    from divide.ui.simulate import SimulationDialog, SimulationWindow
    example = Path(__file__).resolve().parent.parent / "examples" / "runner"
    if not (example / "vendor" / "divengine" / "runner" / "bin" / "run.php").is_file():
        sys.exit("composer install in examples/runner first (Runner 0.3 or newer)")
    root = rec_dir.parent / "runner"
    shutil.copytree(example, root, ignore=shutil.ignore_patterns("vendor", "composer.lock", "simulation", "runner"))
    (root / "vendor").symlink_to(example / "vendor", target_is_directory=True)
    app = Divide(root, [root / "flows" / "fulfil.yml"])

    def dialog():
        d = getattr(app.screen, "dialog", None)
        return d if isinstance(d, SimulationDialog) else None

    async def box_done():
        await rec.until(lambda: not isinstance(app.screen, ProgressScreen) or not app.screen.dialog.running, tries=400)
        if isinstance(app.screen, ProgressScreen):
            await rec.snap(0.8)
            await pilot.press("escape")

    async with app.run_test(size=SIZE) as pilot:
        await settle(pilot, 10)
        app.run_command(CM_FLOW_DESIGN)
        await until(pilot, lambda: type(app.active_window()) is FlowDesignWindow, tries=200)
        designer = app.active_window()
        await until(pilot, lambda: id(designer.source.editor) in app._flow_checks, tries=300)
        designer.board_view.focus()
        rec = Recorder(app, pilot, rec_dir)
        rec.caption(tr("S on the board: simulate the Flow, its Functions answered by test doubles",
                       "S en el tablero: simular el Flow, sus Functions respondidas por dobles de prueba"))
        await rec.snap(1.6, 8)
        await pilot.press("s")
        await rec.until(lambda: dialog() is not None)
        await rec.snap(1.0)
        text = '{"items": [{"price": 10, "qty": 2}, {"price": 5, "qty": 1}]}'
        for end in range(8, len(text) + 8, 8):
            dialog().context_input.data = text[:end]
            await rec.snap(0.12, 2)
        rec.caption(tr("Every function has a double: nothing of the project's PHP will run",
                       "Cada función tiene un doble: no se ejecutará nada del PHP del proyecto"))
        await rec.snap(2.6)
        dialog().query_one("#simulate").press()
        await rec.until(lambda: isinstance(app.active_window(), SimulationWindow), tries=400)
        await box_done()
        win = app.active_window()
        win.board_view.focus()
        rec.caption(tr("Runner simulated it and paused; the board, read-only, shows where",
                       "Runner lo simuló y se pausó; el tablero, de solo lectura, muestra dónde"))
        await rec.snap(3.0, 8)
        rec.caption(tr("Ctrl+Home, then F8: Step by Step from the start; nothing runs again",
                       "Ctrl+Inicio y F8: Step a Step desde el principio; nada se vuelve a ejecutar"))
        await rec.press("ctrl+home", hold=1.0)
        await rec.press("f8", "f8", "f8", "f8", hold=0.9)
        rec.caption(tr("F7, event by event: the call into stock, the jump that retries",
                       "F7, evento a evento: el call a stock, el jump que reintenta"))
        await rec.press("f8", "f8", hold=0.7)
        for _ in range(6):
            await rec.press("f7", hold=0.5)
        await rec.snap(1.6)
        rec.caption(tr("Ctrl+F9 resumes the pause in a new process; the playback goes on",
                       "Ctrl+F9 reanuda la pausa en un proceso nuevo; la reproducción sigue"))
        await rec.press("ctrl+end", hold=1.2)
        await pilot.press("ctrl+f9")
        await rec.until(lambda: win.playback.segments == 2, tries=400)
        await box_done()
        await rec.snap(3.5, 8)
        rec.finish()
        await settle(pilot)
    return rec


SCENES["flow-simulation"] = flow_simulation


async def function_mock_simulation(rec_dir: Path) -> Recorder:
    """Function-Mock-Simulation.md: a demonstration Function written for injection; Run > Mock Simulation
    of a Function, its banner (real PHP, not a sandbox), the doubles the scan found and the question about
    their nulls, the doubles given, the project's opt-in; the playback line by line in the Function's code,
    and the result (Xdebug: DIVIDE_XDEBUG or php.ini)."""
    from divide.app import CM_FUNCTION_SIMULATE  # noqa: F401  (the menu opens it here)
    from divide.ui.dialogs import MessageBox
    from divide.ui.funcsim import FunctionPlaybackWindow, FunctionSimulationDialog
    wiki_shots.mock_xdebug()
    root = wiki_shots.mock_project(rec_dir.parent)
    app = Divide(root, [root / "functions" / "checkout.php"])

    def dialog(kind=FunctionSimulationDialog):
        d = getattr(app.screen, "dialog", None)
        return d if isinstance(d, kind) else None

    async def typed(field, text: str) -> None:
        for end in range(8, len(text) + 8, 8):  # as typed (JSON's punctuation has no key names)
            field.data = text[:end]
            await rec.snap(0.1, 2)
        dialog().show_state()

    async with app.run_test(size=SIZE) as pilot:
        await settle(pilot, 10)
        rec = Recorder(app, pilot, rec_dir)
        rec.caption(tr("A Function written for injection: what it needs comes from its context",
                       "Una Function escrita para inyección: lo que necesita viene de su contexto"))
        await rec.snap(2.4, 8)
        rec.caption(tr("Run > Mock Simulation of a Function (Shift+T on a Step does the same)",
                       "Ejecutar > Mock Simulation de una Function (Shift+T en un Step hace lo mismo)"))
        await rec.press(wiki_shots.key("run"), hold=1.4)
        await pilot.press("k")
        await rec.until(lambda: dialog() is not None)
        await rec.until(lambda: str(dialog().about.render()).strip())
        rec.caption(tr("MOCK SIMULATION: real PHP runs, only declared dependencies are replaced",
                       "MOCK SIMULATION: se ejecuta PHP real, solo se reemplazan las dependencias declaradas"))
        await rec.snap(3.2)
        rec.caption(tr("The context; the doubles were found by reading the file, answering null",
                       "El contexto; los dobles salen de leer el archivo, y responden null"))
        await typed(dialog().context_input, wiki_shots.MOCK_CONTEXT)
        await rec.snap(2.4)
        rec.caption(tr("Null is asked about, never assumed: Back, to give them a value",
                       "Null se pregunta, nunca se supone: Volver, para darles un valor"))
        await pilot.press("alt+m")
        await rec.until(lambda: dialog(MessageBox) is not None)
        await rec.snap(3.0)
        await pilot.press("escape")
        await rec.until(lambda: dialog() is not None)
        await typed(dialog().doubles_input, wiki_shots.MOCK_DOUBLES)
        await rec.snap(1.6)
        rec.caption(tr("The first time in a project, it asks to be allowed: it runs real PHP",
                       "La primera vez en un proyecto pide permiso: ejecuta PHP real"))
        await pilot.press("alt+m")
        await rec.until(lambda: dialog(MessageBox) is not None)
        await rec.snap(3.2)
        await pilot.press("a" if wiki_shots.LANGUAGE == "en" else "p")
        rec.caption(tr("One real run; its summary: the Function's output, exit code, lines",
                       "Una ejecución real; su resumen: salida de la Function, código, líneas"))
        await rec.box()
        await rec.until(lambda: isinstance(app.active_window(), FunctionPlaybackWindow))
        rec.caption(tr("Its lines, replayed in its code: the locals and the context before each one",
                       "Sus líneas, reproducidas en su código: las locales y el contexto antes de cada una"))
        await rec.snap(2.2, 8)
        await rec.press("f7", "f7", "f7", "f7", "f7", "f7", hold=0.8)
        rec.caption(tr("The doubles' calls and the result; moving only moves a cursor, nothing runs",
                       "Las llamadas a los dobles y el resultado; moverse solo mueve un cursor, no se ejecuta nada"))
        await rec.press("f8", "f8", hold=1.0)
        await rec.press("ctrl+end", hold=3.0)
        await rec.press("ctrl+home", hold=1.6)
        rec.finish()
        await settle(pilot)
    return rec


SCENES["function-mock-simulation"] = function_mock_simulation


# ------------------------------------------------------------------ output
def _stamp(seconds: float) -> str:
    ms = round(seconds * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def write_srt(rec: Recorder, path: Path) -> None:
    lines = []
    for n, (start, end, text) in enumerate(rec.captions, 1):
        lines += [str(n), f"{_stamp(start)} --> {_stamp(end)}", text, ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def write_concat(rec: Recorder, path: Path) -> None:
    """ffmpeg's concat list: each frame and how long it stays (the last one twice, as it asks)."""
    lines = []
    for png, seconds, _svg in rec.frames:
        lines += [f"file '{png}'", f"duration {seconds:.3f}"]
    lines.append(f"file '{rec.frames[-1][0]}'")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def ffmpeg(*args: str) -> None:
    subprocess.run(["nice", "-n", "10", "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args], check=True)


BAND = 0.085  # the captions' band below the screen, as a part of the screen's height


def frame_size(png: Path) -> tuple[int, int]:
    data = png.read_bytes()[16:24]  # the PNG's IHDR: width, height
    return int.from_bytes(data[:4], "big"), int.from_bytes(data[4:], "big")


def _ass_time(seconds: float) -> str:
    cs = round(seconds * 100)
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def captions_ass(rec: Recorder, width: int, path: Path) -> tuple[int, int, int]:
    """The captions as ASS for a video ``width`` wide: centred in a dark band below
    the screen, never over it. Returns (screen height, band height, video height)."""
    w, h = frame_size(rec.frames[0][0])
    screen = round(h * width / w / 2) * 2
    band = round(screen * BAND / 2) * 2
    size = round(band * 0.5)
    lines = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {width}", f"PlayResY: {screen + band}",
             "WrapStyle: 0", "", "[V4+ Styles]",
             "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, Italic, "
             "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV",
             f"Style: Caption,{FONT},{size},&H00F0F0F0,&H00000000,&H00000000,0,0,1,0,0,2,20,20,{(band - size) // 2}",
             "", "[Events]", "Format: Layer, Start, End, Style, Text"]
    # A GIF counts in hundredths and ffmpeg floors each frame's start (7.05 s comes out 7.04 s), so a
    # frame could begin just before its caption and show the one before: captions start 15 ms early
    # (less than the shortest frame; the error is under a hundredth and does not add up).
    early = 0.015
    for n, (start, end, text) in enumerate(rec.captions):
        end = end + 0.1 if n == len(rec.captions) - 1 else end - early  # the last one, to the very end
        lines.append(f"Dialogue: 0,{_ass_time(max(0.0, start - early))},{_ass_time(max(0.0, end))},Caption,{text}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return screen, band, screen + band


def captioned(rec: Recorder, width: int, work: Path) -> str:
    """The filters: the screen scaled to ``width``, the band below it, the captions in it."""
    ass = work / f"captions-{width}.ass"
    screen, band, _total = captions_ass(rec, width, ass)
    return (f"scale={width}:{screen}:flags=lanczos,pad={width}:{screen + band}:0:0:color=0x16181d,"
            f"ass={ass}")


def make_gif(rec: Recorder, concat: Path, work: Path, out: Path, width: int = 900, colors: int = 64) -> None:
    # one GIF frame per frame of the scene, each with its own delay: a still screen costs nothing
    ffmpeg("-f", "concat", "-safe", "0", "-i", str(concat), "-vf",
           f"{captioned(rec, width, work)},"
           f"split[a][b];[a]palettegen=max_colors={colors}:stats_mode=full[p];[b][p]paletteuse=dither=none:diff_mode=rectangle",
           "-fps_mode", "vfr", str(out))


def make_music(seconds: float, out: Path) -> None:
    """A placeholder: a soft A minor chord that breathes, fading in and out."""
    chord = "+".join(f"{a}*sin(2*PI*{f}*t)" for a, f in ((0.10, 110), (0.07, 220), (0.05, 261.63), (0.04, 329.63)))
    ffmpeg("-f", "lavfi", "-i", f"aevalsrc='({chord})*(0.7+0.3*sin(2*PI*0.2*t))':s=44100:d={seconds:.2f}",
           "-af", f"afade=t=in:d=2,afade=t=out:st={max(0.0, seconds - 3):.2f}:d=3,volume=0.6", str(out))


def make_mp4(rec: Recorder, concat: Path, work: Path, music: Path, out: Path, width: int = 1280) -> None:
    ffmpeg("-f", "concat", "-safe", "0", "-i", str(concat), "-i", str(music), "-vf",
           f"fps=25,{captioned(rec, width, work)},format=yuv420p",
           "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-tune", "stillimage",
           "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(out))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", required=True, type=Path, help="folder for the GIF, the MP4 and the SRT")
    parser.add_argument("--engine", help="Div engine (default: $DIVIDE_DIV_PHP)")
    parser.add_argument("--music", type=Path, help="music under the video (default: a placeholder chord)")
    parser.add_argument("--gif-width", type=int, default=900, help="the GIF's width in pixels (default 900)")
    parser.add_argument("--gif-colors", type=int, default=64, help="the GIF's palette (default 64 colours)")
    parser.add_argument("--gif-only", action="store_true", help="no MP4 (the wiki takes the GIF)")
    parser.add_argument("scene", nargs="?", default="outline", choices=sorted(SCENES))
    args = parser.parse_args()
    engine = args.engine or os.environ.get("DIVIDE_DIV_PHP")
    if not engine or not Path(engine).is_file():
        sys.exit("A Div engine is needed: --engine or DIVIDE_DIV_PHP (vendor/autoload.php or src/div.php)")
    for tool in ("php", "rsvg-convert", "ffmpeg"):
        if not shutil.which(tool):
            sys.exit(f"{tool} not found in PATH")
    os.environ["DIVIDE_DIV_PHP"] = str(Path(engine).resolve())
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as work_dir:
        work = Path(work_dir)
        os.environ["XDG_CONFIG_HOME"] = str(work / "config")
        os.environ["DIV_HOME"] = str(work / "div-home")  # nor the user's Div setup, nor what they trust
        (work / "config" / "divide").mkdir(parents=True)
        (work / "config" / "divide" / "config.json").write_text(f'{{"palette": "{PALETTE}"}}', encoding="utf-8")
        frames = work / "frames"
        frames.mkdir()
        rec = asyncio.run(SCENES[args.scene](frames))
        print(f"{len(rec.frames)} frames, {rec.time:.1f} s")
        if os.environ.get("SCREENCAST_DEBUG"):  # each frame's start and length, and the captions' times
            start = 0.0
            for png, seconds, _svg in rec.frames:
                print(f"  frame {png.name} {start:7.2f} +{seconds:.2f}")
                start += seconds
            for begin, end, text in rec.captions:
                print(f"  caption {begin:7.2f}-{end:7.2f} {text}")
        srt, concat = out / f"{args.scene}.srt", work / "frames.txt"
        write_srt(rec, srt)
        write_concat(rec, concat)
        make_gif(rec, concat, work, out / f"{args.scene}.gif", args.gif_width, args.gif_colors)
        print("saved", out / f"{args.scene}.gif")
        if args.gif_only:
            return
        music = args.music
        if music is None:
            music = work / "music.wav"
            make_music(rec.time, music)
        make_mp4(rec, concat, work, music, out / f"{args.scene}.mp4")
        print("saved", out / f"{args.scene}.mp4")


if __name__ == "__main__":
    main()

"""Custom tabs on the Qt window: opened by their id, listed, designed in the editor,
run - the person's own command with a value from a slider, a tool of the app set
up on its own page, their own Python code once turned on - and used as a step of
the All-in-One Builder."""

from __future__ import annotations

from typing import Any

import pytest

from core import custom_tabs as ct
from core import ffmpeg as ff
from core import settings

pytestmark = [pytest.mark.qt]


@pytest.fixture
def fresh(qt):
    """No custom tabs before or after (and Python blocks off)."""
    from core import custom_manage as manage

    def clear() -> None:
        for d in manage.designs():
            manage.remove(d.id)
        settings.CUSTOM_PYTHON.set(False)

    clear()
    yield
    qt.wait_idle(60)  # previews of the result being made
    clear()


def _open(qt: Any, design: ct.TabDesign) -> Any:
    from core import custom_manage as manage

    manage.put(design)
    page = qt.open(design.id)
    qt.pump(0.2)
    return page


def _block(page: Any, kind: ct.BlockKind) -> Any:
    return next(v for v in page.views() if v.block.kind is kind)


def _run(qt: Any, page: Any, out: str) -> None:
    _block(page, ct.BlockKind.OUTPUT).set(out)
    page.render()
    qt.wait_idle(240)
    assert not qt.messages("error"), qt.asked
    assert not qt.messages("warning"), qt.asked


def test_a_new_tab_is_listed_opened_moved_and_deleted(qt, fresh):
    from core import custom_manage as manage

    design = ct.starter("Shrinker", "📉")
    page = _open(qt, design)
    assert page.design.id == design.id
    assert "Shrinker" in qt.texts(design.id)
    keys = [i["key"] for s in qt.window.tools.sidebar for i in s["items"]]
    assert design.id in keys  # in "My tabs"
    page.editor.moveTo("AUDIO")
    assert manage.find(design.id).category == "AUDIO"  # type: ignore[union-attr]
    audio = next(s for s in qt.window.tools.sidebar if s["id"] == "AUDIO")
    assert design.id in [i["key"] for i in audio["items"]]
    page.editor.toggleFavourite()
    assert manage.is_favourite(design.id)
    qt.answer(0)  # yes, delete it
    page.editor.delete()
    qt.pump(0.3)
    assert manage.find(design.id) is None
    assert design.id not in qt.shell.pages()
    assert qt.root.property("current") != design.id
    assert design.id not in settings.FAVOURITE_TABS.get()


def test_the_editor_adds_moves_copies_and_removes_blocks(qt, fresh):
    from core import custom_manage as manage

    page = _open(qt, ct.starter("Blocks"))
    ed = page.editor
    page.toggleEdit()
    qt.pump(0.2)
    assert "Drop a block here to add it at the end" in qt.texts(page.design.id)
    kinds = [b.kind for b in page.design.blocks]
    uid = ed.add("slider", 1)
    assert page.design.blocks[1].uid == uid and ed.selected == uid
    assert page.design.blocks[1].options["high"] == 100.0  # its fields' starting values
    ed.move(uid, len(page.design.blocks))  # to the end
    assert page.design.blocks[-1].uid == uid
    ed.move(uid, 0)  # to the top
    assert page.design.blocks[0].uid == uid
    ed.nudge(uid, 1)
    assert page.design.blocks[1].uid == uid
    ed.copy(uid)
    assert page.design.blocks[2].kind is ct.BlockKind.SLIDER
    ed.remove(ed.selected)
    ed.remove(uid)
    assert [b.kind for b in page.design.blocks] == kinds
    stored = manage.find(page.design.id)
    assert stored is not None and [b.kind for b in stored.blocks] == kinds  # kept
    page.toggleEdit()


def test_block_settings_and_the_tabs_own(qt, fresh):
    from core import custom_manage as manage

    page = _open(qt, ct.starter("Settings"))
    ed = page.editor
    uid = ed.add("choice", -1)
    fields = {f["key"]: f for f in ed.fields(uid)}
    assert fields["choices"]["kind"] == "lines" and fields["name"]["hint"]
    ed.setOption(uid, "choices", "Fast = ultrafast\nSlow = veryslow")
    ed.setOption(uid, "name", "preset")
    choice = page.ctx.views[uid]
    assert choice.names == ["Fast", "Slow"] and choice.value() == "ultrafast"
    buttons = next(b for b in page.design.blocks if b.kind is ct.BlockKind.BUTTONS)
    ed.setOption(buttons.uid, "buttons", ["run", "copy_commands"])
    view = page.ctx.views[buttons.uid]
    assert [b["id"] for b in view.buttons] == ["run", "copy_commands"]
    ed.rename("Renamed")
    ed.setWords("What it's for")
    stored = manage.find(page.design.id)
    assert stored is not None and stored.name == "Renamed" and stored.blurb == "What it's for"
    assert page.tabName == "Renamed"


@pytest.mark.ffmpeg
def test_own_command_with_a_slider_value(qt, fresh, media, outdir):
    page = _open(qt, ct.starter("Narrow"))
    uid = page.editor.add("slider", 1, {"name": "w", "low": 160, "high": 640, "start": 320})
    command = next(b for b in page.design.blocks if b.kind is ct.BlockKind.COMMAND)
    page.editor.setOption(
        command.uid,
        "command",
        "-i {source} -vf scale={value:w}:-2 -c:v libx264 -crf 30 -c:a aac {output}",
    )
    page.load_file(media["h264"])
    qt.pump(0.5)
    page.ctx.views[uid].var.set(240)
    out = str(outdir / "narrow.mp4")
    _run(qt, page, out)
    assert ff.probe(out, use_cache=False).require_video().width == 240
    assert page.ctx.result == out


@pytest.mark.ffmpeg
def test_a_bad_command_is_explained(qt, fresh, media):
    page = _open(qt, ct.starter("Bad"))
    command = next(b for b in page.design.blocks if b.kind is ct.BlockKind.COMMAND)
    page.editor.setOption(command.uid, "command", "rm -rf {source}")
    page.load_file(media["h264"])
    view = page.ctx.views[command.uid]
    view.refresh()
    assert not view.ok and "Only FFmpeg and ffprobe" in view.status
    page.render()
    assert any("Only FFmpeg" in m for m in qt.messages("warning"))


@pytest.mark.ffmpeg
def test_a_tool_then_a_command(qt, fresh, media, outdir):
    design = ct.starter("Sharpen then shrink")
    command = next(b for b in design.blocks if b.kind is ct.BlockKind.COMMAND)
    command.options["command"] = "-i {source} -vf scale=200:-2 -c:v libx264 -crf 30 {output}"
    design.blocks.insert(1, ct.Block(ct.BlockKind.TOOL, options={"tool": "replacer"}))
    page = _open(qt, design)
    page.load_file(media["h264"])
    qt.pump(0.5)
    tool = _block(page, ct.BlockKind.TOOL)
    assert not tool.ready
    tool.setUp()
    qt.wait_for(lambda: page.stage.shown is not None, 120)
    replacer = page.stage.shown.page
    replacer.mode_var.set(replacer.modeChoices[3])  # no sound
    page.stage.save()
    qt.wait_for(lambda: page.stage.shown is None, 60)
    assert tool.ready
    out = str(outdir / "quiet_small.mp4")
    _run(qt, page, out)
    info = ff.probe(out, use_cache=False)
    assert info.require_video().width == 200 and not info.has_audio
    assert "ffmpeg" in page.actions.commands()


@pytest.mark.ffmpeg
def test_python_only_runs_when_turned_on(qt, fresh, media, outdir):
    design = ct.starter("Code")
    design.blocks = [b for b in design.blocks if b.kind is not ct.BlockKind.COMMAND]
    code = "run([ffmpeg, '-y', '-v', 'error', '-i', source, '-t', '1', '-c:v', 'libx264', '-an', output])\n"
    design.blocks.insert(1, ct.Block(ct.BlockKind.PYTHON, options={"code": code, "ext": ".mp4"}))
    page = _open(qt, design)
    page.load_file(media["h264"])
    qt.pump(0.3)
    out = str(outdir / "code.mp4")
    _block(page, ct.BlockKind.OUTPUT).set(out)
    page.render()
    qt.pump(0.3)
    assert any("Python" in m for m in qt.messages("warning")), qt.asked  # off: says how
    qt.reset()
    settings.CUSTOM_PYTHON.set(True)
    page.on_show()  # shown again: the block sees the setting
    assert _block(page, ct.BlockKind.PYTHON).allowed
    _run(qt, page, out)
    assert ff.probe(out, use_cache=False).duration == pytest.approx(1.0, abs=0.2)


@pytest.mark.ffmpeg
def test_a_custom_tab_is_a_builder_step(qt, fresh, media, outdir):
    from core import custom_manage as manage
    from core import step_catalog
    from tests.gui.test_builder import add_step, builder, open_step

    design = ct.starter("Grey")
    command = next(b for b in design.blocks if b.kind is ct.BlockKind.COMMAND)
    command.options["command"] = "-i {source} -vf hue=s=0 -c:v libx264 -crf 30 -c:a aac {output}"
    manage.put(design)
    assert any(design.id in kinds for _c, kinds in step_catalog.groups())
    page = builder(qt, media)
    host = open_step(qt, page, design.id)
    qt.pump(0.3)
    from gui.kit import step_view

    shown = [
        it.property("text")
        for it in qt.items(qt.item("all_in_one"))
        if step_view.kind(it) == "Button" and it.isVisible()
    ]
    assert "Run" not in shown and "Edit tab" not in shown  # the Builder runs it
    assert host.page.tabName == "Grey"
    page.stage.discard()
    step = add_step(qt, page, design.id)
    assert step.kind == design.id and step.ready
    out = str(outdir / "builder_custom.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle(240)
    assert not qt.messages("error"), qt.asked
    assert ff.probe(out, use_cache=False).duration > 1


def _centre(it: Any, dx: float = 0.0) -> Any:
    from PySide6.QtCore import QPoint, QPointF

    p = it.mapToScene(QPointF(it.width() / 2 + dx, it.height() / 2))
    return QPoint(int(p.x()), int(p.y()))


def _drag(qt: Any, start: Any, end: Any) -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    win = qt.root
    QTest.mousePress(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
    qt.pump(0.05)
    for i in range(1, 21):
        QTest.mouseMove(win, start + (end - start) * (i / 20))
        qt.pump(0.02)
    QTest.mouseRelease(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end)
    qt.pump(0.3)


def test_blocks_are_dragged_in_and_around(qt, fresh):
    """The editor with the mouse: a slider dragged from the palette lands between
    the first two blocks; the fourth block dragged above the first goes first."""
    from PySide6.QtCore import QPoint

    from gui.kit import step_view

    page = _open(qt, ct.starter("Drag"))
    page.toggleEdit()
    qt.pump(0.4)
    key = page.design.id

    def parts(kind: str) -> list[Any]:
        return [it for it in qt.items(qt.item(key)) if step_view.kind(it) == kind]

    chip = next(c for c in parts("PaletteChip") if c.property("kind") == "slider")
    cards = parts("BlockCard")
    _drag(qt, _centre(chip), _centre(cards[1]) - QPoint(0, 20))
    assert [b.kind.value for b in page.design.blocks][:3] == ["source", "slider", "preview"]
    cards = parts("BlockCard")
    left = -cards[0].width() / 2 + 20  # by its grip, away from its buttons
    _drag(qt, _centre(cards[3], left), _centre(cards[0], left) - QPoint(0, 20))
    assert page.design.blocks[0].kind is ct.BlockKind.COMMAND
    page.toggleEdit()


def test_a_tab_made_from_the_window_opens(qt, fresh):
    tab_id = qt.window.tools.newTab("Made here", "CUSTOM")
    assert ct.is_custom(tab_id)
    page = qt.open(tab_id)
    assert page.tabName == "Made here" and "Made here" in qt.texts(tab_id)
    assert qt.window.tools.title(tab_id) == "Made here"
    assert qt.window.tools.newTab("  ", "CUSTOM") == ""

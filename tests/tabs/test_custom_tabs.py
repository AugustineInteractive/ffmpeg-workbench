"""Custom tabs in the window: made, listed, edited, run - the person's own command
with a value from a slider, a tool of the app set up in its own window, their own
Python code once turned on - and used as a step of the All-in-One Builder."""

from __future__ import annotations

from typing import Any

import pytest

from core import custom_tabs as ct
from core import ffmpeg as ff
from core import settings

pytestmark = [pytest.mark.gui, pytest.mark.ffmpeg]


@pytest.fixture(scope="module")
def ui():
    from tests.gui_harness import Harness

    return Harness.instance()


@pytest.fixture
def fresh(ui):
    """No custom tabs before or after (and Python blocks off)."""
    from core import custom_manage as manage

    def clear() -> None:
        for d in manage.designs():
            manage.remove(d.id)
        settings.CUSTOM_PYTHON.set(False)

    clear()
    ui.reset()
    yield
    ui.app.show_page("home")
    clear()


def _open(ui, design: ct.TabDesign) -> Any:
    from core import custom_manage as manage

    manage.put(design)
    page = ui.open(design.id)
    ui.pump(0.2)
    return page


def _run(ui, page: Any, out: str) -> None:
    page.ctx.views[next(b.uid for b in page.design.blocks if b.kind is ct.BlockKind.OUTPUT)].set(
        out
    )
    page.btn_render.invoke()
    ui.wait_idle(240)
    assert not ui.dialogs.errors(), ui.dialogs.log
    assert not ui.dialogs.warnings(), ui.dialogs.log


def test_a_new_tab_is_listed_everywhere(ui, fresh):
    design = ct.starter("Shrinker", "📉")
    page = _open(ui, design)
    assert page.design.id == design.id
    sidebar = ui.app.sidebar
    assert design.id in sidebar.buttons  # in "My tabs"
    assert ui.app.pages.current == design.id
    from core import custom_manage as manage

    manage.set_favourite(design.id, True)
    home = ui.open("Home")
    assert design.id in home._favourites()
    start = ui.open("Start")
    assert design.id in start.search("shrinker")
    # moved to another section: listed there
    page = ui.open(design.id)
    page.menu.move("AUDIO")
    ui.pump(0.2)
    assert manage.find(design.id).category == "AUDIO"  # type: ignore[union-attr]
    assert design.id in sidebar.buttons
    # deleted: gone from the sidebar and favourites; Home is shown
    manage.remove(design.id)
    ui.pump(0.3)
    assert design.id not in sidebar.buttons
    assert design.id not in settings.FAVOURITE_TABS.get()
    assert ui.app.pages.current != design.id


def test_own_command_with_a_slider_value(ui, fresh, media, outdir):
    design = ct.starter("Narrow")
    page = _open(ui, design)
    page.toggle_edit()
    slider = page.add_block(
        ct.BlockKind.SLIDER, {"name": "w", "low": 160, "high": 640, "start": 320}
    )
    command = next(b for b in page.design.blocks if b.kind is ct.BlockKind.COMMAND)
    command.options["command"] = (
        "-i {source} -vf scale={value:w}:-2 -c:v libx264 -crf 30 -c:a aac {output}"
    )
    page._changed()
    page.toggle_edit()
    page.load_file(media["h264"])
    ui.pump(0.5)
    page.ctx.views[slider.uid].var.set(240)
    out = str(outdir / "narrow.mp4")
    _run(ui, page, out)
    assert ff.probe(out, use_cache=False).require_video().width == 240
    assert page.ctx.result == out


def test_a_tool_then_a_command(ui, fresh, media, outdir):
    from tabs.builder.step_mode import HOSTS

    design = ct.starter("Turn then shrink")
    command = next(b for b in design.blocks if b.kind is ct.BlockKind.COMMAND)
    command.options["command"] = "-i {source} -vf scale=200:-2 -c:v libx264 -crf 30 {output}"
    design.blocks.insert(1, ct.Block(ct.BlockKind.TOOL, options={"tool": "rotate_flip"}))
    page = _open(ui, design)
    page.load_file(media["h264"])
    ui.pump(0.5)
    tool = next(v for v in page.views() if v.block.kind is ct.BlockKind.TOOL)
    page.actions.set_up(tool.block.uid)
    ui.wait_for(lambda: any(h.win.winfo_ismapped() for h in HOSTS.values()), 240)
    host = next(h for h in HOSTS.values() if h.win.winfo_ismapped())
    rotate: Any = host.tab
    rotate.rot_var.set(90)
    host._save_pressed()
    ui.wait_for(lambda: not host.win.winfo_ismapped(), 60)
    assert "✔" in tool.state.cget("text")
    out = str(outdir / "turned.mp4")
    _run(ui, page, out)
    v = ff.probe(out, use_cache=False).require_video()
    src = ff.probe(media["h264"]).require_video()
    assert v.width == 200 and src.width > src.height  # the source was wide: turned, then 200 wide
    assert v.height > v.width
    assert "ffmpeg" in page.actions.commands()


def test_python_only_runs_when_turned_on(ui, fresh, media, outdir):
    design = ct.starter("Code")
    design.blocks = [b for b in design.blocks if b.kind is not ct.BlockKind.COMMAND]
    code = "run([ffmpeg, '-y', '-v', 'error', '-i', source, '-t', '1', '-c:v', 'libx264', '-an', output])\n"
    design.blocks.insert(1, ct.Block(ct.BlockKind.PYTHON, options={"code": code, "ext": ".mp4"}))
    page = _open(ui, design)
    page.load_file(media["h264"])
    ui.pump(0.3)
    out = str(outdir / "code.mp4")
    page.ctx.views[next(b.uid for b in design.blocks if b.kind is ct.BlockKind.OUTPUT)].set(out)
    page.btn_render.invoke()
    ui.pump(0.3)
    assert any("Python" in str(w) for w in ui.dialogs.warnings()), ui.dialogs.log  # off: says how
    ui.reset()
    settings.CUSTOM_PYTHON.set(True)
    page.on_show()  # shown again: the block sees the setting
    _run(ui, page, out)
    assert ff.probe(out, use_cache=False).duration == pytest.approx(1.0, abs=0.2)


def test_a_custom_tab_is_a_builder_step(ui, fresh, media, outdir):
    from tests.tabs.test_builder import _builder, add_step

    design = ct.starter("Grey")
    command = next(b for b in design.blocks if b.kind is ct.BlockKind.COMMAND)
    command.options["command"] = "-i {source} -vf hue=s=0 -c:v libx264 -crf 30 -c:a aac {output}"
    from core import custom_manage as manage

    manage.put(design)
    from tabs.builder import catalog

    assert any(design.id in kinds for _h, kinds in catalog.menu())
    tab = _builder(ui, media)
    step = add_step(ui, tab, design.id)
    assert step.kind == design.id and step.ready
    out = str(outdir / "builder_custom.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    assert not ui.dialogs.errors(), ui.dialogs.log
    assert ff.probe(out, use_cache=False).duration > 1

"""1.4.6 additions to the Social & format tools (group social-a)."""

import pytest

from core import ffmpeg as ff
from core.ops import shortifier as shortifier_ops
from tabs.social import shortifier


@pytest.fixture(scope="module")
def ui():
    from tests.gui_harness import Harness

    return Harness.instance()


def _ok(ui):
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    assert not ui.dialogs.warnings(), ui.dialogs.warnings()


def _src(ui, tab, path):
    tab.src_var.set(path)
    ui.pump(0.6)


# --- The Shortifier: start part-way in -------------------------------------------


@pytest.mark.parametrize(
    "duration,limit,how,start,plan",
    [
        (30, 60, "trim", 0, (1.0, None, 30)),
        (90, 60, "trim", 0, (1.0, 60, 60)),
        (90, 60, "trim", 40, (1.0, None, 50)),  # what's left fits
        (200, 60, "trim", 20, (1.0, 60, 60)),
        (90, 60, "keep", 10, (1.0, None, 80)),
        (90, 0, "trim", 10, (1.0, None, 80)),  # no limit
        (
            130,
            60,
            "speed",
            10,
            (pytest.approx(2.004, abs=0.01), None, pytest.approx(59.88, abs=0.1)),
        ),
        (600, 60, "speed", 0, (4.0, 60, 60)),  # capped, then trimmed
    ],
)
def test_shortifier_plan_length(duration, limit, how, start, plan):
    assert tuple(shortifier_ops.plan_length(duration, limit, how, start)) == plan


def test_shortifier_start_args():
    assert shortifier_ops.start_args(0) == []
    assert shortifier_ops.start_args(2.5) == ["-ss", "2.500"]


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_shortifier_starts_part_way(ui, media, outdir, monkeypatch):
    monkeypatch.setitem(
        shortifier_ops.PLATFORMS, "story", shortifier_ops.Platform("Story", 1080, 1920, 3)
    )
    ui.reset()
    tab = ui.open("The Shortifier")
    _src(ui, tab, media["h264"])  # 6 s
    tab.platform_var.set(shortifier.platform_label("story"))
    tab.start.var.set("4")
    out = str(outdir / "short_from_4.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    tab.start.var.set("0")
    tab.platform_var.set(shortifier.platform_label("shorts"))
    _ok(ui)
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(2.0, abs=0.15)  # 4 s in, 2 s left (under the 3 s limit)


@pytest.mark.gui
def test_shortifier_start_past_the_end_is_refused(ui, media, outdir):
    ui.reset()
    tab = ui.open("The Shortifier")
    _src(ui, tab, media["h264"])
    tab.start.var.set("1:00")
    tab.out_row.set(str(outdir / "never.mp4"))
    tab._render()
    tab.start.var.set("0")
    assert ui.dialogs.warnings()
    assert not (outdir / "never.mp4").exists()


# --- Auto-Cropper: trim the edges too ---------------------------------------------


def test_auto_cropper_trim_edges():
    from core.ops.auto_cropper import trim_edges

    assert trim_edges((160, 90, 960, 540), 0, 1280, 720) == (160, 90, 960, 540)
    assert trim_edges(None, 0, 1280, 720) is None
    assert trim_edges((160, 90, 960, 540), 4, 1280, 720) == (164, 94, 952, 532)
    assert trim_edges((160, 90, 960, 540), 3, 1280, 720) == (164, 94, 952, 532)  # kept even
    assert trim_edges(None, 10, 1281, 721) == (10, 10, 1260, 700)  # no bars: the whole frame
    with pytest.raises(ValueError):
        trim_edges(None, 30, 64, 64)


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_auto_cropper_trims_edges_without_bars(ui, media, outdir):
    ui.reset()
    tab = ui.open("Auto-Cropper")
    _src(ui, tab, media["h264"])
    ui.wait_for(lambda: str(tab.btn_detect.cget("state")) == "normal", 60)
    w, h = ff.probe(media["h264"]).require_video().display_size
    tab.edge_var.set("8")
    out = str(outdir / "edges.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(120)
    tab.edge_var.set("0")
    _ok(ui)
    assert ff.probe(out, use_cache=False).require_video().display_size == (w - 16, h - 16)


@pytest.mark.gui
def test_auto_cropper_refuses_too_much_trim(ui, media, outdir):
    ui.reset()
    tab = ui.open("Auto-Cropper")
    _src(ui, tab, media["h264"])
    ui.wait_for(lambda: str(tab.btn_detect.cget("state")) == "normal", 60)
    tab.edge_var.set("4000")
    tab.out_row.set(str(outdir / "never.mp4"))
    tab._render()
    tab.edge_var.set("0")
    assert ui.dialogs.warnings()
    assert not (outdir / "never.mp4").exists()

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

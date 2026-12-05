"""Quick adjustments (the All-in-One Builder's own step): combined sections make one correct command."""

import pytest

from core import ffmpeg as ff
from core.ops import all_in_one as aio


def test_codec_args_per_family():
    nv = aio.video_codec_args("h264_nvenc", "20", "slow", "mp4")
    assert "p6" in nv and "-cq" in nv and "slow" not in nv
    x = aio.video_codec_args("libx265", "22", "medium", "mp4")
    assert x[-2:] == ["-tag:v", "hvc1"]
    assert aio.codec_container("prores_ks", "/a/b.mp4") == "/a/b.mov"


@pytest.fixture(scope="module")
def ui():
    from tests.gui_harness import Harness

    return Harness.instance()


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_pipeline_trim_speed_text_fade(ui, media, outdir):
    import tkinter as tk

    from tabs.builder.basic import QuickAdjustTab

    ui.reset()
    win = tk.Toplevel(ui.app)
    tab = QuickAdjustTab(win)
    tab.pack(fill="both", expand=True)
    out = str(outdir / "pipeline.mp4")
    tab.load_file(media["hevc10"])
    tab._out_var.set(out)
    ui.wait_for(lambda: getattr(tab, "_duration", 0) > 0, 30)
    tab._sec_trim.enabled.set(True)
    tab._sec_trim.range.set(1, 4)
    tab._sec_speed.enabled.set(True)
    tab._sec_speed.speed.set("1.5")
    tab._sec_text.enabled.set(True)
    tab._sec_text.text.set("It's 50% off: \\o/ {now}")
    tab._sec_fade.enabled.set(True)
    tab._sec_scale.enabled.set(True)
    tab._sec_scale.width.set("854")
    tab._sec_scale.height.set("-1")
    tab._rebuild_cmd()
    cmd = tab._last_cmd
    assert "-to" in cmd and cmd.index("-to") < cmd.index("-i")
    tab._render()
    ui.wait_idle(240)
    win.destroy()
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(3 / 1.5, abs=0.1)
    assert info.width == 854 and info.height % 2 == 0
    assert info.require_video().pix_fmt == "yuv420p"


@pytest.mark.gui
def test_quick_sections_grey_their_settings_while_off(ui):
    """Off at the start, and switched by a recipe too - not only by a click."""
    import tkinter as tk

    from tabs.builder.basic import QuickAdjustTab

    win = tk.Toplevel(ui.app)
    win.withdraw()
    try:
        tab = QuickAdjustTab(win)
        spinner = next(
            w
            for w in tab._sec_speed.body.winfo_children()[0].winfo_children()
            if w.winfo_class() == "Spinbox"
        )
        assert str(spinner.cget("state")) == "disabled"
        tab._sec_speed.enabled.set(True)  # as a recipe would
        assert str(spinner.cget("state")) == "normal"
        tab._sec_speed.enabled.set(False)
        assert str(spinner.cget("state")) == "disabled"
    finally:
        win.destroy()


@pytest.mark.gui
def test_a_typed_frame_rate_stays_typeable_when_its_section_is_on(ui):
    import tkinter as tk
    from tkinter import ttk

    from tabs.builder.basic import QuickAdjustTab

    win = tk.Toplevel(ui.app)
    win.withdraw()
    try:
        tab = QuickAdjustTab(win)
        box = next(
            w
            for w in tab._sec_fps.body.winfo_children()[0].winfo_children()
            if isinstance(w, ttk.Combobox)
        )
        tab._sec_fps.enabled.set(True)
        assert "readonly" not in box.state() and "disabled" not in box.state()
        tab._sec_fps._toggled()  # a click, too
        assert "readonly" not in box.state()
    finally:
        win.destroy()

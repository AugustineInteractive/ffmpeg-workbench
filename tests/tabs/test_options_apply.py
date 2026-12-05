"""Settings that don't apply in the current situation are greyed out (or hidden),
so nothing on a page looks like it changes the result when it doesn't."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import pytest


@pytest.fixture(scope="module")
def ui():
    from tests.gui_harness import Harness

    return Harness.instance()


def _enabled(w: tk.Misc) -> bool:
    if isinstance(w, ttk.Widget):
        return "disabled" not in w.state()
    if isinstance(w, tk.Frame | tk.LabelFrame):
        return all(_enabled(c) for c in w.winfo_children())
    return str(w.cget("state")) != "disabled"


@pytest.mark.gui
def test_audio_exporter_size_limit_and_bitrate(ui):
    from core.ops import audio_export as ae

    tab = ui.open("exporter")
    tab.fmt.box.value = ae.AudioFormat.MP3
    tab._format_changed()
    tab.limit.on.set(False)
    tab._sync_size_limit()
    assert (
        _enabled(tab.limit.row) and _enabled(tab.quality.cbr_row) and _enabled(tab.quality.rb_vbr)
    )
    tab.limit.on.set(True)  # the size decides the bitrate
    tab._sync_size_limit()
    assert (
        not _enabled(tab.quality.cbr_row)
        and not _enabled(tab.quality.rb_cbr)
        and not _enabled(tab.quality.rb_vbr)
    )
    assert str(tab.quality._bitrates.cget("state")) == "readonly"  # still read-only underneath
    tab.fmt.box.value = ae.AudioFormat.FLAC  # lossless: no size limit
    tab._format_changed()
    assert not _enabled(tab.limit.row)
    tab.limit.on.set(False)
    tab.fmt.box.value = ae.AudioFormat.MP3
    tab._format_changed()
    assert _enabled(tab.limit.row) and _enabled(tab.quality.cbr_row)


@pytest.mark.gui
def test_beat_sync_sensitivity_is_for_every_hit_only(ui):
    tab = ui.open("beat_sync")
    tab.mode_var.set("grid")
    assert not _enabled(tab._sens_box)
    tab.mode_var.set("hits")
    assert _enabled(tab._sens_box)
    tab.mode_var.set("grid")


@pytest.mark.gui
def test_screen_recorder_greys_what_wayland_cannot_use(ui, monkeypatch):
    """On Wayland the system dialog picks the source and the recording is
    H.264 + AAC: those settings grey out; frame rate and sound stay."""
    from core import recorder

    tab = ui.open("screen_recorder")
    monkeypatch.setattr(recorder, "session", lambda: "x11")
    tab.grey_for_wayland()
    assert _enabled(tab.video.crf_row) and _enabled(tab.video.vcodec)  # X11: everything applies
    monkeypatch.setattr(recorder, "session", lambda: "wayland")
    monkeypatch.setattr(recorder, "wayland_tool", lambda: "/app/gpu-screen-recorder")
    tab.grey_for_wayland()
    for w in (
        tab.video.vcodec,
        tab.video.crf_row,
        tab.video.chroma,
        tab.video.preset_cb,
        tab.audio.acodec_cb,
        tab.sources.region_row,
    ):
        assert not _enabled(w), w
    assert tab.sources.wayland_note is not None and tab.sources.wayland_note.winfo_manager()
    monkeypatch.setattr(recorder, "session", lambda: "x11")
    tab.grey_for_wayland()
    assert _enabled(tab.video.crf_row) and _enabled(tab.sources.region_row)


@pytest.mark.gui
def test_thumbnail_text_and_batch_settings(ui):
    tab = ui.open("thumbnail")
    tab._caption.use.set(False)
    tab._batch.on.set(False)
    assert not any(_enabled(r) for r in tab._caption.rows)
    assert not _enabled(tab._batch.interval_box) and _enabled(tab._out_row)
    tab._caption.use.set(True)
    assert all(_enabled(r) for r in tab._caption.rows)
    tab._batch.on.set(True)  # a folder is asked for: the output file doesn't apply
    assert _enabled(tab._batch.interval_box) and not _enabled(tab._out_row)
    tab._caption.use.set(False)
    tab._batch.on.set(False)
    assert _enabled(tab._out_row)


@pytest.mark.gui
def test_watermark_ranges_only_for_some_moments(ui):
    tab = ui.open("watermark")
    tab.always_var.set(True)
    assert not any(_enabled(w) for w in tab._ranges_widgets)
    tab.always_var.set(False)
    assert all(_enabled(w) for w in tab._ranges_widgets)
    tab.always_var.set(True)


def _row_enabled(row) -> bool:
    return all(_enabled(c) for c in row.winfo_children() if "state" in list(c.keys()))


@pytest.mark.gui
def test_choices_that_take_a_value_grey_it_out_otherwise(ui):
    from core.tools import ToolId

    mc = ui.open(ToolId.METADATA_CLEANER)
    mc.where_var.set("next")
    assert not _row_enabled(mc._folder_row)
    mc.where_var.set("folder")
    assert _row_enabled(mc._folder_row)
    mc.where_var.set("next")

    px = ui.open(ToolId.PROXY_GENERATOR)
    px.place_var.set("folder")
    assert not _enabled(px._suffix_entry) and not _row_enabled(px._dir_row)
    px.place_var.set("suffix")
    assert _enabled(px._suffix_entry) and not _row_enabled(px._dir_row)
    px.place_var.set("dir")
    assert not _enabled(px._suffix_entry) and _row_enabled(px._dir_row)
    px.place_var.set("folder")

    mx = ui.open(ToolId.AUDIO_MIXER)
    mx.keep_vid_audio_var.set(False)
    assert not any(_enabled(w) for w in mx._vid_vol_widgets)
    mx.keep_vid_audio_var.set(True)
    assert all(_enabled(w) for w in mx._vid_vol_widgets)
    mx.keep_vid_audio_var.set(False)


@pytest.mark.gui
def test_frame_rate_slow_motion_and_cores(ui):
    from core.tools import ToolId
    from tabs.transcoder.scaler import FPS_METHODS

    tab = ui.open(ToolId.FRAMERATE_INTERPOLATOR)
    tab.slowmo_var.set(False)
    assert not any(_enabled(w) for w in tab._slowmo_widgets)
    tab.slowmo_var.set(True)
    assert all(_enabled(w) for w in tab._slowmo_widgets)
    tab.slowmo_var.set(False)
    tab.method_var.set(FPS_METHODS["motion"])
    assert _enabled(tab._parallel_cb)
    other = next(v for k, v in FPS_METHODS.items() if k != "motion")
    tab.method_var.set(other)
    assert not _enabled(tab._parallel_cb)
    tab.method_var.set(FPS_METHODS["motion"])


@pytest.mark.gui
def test_background_matching_needs_a_scene_behind(ui):
    from core.tools import ToolId
    from tabs.visuals.bg_remove import BACKGROUNDS

    tab = ui.open(ToolId.BACKGROUND_REMOVER)
    tab.back_var.set(BACKGROUNDS["transparent"])
    tab._background_changed()
    assert not _enabled(tab._match_slider) and not _enabled(tab._grain_box)
    tab.back_var.set(BACKGROUNDS["image"])
    tab._background_changed()
    tab.match_var.set(True)
    assert _enabled(tab._match_slider) and _enabled(tab._grain_box)
    tab.match_var.set(False)
    assert not _enabled(tab._match_slider)
    tab.match_var.set(True)
    tab.back_var.set(BACKGROUNDS["transparent"])
    tab._background_changed()


@pytest.mark.gui
def test_compare_seconds_only_when_limited(ui):
    from core.tools import ToolId

    tab = ui.open(ToolId.COMPARE_AND_QUALITY)
    tab.limit_on.set(False)
    assert not any(_enabled(w) for w in tab._limit_widgets)
    tab.limit_on.set(True)
    assert all(_enabled(w) for w in tab._limit_widgets)
    tab.limit_on.set(False)


@pytest.mark.gui
def test_text_to_speech_format_and_original_volume(ui):
    from core.tools import ToolId

    tab = ui.open(ToolId.TTS_VOICE_OVER)
    tab.output.mode.set("standalone")
    assert _enabled(tab.output.fmt_row)
    tab.output.mode.set("video")  # into a video the speech is always AAC
    assert not _enabled(tab.output.fmt_row)
    tab.video.mix_mode.set("replace")
    assert not _enabled(tab.video.orig_row)
    tab.video.mix_mode.set("mix")
    assert _enabled(tab.video.orig_row)
    tab.output.mode.set("standalone")
    assert _enabled(tab.output.fmt_row)


@pytest.mark.gui
def test_crop_size_only_when_scaling(ui):
    from core.tools import ToolId

    tab = ui.open(ToolId.MANUAL_CROP)
    tab.scale_var.set("keep")
    assert not any(_enabled(w) for w in tab._scale_size)
    tab.scale_var.set("scale")
    assert all(_enabled(w) for w in tab._scale_size)
    tab.scale_var.set("keep")


@pytest.mark.gui
def test_recorder_auto_stop_time_only_when_ticked(ui):
    tab = ui.open("screen_recorder")
    tab.autostop.on.set(False)
    assert not any(_enabled(w) for w in tab.autostop.fields)
    tab.autostop.on.set(True)
    assert all(_enabled(w) for w in tab.autostop.fields)
    tab.autostop.on.set(False)


@pytest.mark.gui
def test_downloader_subtitle_details_only_when_downloading_them(ui):
    from core.tools import ToolId

    tab = ui.open(ToolId.VIDEO_DOWNLOADER)
    tab.settings.subs.download.set(False)
    assert not any(_row_enabled(r) for r in tab.settings.subs.detail_rows)
    tab.settings.subs.download.set(True)
    assert all(_row_enabled(r) for r in tab.settings.subs.detail_rows)
    tab.settings.subs.download.set(False)

"""Picture-in-Picture on the Qt window: the inset placed, shaped, cropped, timed
and moved with keyframes, and the background's length and size kept."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def _settle(qt) -> None:
    """The previews the last changes asked for, made (none left running at the end)."""
    qt.pump(0.5)
    qt.wait_idle()


def test_the_page_shows_its_settings(qt):
    qt.open("pip")
    texts = qt.texts("pip")
    assert "Bottom right" in texts and "Move it with keyframes" in texts


def test_an_inset_is_needed(qt, media):
    page = qt.open("pip")
    page.bg_row.set(media["h264"])
    page.fg_row.set("")
    page.render()
    assert qt.messages("warning")


def test_custom_place_unlocks_x_and_y(qt):
    from gui.pages.visuals.pip import POSITIONS

    page = qt.open("pip")
    assert not page.customPlace
    page.place_var.set(POSITIONS["custom"])
    assert page.customPlace
    page.place_var.set(POSITIONS["br"])


def _load(qt, page, media):
    page.bg_row.set(media["h264_1080p25"])
    page.fg_row.set(media["vp9"])
    page.bg_row.flush()
    page.fg_row.flush()
    qt.wait_for(lambda: page._bg is not None and page._fg is not None, 10)


@pytest.mark.ffmpeg
def test_the_background_s_length_is_kept(qt, media, tmp_path):
    from gui.pages.visuals.pip import ANIMS, AUDIO

    page = qt.open("pip")
    _load(qt, page, media)
    page.radius_var.set("16")
    page.border_var.set("3")
    page.window.start.set(0.5)
    page.anim_var.set(ANIMS["fade"])
    page.audio_var.set(AUDIO["mix"])
    out = tmp_path / "pip.mp4"
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    page.anim_var.set(ANIMS["none"])
    page.audio_var.set(AUDIO["bg"])
    page.window.start.set(0)
    _settle(qt)
    assert not qt.messages("error") and not qt.messages("warning")
    info = ff.probe(str(out), use_cache=False)
    assert info.duration == pytest.approx(ff.duration_of(media["h264_1080p25"]), abs=0.15)
    v = info.require_video()
    assert (v.width, v.height) == (1920, 1080) and info.has_audio


@pytest.mark.ffmpeg
def test_a_cropped_inset(qt, media, tmp_path):
    page = qt.open("pip")
    _load(qt, page, media)
    for var, value in zip(page.crop_vars, ("10", "0", "30", "5"), strict=True):
        var.set(value)
    spec = page.spec()
    assert spec.crop == (10, 0, 30, 5)
    w, h = spec.inset_size()
    assert w / h < 1.2  # a 16:9 inset with 40% of its width gone is nearly square
    page.crop_vars[0].set("80")
    with pytest.raises(ValueError):
        page.spec()  # more than 45% from one side is refused
    page.crop_vars[0].set("10")
    out = tmp_path / "pip_crop.mp4"
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    for var in page.crop_vars:
        var.set("0")
    _settle(qt)
    assert not qt.messages("error")
    assert ff.probe(str(out), use_cache=False).duration == pytest.approx(
        ff.duration_of(media["h264_1080p25"]), abs=0.15
    )


@pytest.mark.ffmpeg
def test_a_circle_with_a_blend_mode_and_keyframes(qt, media, tmp_path):
    from core import keyframes as kf
    from gui.pages.visuals.pip import ANIMS, BLEND_LABELS, PIP_SHAPES

    page = qt.open("pip")
    _load(qt, page, media)
    page.shape_var.set(PIP_SHAPES["circle"])
    page.feather_var.set("20")
    page.blend_var.set(BLEND_LABELS["screen"])
    page.anim_var.set(ANIMS["left"])  # the mask slides in with the inset
    page.motion.set_keys([kf.Key(0, 25, 25, 60, 0, 1), kf.Key(3, 75, 70, 120, 20, 0.7)])
    spec = page.spec()
    assert spec.shape == "circle" and spec.blend == "screen" and len(spec.keys) == 2
    out = tmp_path / "pip_blend.mp4"
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    page.shape_var.set(PIP_SHAPES["rect"])
    page.blend_var.set(BLEND_LABELS["normal"])
    page.feather_var.set("0")
    page.anim_var.set(ANIMS["none"])
    page.motion.on_var.set(False)
    _settle(qt)
    assert not qt.messages("error")
    assert ff.probe(str(out), use_cache=False).duration == pytest.approx(
        ff.duration_of(media["h264_1080p25"]), abs=0.15
    )


def test_the_first_keyframe_is_where_the_inset_is(qt, media):
    page = qt.open("pip")
    _load(qt, page, media)
    page.motion.on_var.set(False)
    page.motion.key_list = []
    _settle(qt)
    page.motion.on_var.set(True)
    first = page.motion.key_list[0]
    assert first.x > 50 and first.y > 50  # bottom right
    page.motion.on_var.set(False)
    page.motion.key_list = []
    _settle(qt)

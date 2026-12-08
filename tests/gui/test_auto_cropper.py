"""Auto-Cropper on the Qt window: black bars found, shaded, cut off."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


@pytest.fixture(scope="module")
def boxed(media, tmp_path_factory):
    out = str(tmp_path_factory.mktemp("boxed") / "boxed.mp4")
    ff.check(
        [
            ff.ffmpeg_path(),
            "-y",
            "-i",
            media["hevc10"],
            "-vf",
            "scale=960:540,pad=1280:720:160:90",
            "-c:v",
            "libx265",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p10le",
            "-c:a",
            "copy",
            out,
        ]
    )
    return out


def test_the_page_shows_its_settings(qt):
    qt.open("auto_cropper")
    texts = qt.texts("auto_cropper")
    assert "Auto-Cropper" in texts
    assert "px off every side (for a thin line or noisy edge left over)" in texts


@pytest.mark.ffmpeg
def test_bars_found_and_removed(qt, boxed, tmp_path):
    page = qt.open("auto_cropper")
    page.load_file(boxed)
    qt.wait_for(lambda: page.box is not None, 60)
    assert page.box == (160, 90, 960, 540)
    assert "960×540" in page.result
    assert page.keep["w"] == 960 and page.keep["vw"] == 1280  # what the overlay shades
    qt.wait_for(lambda: "crop=" in page.compare.view_after._vf, 5)
    out = tmp_path / "nobars.mp4"
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    assert not qt.messages("error")
    assert ff.probe(str(out), use_cache=False).require_video().display_size == (960, 540)


@pytest.mark.ffmpeg
def test_edges_trimmed_without_bars(qt, media, tmp_path):
    page = qt.open("auto_cropper")
    page.load_file(media["h264"])
    qt.wait_for(lambda: not page.detecting and page.result != "", 60)
    assert page.box is None
    w, h = ff.probe(media["h264"]).require_video().display_size
    page.edge_var.set("8")
    out = tmp_path / "edges.mp4"
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    page.edge_var.set("0")
    assert ff.probe(str(out), use_cache=False).require_video().display_size == (w - 16, h - 16)


@pytest.mark.ffmpeg
def test_too_much_trim_and_no_bars_are_refused(qt, media, tmp_path):
    page = qt.open("auto_cropper")
    page.load_file(media["h264"])
    qt.wait_for(lambda: not page.detecting and page.result != "", 60)
    page.out_row.set(str(tmp_path / "never.mp4"))
    page.render()  # nothing to crop
    assert qt.messages("info")
    page.edge_var.set("4000")
    page.render()
    page.edge_var.set("0")
    assert qt.messages("warning")
    assert not (tmp_path / "never.mp4").exists()

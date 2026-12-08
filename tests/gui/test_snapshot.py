"""Snapshot on the Qt window: stepping to the exact frame (, and . too),
the picture's options, saving (and quick saving), the sharpest frame nearby."""

from __future__ import annotations

import os
import subprocess

import pytest

from core import ffmpeg as ff
from gui.pages.social.snapshot.picture import SHARPEN, SIZES

pytestmark = [pytest.mark.qt]


def _rgb(cmd: list[str]) -> bytes:
    r = subprocess.run(cmd, capture_output=True)
    assert r.returncode == 0, r.stderr
    return r.stdout


def _saved(page) -> bool:
    return "Saved" in page.texts["result"] or "Couldn't" in page.texts["result"]


def test_the_page_shows_its_settings(qt):
    page = qt.open("snapshot")
    texts = qt.texts("snapshot")
    assert "Snapshot" in texts and "SAVE SCREENSHOT…" in texts
    assert "Accurate colours" in texts and "Crop black bars" in texts
    assert page.picture.size_var.get() == SIZES["own"]


def test_nothing_chosen_says_so(qt):
    page = qt.open("snapshot")
    page.render()
    assert page.texts["result"] == "Choose a video first" or "video" in page.texts["result"]
    assert not page.load_file(__file__)  # not a video: said under the box
    assert page.tones["info"] == "bad"


@pytest.mark.ffmpeg
def test_snapshot_saves_the_exact_frame(qt, media, tmp_path):
    page = qt.open("snapshot")
    assert page.load_file(media["h264"])
    for _ in range(45):
        page.step(1, 0)
    page.step(0, -1)  # Shift+, : one second back
    page.step(0, 1)
    assert page._frame() == 45
    assert "frame 46" in page.texts["pos"]
    out = str(tmp_path / "shot.png")
    page._save(out)
    qt.wait_for(lambda: _saved(page), 60)
    assert "Saved" in page.texts["result"], page.texts["result"]
    v = ff.probe(out, use_cache=False).require_video()
    assert (v.width, v.height, v.pix_fmt) == (1280, 720, "rgb24")
    raw = [ff.ffmpeg_path(), "-hide_banner", "-loglevel", "error"]

    def frame(n: int) -> bytes:
        vf = f"select=eq(n\\,{n}),{page.chain()}"
        return _rgb([*raw, "-i", media["h264"], "-vf", vf, "-frames:v", "1", "-f", "rawvideo", "-"])

    got = _rgb([*raw, "-i", out, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
    assert got == frame(45)
    assert got != frame(44)  # the frames do differ, so the check means something


@pytest.mark.ffmpeg
def test_snapshot_options_and_quick_save(qt, media, tmp_path):
    page = qt.open("snapshot")
    page.load_file(media["hevc10"])
    assert page.picture.deep_var.get()  # 10-bit source -> 16-bit PNG by default
    page.picture.size_var.set(SIZES["half"])
    page.picture.sharpen_var.set(SHARPEN[0.3])
    qt.wait_for(lambda: "16-bit" in page.texts["size"], 5)
    assert "cas=strength=0.3" in page.chain()
    page._last_dir = str(tmp_path)
    for _ in range(2):  # a second quick save gets its own name
        page.quickSave()
        qt.wait_for(lambda: "Saved" in page.texts["result"], 60)
        page._say("result", "")
    pngs = sorted(p for p in os.listdir(tmp_path) if p.endswith(".png"))
    first = [p for p in pngs if not p.endswith(" (2).png")]
    assert len(pngs) == 2 and len(first) == 1, pngs
    v = ff.probe(str(tmp_path / first[0]), use_cache=False).require_video()
    assert v.pix_fmt == "rgb48be"
    assert v.width == ff.probe(media["hevc10"]).require_video().width // 2 // 2 * 2
    page.resetPicture()
    assert page.picture.sharpen_var.get() == SHARPEN[0.0]


@pytest.mark.ffmpeg
def test_the_keys_step_frames_but_leave_text_boxes_alone(qt, media):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    page = qt.open("snapshot")
    page.load_file(media["h264"])
    qt.pump(0.1)
    start = page._frame()
    QTest.keyClick(qt.root, Qt.Key.Key_Period)
    qt.pump(0.05)
    assert page._frame() == start + 1
    QTest.keyClick(qt.root, Qt.Key.Key_Greater, Qt.KeyboardModifier.ShiftModifier)
    qt.pump(0.05)
    assert page._frame() == start + 31  # a second at 30 fps
    field = next(
        it
        for it in qt.items(qt.item("snapshot"))
        if it.metaObject().className().startswith("Field")
    )
    field.forceActiveFocus()
    QTest.keyClick(qt.root, Qt.Key.Key_Period)
    qt.pump(0.05)
    assert page._frame() == start + 31 and page.goto_var.get().endswith(".")
    page.goto_var.set("#10")
    page.goto()
    assert page._frame() == 9


@pytest.fixture(scope="module")
def mostly_blurred(tmp_path_factory) -> str:
    """4 s at 25 fps, blurred except frames 40 to 45 (1.6 s to 1.8 s)."""
    path = str(tmp_path_factory.mktemp("snapshot") / "blurred.mp4")
    graph = "[0]split[a][b];[b]gblur=sigma=6[bl];[bl][a]overlay=enable='between(n,40,45)'"
    head = [ff.ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi"]
    cmd = [*head, "-i", "testsrc2=s=640x360:r=25:d=4", "-filter_complex", graph]
    r = subprocess.run(
        [*cmd, "-c:v", "libx264", "-pix_fmt", "yuv420p", path], capture_output=True, text=True
    )
    assert r.returncode == 0, r.stderr
    return path


@pytest.mark.ffmpeg
def test_sharpest_nearby_moves_to_a_sharp_frame(qt, mostly_blurred):
    page = qt.open("snapshot")
    assert page.load_file(mostly_blurred)
    for _ in range(32):  # frame 32, 1.28 s: blurred
        page.step(1, 0)
    assert page._frame() == 32
    page.findSharpest()
    assert page.busy["sharp"]
    qt.wait_for(lambda: not page.busy["sharp"], 60)
    assert 40 <= page._frame() <= 45
    assert "later" in page.texts["result"], page.texts["result"]
    page.findSharpest()  # already there
    qt.wait_for(lambda: not page.busy["sharp"], 60)
    assert "already" in page.texts["result"]


@pytest.mark.ffmpeg
def test_a_loaded_file_keeps_its_place_when_the_box_catches_up(qt, mostly_blurred):
    """load_file fills the file box, which reports the file a moment later: that
    must not load it again (it sent the picture back to the first frame)."""
    page = qt.open("snapshot")
    assert page.load_file(mostly_blurred)
    for _ in range(10):
        page.step(1, 0)
    qt.pump(0.8)  # past the box's pause
    assert page._frame() == 10

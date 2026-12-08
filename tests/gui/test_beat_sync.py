"""Beat Sync Cutter on the Qt window: the beat found, a montage cut on it."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def _song(path) -> str:
    ff.check(
        [ff.ffmpeg_path(), "-y", "-f", "lavfi",
         "-i", "aevalsrc='0.8*sin(2*PI*55*t)*exp(-25*mod(t,0.5))':s=44100:d=8",
         "-c:a", "aac", str(path)]
    )  # fmt: skip
    return str(path)


def test_the_page_shows_its_settings(qt):
    qt.open("beat_sync")
    texts = qt.texts("beat_sync")
    assert "Beat Sync Cutter" in texts
    assert "Every hit" in texts
    assert "BUILD MONTAGE" in texts


def test_no_music_says_so(qt):
    page = qt.open("beat_sync")
    page.music_row.set("")
    page.render()
    assert qt.messages("warning")


@pytest.mark.ffmpeg
@pytest.mark.parametrize("accent", ["none", "punch"])
def test_a_montage_on_the_beat(qt, media, tmp_path, accent):
    from gui.pages.cutting.beat_sync import ACCENTS

    page = qt.open("beat_sync")
    page.act("clear")
    page.music_row.set(_song(tmp_path / "song.m4a"))
    page.music_row.flush()
    qt.wait_for(lambda: len(page.beats) > 10, 60)
    assert "BPM" in page.status
    strip = page.strip
    assert strip["bars"] and len(strip["beats"]) == len(page.beats)
    page.render()  # no clips yet
    assert "video clips" in qt.messages("warning")[-1]
    for key in ("h264", "hevc10", "vertical_noaudio"):
        assert page.load_file(media[key])
    assert len(page.clipRows) == 3
    page.accent_var.set(ACCENTS[accent])
    out = str(tmp_path / f"montage_{accent}.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    page.accent_var.set(ACCENTS["none"])
    page.act("clear")
    assert not qt.messages("error"), qt.messages("error")
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(8.0, abs=0.1)
    assert info.has_audio and info.require_video().display_size == (1280, 720)

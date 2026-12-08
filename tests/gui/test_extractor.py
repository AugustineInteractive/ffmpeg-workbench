"""Audio Extractor on the Qt window: a soundtrack saved as is, converted, or every track."""

from __future__ import annotations

import subprocess

import pytest

from core import ffmpeg as ff
from core import i18n
from core import loudness as ln
from core.ops import extractor as xo

pytestmark = [pytest.mark.qt]


def test_the_page_shows_its_settings(qt):
    qt.open("extractor")
    texts = qt.texts("extractor")
    assert "Audio Extractor" in texts
    assert "Normalise loudness to -16 LUFS (two-pass, re-encodes)" in texts


def test_a_video_with_no_sound_is_explained(qt, media):
    page = qt.open("extractor")
    page.src_row.set(media["vertical_noaudio"])
    page.render()
    assert qt.messages("warning")
    assert not page.job.busy


def _load(qt, page, path):
    page.src_row.set(path)
    page.src_row.flush()
    qt.pump(0.1)


@pytest.mark.ffmpeg
@pytest.mark.parametrize("fmt", ["copy", "mp3", "flac"])
def test_the_soundtrack_is_extracted(qt, media, tmp_path, fmt):
    page = qt.open("extractor")
    _load(qt, page, media["hevc10"])
    page.fmt_var.set(xo.FORMATS[fmt].label)
    out = str(tmp_path / ("track" + page._ext()))
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    assert not qt.messages("error")
    info = ff.probe(out, use_cache=False)
    assert info.has_audio and not info.has_video
    assert info.require_audio().codec == {"copy": "opus", "mp3": "mp3", "flac": "flac"}[fmt]


@pytest.mark.ffmpeg
def test_normalised_to_16_lufs(qt, media, tmp_path):
    page = qt.open("extractor")
    _load(qt, page, media["hevc10"])
    page.fmt_var.set(xo.FORMATS["flac"].label)
    page.norm_var.set(True)
    out = str(tmp_path / "track_norm.flac")
    page.out_row.set(out)
    try:
        page.render()
        qt.wait_idle()
    finally:
        page.norm_var.set(False)
    assert not qt.messages("error")
    assert ln.measure(out, -16, -1.5, 11).input_i == pytest.approx(-16, abs=1.0)


@pytest.fixture(scope="module")
def two_tracks(media, tmp_path_factory):
    out = str(tmp_path_factory.mktemp("tracks") / "two_tracks.mkv")
    cmd = [ff.ffmpeg_path(), "-y", "-i", media["h264"], "-i", media["mp3"]]
    cmd += ["-map", "0:v", "-map", "0:a", "-map", "1:a", "-c", "copy", "-t", "6", out]
    subprocess.run(cmd, check=True, capture_output=True)
    return out


@pytest.mark.ffmpeg
def test_every_track_one_file_each(qt, media, two_tracks, tmp_path):
    page = qt.open("extractor")
    _load(qt, page, media["h264"])
    every = i18n.t("extractor.every_track")
    assert every not in page.tracks.get()  # one track: not offered
    _load(qt, page, two_tracks)
    assert every in page.tracks.get()
    page.fmt_var.set(xo.FORMATS["copy"].label)
    page.track_var.set(every)
    page.out_row.set(str(tmp_path / "both.m4a"))
    page.render()
    qt.wait_idle()
    assert not qt.messages("error")
    for name, codec in [("both_track1.m4a", "aac"), ("both_track2.mp3", "mp3")]:
        info = ff.probe(str(tmp_path / name), use_cache=False)
        assert info.require_audio().codec == codec and not info.has_video

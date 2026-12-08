"""Start page ("What do you want to do?") and its catalogue."""

import subprocess

import pytest

from core import catalog
from core import ffmpeg as ff

# ── catalogue ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "query,first",
    [
        ("make it smaller", "Universal Downsizer"),
        ("my video is too big", "Universal Downsizer"),
        ("vertical for tiktok", "The Shortifier"),
        ("background noise in my voice", "Voice Isolation"),
        ("subtitles", "Auto-Subtitles"),
        ("captions", "Auto-Subtitles"),
        ("remove gps location", "Metadata Cleaner"),
        ("put videos side by side", "Side-by-Side"),
        ("slow motion", "Framerate Interpolator"),
        ("louder", "Loudness Normalizer"),
        ("shaky", "Deshaker"),
        ("stabilize", "Deshaker"),
        ("black bars", "Auto-Cropper"),
        ("sideways", "Rotate & Flip"),
        ("gif", "Pro GIF Maker"),
        ("download from youtube", "Video Downloader"),
        ("blur a face", "Privacy Blur"),
        ("green screen", "Green Screen Keyer"),
        ("color correction", "Basic Color Corrector"),
        ("record my screen", "Screen Recorder"),
        ("logo", "Image Watermark"),
        ("remove pauses", "Silence Remover"),
        ("60fps", "Framerate Interpolator"),
        ("upscale to 4k", "Resolution Scaler"),
    ],
)
def test_search_understands_everyday_words(query, first):
    assert catalog.search(query)[0] == first


def test_search_ignores_filler():
    assert catalog.search("the") == [] and catalog.search("") == [] and catalog.search("qwzx") == []


@pytest.mark.ffmpeg
def test_suggestions_follow_the_file(media, tmp_path):
    tagged = str(tmp_path / "phone.mp4")
    subprocess.run(
        [
            ff.ffmpeg_path(),
            "-y",
            "-loglevel",
            "error",
            "-i",
            media["h264"],
            "-c",
            "copy",
            "-metadata",
            "location=+51.5074-000.1278/",
            tagged,
        ],
        check=True,
    )
    tips = catalog.suggest(ff.probe(tagged))
    assert tips[0][0] == "Metadata Cleaner" and "GPS" in tips[0][1]
    assert "The Shortifier" in [n for n, _r in tips]  # landscape -> vertical version
    audio = [n for n, _r in catalog.suggest(ff.probe(media["mp3"]))]
    assert "Loudness Normalizer" in audio and "The Shortifier" not in audio
    still = [n for n, _r in catalog.suggest(ff.probe(media["png"]))]
    assert still[0] == "Slideshow Maker"
    assert catalog.describe(ff.probe(media["h264_1080p25"])).startswith(
        "Video · 1920×1080 · 25 fps · 0:05"
    )


# ── the page ─────────────────────────────────────────────────────────────────


def _descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from _descendants(child)


def _text(widget):
    try:
        return widget.cget("text")
    except Exception:  # frames and canvases have no text
        return ""

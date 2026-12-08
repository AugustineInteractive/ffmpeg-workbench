"""core/ops/auto_subs.py: what each output format asks whisper for and writes,
and the language codes a subtitle track is tagged with."""

from __future__ import annotations

import pytest

from core.ops import auto_subs as asu


@pytest.mark.parametrize(
    "fmt,asked,written",
    [
        ("srt", ("srt",), [".srt"]),
        ("vtt", ("vtt",), [".vtt"]),
        ("both", ("srt", "vtt"), [".srt", ".vtt"]),
        ("txt", ("txt",), [".txt"]),
        ("words", ("json",), [".mp4"]),
    ],
)
def test_formats(fmt, asked, written):
    assert asu.whisper_formats(fmt) == asked
    assert asu.FORMAT_EXTS[fmt] == written


def test_language_codes():
    assert asu.iso639_2("en") == "eng"
    assert asu.iso639_2("de") == "deu"
    assert asu.iso639_2("") == "und"
    assert asu.iso639_2("xx") == "und"


def test_a_transcription_knows_its_language_when_given():
    opts = asu.Options("fr", False, 42, "")
    job = asu.Transcription("a.mp4", "base", 0, 10.0, ("srt",), ["a.srt"], opts)
    assert job.detected == "fr"
    auto = asu.Transcription(
        "a.mp4", "base", 0, 10.0, ("srt",), ["a.srt"], opts.__class__("auto", False, 42, "")
    )
    assert auto.detected == ""

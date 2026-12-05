"""The chapter list written out: for a YouTube description, as subtitles, as
WebVTT, as JSON and as the spans written into a video (core/ops/chapters.py)."""

from core.ops.chapters import Chapter, json_data, spans, srt_text, vtt_text, youtube_text


def _three() -> list[Chapter]:
    return [Chapter(0.0, "Intro"), Chapter(65.5, "Main"), Chapter(3725.0, "End")]


def test_a_youtube_description_lists_each_start():
    assert youtube_text(_three()) == "0:00 Intro\n1:05 Main\n1:02:05 End"


def test_subtitles_show_each_chapter_until_the_next():
    assert srt_text(_three(), 3800.0) == (
        "1\n00:00:00,000 --> 00:01:05,499\nIntro\n\n"
        "2\n00:01:05,500 --> 01:02:04,999\nMain\n\n"
        "3\n01:02:05,000 --> 01:03:20,000\nEnd\n"
    )


def test_the_last_chapter_runs_ten_seconds_when_the_length_is_unknown():
    assert srt_text([Chapter(5.0, "Only")], 0.0).splitlines()[1] == (
        "00:00:05,000 --> 00:00:15,000"
    )
    assert vtt_text([Chapter(5.0, "Only")], 0.0).splitlines()[2] == (
        "00:00:05.000 --> 00:00:15.000"
    )


def test_webvtt_cues():
    text = vtt_text([Chapter(0.0, "Intro"), Chapter(90.25, "Next")], 120.0)
    lines = text.splitlines()
    assert lines[:2] == ["WEBVTT", ""]
    assert lines[2:4] == ["00:00:00.000 --> 00:01:30.248", "Intro"]
    assert lines[5:7] == ["00:01:30.250 --> 00:02:00.000", "Next"]


def test_json_and_spans():
    assert json_data(_three())[1] == {"time": 65.5, "timestamp": "1:05", "title": "Main"}
    assert spans(_three(), 3800.0) == [
        (0.0, 65.5, "Intro"),
        (65.5, 3725.0, "Main"),
        (3725.0, 3800.0, "End"),
    ]
    # an unknown length: the last chapter still lasts a moment
    assert spans(_three(), 0.0)[-1] == (3725.0, 3725.001, "End")

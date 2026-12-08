"""Auto-Subtitles with the bundled whisper.cpp engine.

Needs a speech sample and a model, which are too big for the repo: set
CROSSFADER_TEST_WHISPER_DIR to a folder holding ``ggml-base-q5_1.bin`` and
``jfk.wav`` (whisper.cpp's sample).  Skipped otherwise."""

import os

import pytest

from core import whisper

ASSETS = os.environ.get("CROSSFADER_TEST_WHISPER_DIR", "")


def test_commands_and_progress():
    cmd = whisper.transcribe_cmd(
        "a.wav",
        "m.bin",
        "/tmp/out",
        language="de",
        translate=True,
        max_len=40,
        formats=("srt", "vtt"),
        prompt="Workbench",
    )
    assert cmd[0].endswith(("whisper-cli", "whisper-cli.exe"))
    for flag in ("-osrt", "-ovtt", "-tr", "-sow", "--prompt"):
        assert flag in cmd
    assert cmd[cmd.index("-l") + 1] == "de"
    assert whisper.parse_progress("whisper_print_progress_callback: progress = 45%") == 0.45
    assert whisper.parse_progress("nothing") is None


needs_assets = pytest.mark.skipif(
    not (
        ASSETS
        and os.path.isfile(os.path.join(ASSETS, "ggml-base-q5_1.bin"))
        and os.path.isfile(os.path.join(ASSETS, "jfk.wav"))
    ),
    reason="set CROSSFADER_TEST_WHISPER_DIR (ggml-base-q5_1.bin + jfk.wav)",
)


def test_karaoke_word_grouping(tmp_path):
    from core.ops.karaoke import segments_from_whispercpp

    p = tmp_path / "w.json"
    p.write_text(
        '{"transcription": [{"offsets": {"from": 0, "to": 2000}, "text": " Hello world", "tokens": ['
        '{"text": "[_BEG_]", "offsets": {"from": 0, "to": 0}},'
        '{"text": " Hel", "offsets": {"from": 100, "to": 300}},'
        '{"text": "lo", "offsets": {"from": 300, "to": 500}},'
        '{"text": " world", "offsets": {"from": 600, "to": 1200}}]}]}'
    )
    segs = segments_from_whispercpp(str(p))
    assert [w.word for w in segs[0].words] == [" Hello", " world"]
    assert segs[0].words[0].end == 0.5


def _lines():
    from core.ops.karaoke import Line, Word

    words = [Word(" hello", 0.0, 0.4), Word(" big", 0.5, 0.8), Word(" world", 0.9, 1.3)]
    words += [Word(" again", 2.5, 2.9)]  # after a pause: its own caption
    return [Line(0.0, 3.0, "hello big world again", words)]


@pytest.mark.parametrize("style", ["highlight", "pop", "karaoke", "single"])
def test_word_caption_styles(style):
    from core.ops import word_captions as wc

    sc = wc.script(_lines(), (1080, 1920), wc.CaptionStyle(style=style, words=3, caps=True))
    text = sc.render()
    assert "HELLO" in text and "WORLD" in text  # all caps
    starts = [e[1] for e in sc.events]
    assert min(starts) == 0.0 and max(e[2] for e in sc.events) < 4.0
    if style == "karaoke":
        assert "\\kf" in text
    if style == "highlight":
        assert len(sc.events) == 4  # one event per word, the caption re-drawn each time
    groups = wc.groups(_lines(), 3)
    assert [len(g) for g in groups] == [3, 1]

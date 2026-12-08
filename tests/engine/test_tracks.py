"""Tracks & Remux: keep/drop/reorder/label tracks, add tracks, change container, extract."""

import json
import os
import subprocess

import pytest

from core import ffmpeg as ff
from core import remux

ASS = (
    "[Script Info]\nScriptType: v4.00+\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, "
    "SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, "
    "Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\nStyle: Default,Arial,20,"
    "&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,1,0,2,10,10,10,1\n\n[Events]\nFormat: Layer, "
    "Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    "Dialogue: 0,0:00:00.50,0:00:02.00,Default,,0,0,0,,Bonjour\n"
)


@pytest.fixture(scope="module")
def multi(media, tmp_path_factory):
    """Video, English AAC (default), Spanish Opus, English SRT, French ASS, an attached font."""
    d = tmp_path_factory.mktemp("tracks")
    srt, ass = d / "en.srt", d / "fr.ass"
    srt.write_text("1\n00:00:00,500 --> 00:00:02,000\nHello\n", encoding="utf-8")
    ass.write_text(ASS, encoding="utf-8")
    font = os.path.join(os.path.dirname(__file__), "..", "..", "assets", "fonts", "Anton.ttf")
    out = str(d / "multi.mkv")
    ff.check(
        [
            ff.ffmpeg_path(),
            "-y",
            "-v",
            "error",
            "-i",
            media["h264"],
            "-f",
            "lavfi",
            "-t",
            "6",
            "-i",
            "sine=frequency=880:sample_rate=48000",
            "-i",
            str(srt),
            "-i",
            str(ass),
            "-map",
            "0:v",
            "-map",
            "0:a",
            "-map",
            "1:a",
            "-map",
            "2",
            "-map",
            "3",
            "-c:v",
            "copy",
            "-c:a:0",
            "copy",
            "-c:a:1",
            "libopus",
            "-c:s",
            "copy",
            "-metadata:s:a:0",
            "language=eng",
            "-metadata:s:a:1",
            "language=spa",
            "-metadata:s:a:1",
            "title=Spanish dub",
            "-metadata:s:s:0",
            "language=eng",
            "-metadata:s:s:1",
            "language=fra",
            "-disposition:a:0",
            "default",
            "-disposition:a:1",
            "0",
            "-attach",
            os.path.abspath(font),
            "-metadata:s:t",
            "mimetype=font/ttf",
            out,
        ]
    )
    return out


def streams(path):
    r = subprocess.run(
        [
            ff.ffprobe_path(),
            "-v",
            "error",
            "-show_entries",
            "stream=index,codec_type,codec_name,codec_tag_string,start_time:stream_tags=language,title,"
            "filename:stream_disposition=default,forced:format_tags=title",
            "-of",
            "json",
            path,
        ],
        capture_output=True,
        encoding="utf-8",  # ffprobe writes UTF-8 (Windows' default would be cp1252)
        check=True,
    )
    return json.loads(r.stdout)


def test_container_rules():
    def tr(kind, codec):
        return remux.Track(0, 0, kind, codec)

    assert remux.problems([tr("subtitle", "hdmv_pgs_subtitle")], "mp4")[0][1].endswith(
        "(use MKV to keep them)"
    )
    assert "converted" in remux.problems([tr("subtitle", "ass")], "mp4")[0][1]
    assert "can't go into MP4" in remux.problems([tr("audio", "pcm_s24le")], "mp4")[0][1]
    assert remux.problems([tr("audio", "pcm_s24le")], "mov") == []
    assert "only go into MKV" in remux.problems([tr("attachment", "ttf")], "mp4")[0][1]
    assert (
        remux.problems([tr("subtitle", "hdmv_pgs_subtitle"), tr("attachment", "ttf")], "mkv") == []
    )
    with pytest.raises(ValueError):
        remux.remux_command(["a.mkv"], [tr("subtitle", "subrip")], "out.mkv")


@pytest.mark.ffmpeg
def test_lists_tracks(multi):
    plan = remux.Plan()
    plan.load(multi)
    kinds = [(t.kind, t.codec, t.language) for t in plan.tracks]
    assert kinds == [
        ("video", "h264", ""),
        ("audio", "aac", "eng"),
        ("audio", "opus", "spa"),
        ("subtitle", "subrip", "eng"),
        ("subtitle", "ass", "fra"),
        ("attachment", "ttf", ""),
    ]
    assert plan.tracks[1].default and not plan.tracks[2].default
    assert "Anton.ttf" in plan.tracks[5].describe() and "TTF" in plan.tracks[5].describe()


def test_keep_or_leave_out_a_language(multi):
    plan = remux.Plan()
    plan.load(multi)
    assert remux.languages(plan.tracks) == ["eng", "spa", "fra"]  # no video, no font
    assert plan.set_language_kept("eng", False) == 2  # the English sound and subtitles
    assert [t.keep for t in plan.tracks] == [True, False, True, False, True, True]
    assert not plan.language_kept("eng") and plan.language_kept("spa")
    assert plan.tracks[2].default and not plan.tracks[1].default  # still starts with sound
    assert plan.set_language_kept("eng", False) == 0
    plan.set_language_kept("eng", True)
    assert all(t.keep for t in plan.tracks) and plan.tracks[2].default  # the choice stays
    plan.tracks[0].language = "eng"  # video tracks aren't left out by language
    plan.set_language_kept("eng", False)
    assert plan.tracks[0].keep


@pytest.mark.ffmpeg
def test_cli_remux_and_extract(capsys, multi, media, outdir):
    from core import cli

    def run(*argv):
        assert cli.main([*argv, "--json"]) == 0, capsys.readouterr()
        return json.loads(capsys.readouterr().out.strip().splitlines()[-1])

    res = run(
        "remux",
        multi,
        "--to",
        "mp4",
        "--keep-languages",
        "eng",
        "--default-subtitles",
        "eng",
        "--add",
        f"{media['mp3']}:deu:0.25",
        "-o",
        str(outdir / "cli.mp4"),
    )
    data = streams(res["output"])
    langs = [(s["codec_type"], s.get("tags", {}).get("language")) for s in data["streams"]]
    assert langs == [("video", "und"), ("audio", "eng"), ("subtitle", "eng"), ("audio", "deu")]
    assert data["streams"][2]["disposition"]["default"] == 1
    res = run("extract-track", multi, "--track", "3", "-o", str(outdir / "en.srt"))
    assert "Hello" in open(res["output"], encoding="utf-8").read()
    res = run("extract-track", multi, "--track", "2", "-o", str(outdir))
    assert res["output"].endswith("_spa.opus") and res["audio"].startswith("opus")

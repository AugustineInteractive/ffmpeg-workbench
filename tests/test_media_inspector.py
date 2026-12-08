"""Media Inspector checks and the encoder box (the page itself: tests/gui/test_media_inspector.py)."""

import pytest


def test_damage_check_reads_ffmpeg_errors():
    from core import ffmpeg as ff
    from core import media_check as mc

    assert mc.parse_line("") is None
    assert mc.parse_line("[h264 @ 0x55641b8c9980] error while decoding MB 0 15") == (
        "h264",
        "error while decoding MB 0 15",
    )
    assert mc.parse_line(
        "[aist#0:1/aac @ 0x5564] [dec:aac @ 0x5564] Error submitting packet to decoder"
    ) == ("aac", "Error submitting packet to decoder")
    assert mc.parse_line("Truncated file") == ("", "Truncated file")
    info = ff.MediaInfo(
        path="x.ts",
        streams=(ff.Stream(0, "video", codec="h264"), ff.Stream(1, "audio", codec="aac")),
    )
    problems = (
        mc.Problem(2.5, "h264", "error while decoding MB 0 15"),
        mc.Problem(2.6, "h264", "error while decoding MB 3 9"),
        mc.Problem(3.0, "aac", "Reserved bit set."),
        mc.Problem(4.0, "mpegts", "Packet corrupt"),
    )
    notes = mc.notes(mc.CheckReport(problems, 4, completed=True), info)
    assert notes[0][0] == "warn"
    assert "2 in the picture, 1 in the sound, 1 in the file" in notes[0][1]
    assert notes[1] == ("info", "2× h264: error while decoding MB 0 15")  # one kind, counted
    assert mc.notes(mc.CheckReport((), 0, completed=True), info)[0][0] == "ok"
    assert mc.notes(mc.CheckReport((), 0, completed=False), info)[0][0] == "warn"
    assert mc.notes(mc.CheckReport((), 0, completed=False, cancelled=True), info)[0][0] == "info"


def _damaged_copy(src: str, out) -> str:
    """*src* as MPEG-TS with bytes scrambled in its middle half."""
    import random
    import subprocess

    from core import ffmpeg as ff

    ts = str(out / "clean.ts")
    subprocess.run(
        [ff.ffmpeg_path(), "-y", "-i", src, "-c", "copy", ts], check=True, capture_output=True
    )
    data = bytearray((out / "clean.ts").read_bytes())
    rnd = random.Random(3)
    for _ in range(40):
        i = rnd.randrange(len(data) // 4, len(data) * 3 // 4)
        data[i : i + 50] = bytes(rnd.randrange(256) for _ in range(50))
    bad = out / "damaged.ts"
    bad.write_bytes(bytes(data))
    return str(bad)


@pytest.mark.ffmpeg
def test_media_notes_say_what_a_file_lacks(media):
    from core import ffmpeg as ff
    from core.media_notes import diagnose

    notes = [m for _lvl, m in diagnose(ff.probe(media["vertical_noaudio"]))]
    assert any("No audio" in m for m in notes)


@pytest.mark.qt
@pytest.mark.ffmpeg
def test_the_encoder_box_builds_working_args(qt, outdir):
    from core import ffmpeg as ff
    from gui.kit.encoder import EncoderBox

    box = EncoderBox()
    box.set_codec("hevc")
    ve = box.video_encode("mp4")
    assert ve.codec == "hevc" and "-c:v" in ve.args
    out = str(outdir / "p.mp4")
    res = ff.run(
        [ff.ffmpeg_path(), "-y", *ve.pre_input, "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30",
         "-t", "1", *ve.vf_args(), *ve.args, out]
    )  # fmt: skip
    assert res.ok, res.error_summary

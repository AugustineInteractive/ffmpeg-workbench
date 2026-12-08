"""System tools: Screen Recorder back end, settings pages, System Info privacy."""

import os
import shutil
import subprocess
import sys
import time

import pytest

from core import ffmpeg as ff
from core.encoders import VideoEncode


def test_recording_names_never_overwrite(tmp_path):
    from core import recorder

    a = recorder.recording_name(str(tmp_path), "Clip {date}", ".mp4")
    open(a, "w").close()
    b = recorder.recording_name(str(tmp_path), "Clip {date}", ".mp4")
    assert a != b and b.endswith(" (2).mp4")


def test_ffmpeg_command_layout():
    from core import recorder

    cmd = recorder.ffmpeg_command(
        ["-f", "lavfi", "-i", "testsrc"],
        ["mon.monitor", "default"],
        "/x/o.mp4",
        VideoEncode("libx264", "h264", args=["-c:v", "libx264"]),
        seconds=5,
    )
    joined = " ".join(cmd)
    assert "amix=inputs=2:duration=longest:normalize=0" in joined
    assert cmd.index("-t") > cmd.index("-c:v")  # output option, after all inputs
    assert "+frag_keyframe" in joined  # crash-safe MP4


@pytest.mark.ffmpeg
@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signal path")
def test_recording_stops_cleanly_and_is_playable(tmp_path):
    from core import recorder

    out = str(tmp_path / "rec.mp4")
    cmd = recorder.ffmpeg_command(
        ["-re", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30"],
        [],
        out,
        VideoEncode(
            "libx264",
            "h264",
            args=["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"],
        ),
    )
    ended = {}
    rec = recorder.Recording(cmd, out, on_exit=lambda r, rc: ended.setdefault("rc", rc))
    time.sleep(2.0)
    rec.stop()
    time.sleep(0.3)
    assert rec.stopping and "rc" in ended
    info = ff.probe(out, use_cache=False)
    assert info.has_video and info.duration > 1.0


@pytest.mark.ffmpeg
def test_recording_failure_is_noticed(tmp_path):
    from core import recorder

    out = str(tmp_path / "bad.mp4")
    cmd = recorder.ffmpeg_command(
        ["-f", "lavfi", "-i", "nosuchsource"],
        [],
        out,
        VideoEncode("libx264", "h264", args=["-c:v", "libx264"]),
    )
    ended = {}
    rec = recorder.Recording(cmd, out, on_exit=lambda r, rc: ended.setdefault("rc", rc))
    for _ in range(50):
        if "rc" in ended:
            break
        time.sleep(0.1)
    assert ended.get("rc") not in (None, 0) and rec.error_text()


@pytest.mark.gui
def _two_clips(media, tmp_path):
    """The same clip (with a title and an audio language) in two folders."""
    a = tmp_path / "a" / "clip.mkv"
    b = tmp_path / "b" / "clip.mkv"
    for f in (a, b):
        f.parent.mkdir()
    subprocess.run(
        [
            ff.ffmpeg_path(),
            "-y",
            "-loglevel",
            "error",
            "-i",
            media["h264_1080p25"],
            "-c",
            "copy",
            "-metadata",
            "title=secret",
            "-metadata:s:a:0",
            "language=eng",
            str(a),
        ],
        check=True,
    )
    shutil.copyfile(a, b)
    return a, b


def test_batch_finds_subfolders_and_skips_done_files(tmp_path):
    from core.ops import batch as batch_ops

    for rel in ("a.mp4", "sub/b.mp4", "sub/deeper/c.mp3", ".hidden/d.mp4", "sub/e.part.mp4"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes(b"x")
    (tmp_path / "notes.txt").write_bytes(b"x")
    found = batch_ops.subfolders(str(tmp_path), (".mp4", ".mp3"))
    assert [(os.path.relpath(f, tmp_path), rel) for f, rel in found] == [
        ("a.mp4", ""),
        (os.path.join("sub", "b.mp4"), "sub"),
        (os.path.join("sub", "deeper", "c.mp3"), os.path.join("sub", "deeper")),
    ]
    info = ff.MediaInfo(path="a.mp4", streams=(ff.Stream(0, "audio", codec="aac"),))
    out = tmp_path / "out"
    out.mkdir()
    (out / "a.mp3").write_bytes(b"made before")
    src = str(tmp_path / "a.mp4")
    skip = batch_ops.plan("audio_mp3", info, src, str(out), {"skip_done": True}, set())
    assert skip == "already done (a.mp3)"
    again = batch_ops.plan("audio_mp3", info, src, str(out), {}, set())
    assert isinstance(again, tuple) and again[0].endswith("a (2).mp3")
    # made earlier in the same run (two sources of one name): numbered, never skipped
    taken = {os.path.normcase(str(out / "a.mp3"))}
    same = batch_ops.plan("audio_mp3", info, src, str(out), {"skip_done": True}, taken)
    assert isinstance(same, tuple) and same[0].endswith("a (2).mp3")

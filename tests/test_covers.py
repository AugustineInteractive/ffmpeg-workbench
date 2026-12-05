"""A cover picture stored as a video stream ahead of the real video (WMV, AVI):
the tools use the video, not a solid frame of the cover."""

from __future__ import annotations

from dataclasses import replace

import pytest

from core import ffmpeg as ff
from core import proc


@pytest.fixture(scope="module")
def covered(tmp_path_factory) -> str:
    """A WMV whose first stream is a one-frame JPEG cover, then the sound and the video."""
    folder = tmp_path_factory.mktemp("cover")
    cover, clip, out = (str(folder / n) for n in ("cover.jpg", "clip.wmv", "covered.wmv"))
    run = [ff.ffmpeg_path(), "-v", "error", "-y"]
    ff.check([*run, "-f", "lavfi", "-i", "color=c=orange:s=640x640", "-frames:v", "1", cover])
    src = ["-f", "lavfi", "-i", "testsrc2=s=320x240:r=25:d=4", "-f", "lavfi", "-i", "sine=d=4"]
    ff.check([*run, *src, "-c:v", "wmv2", "-c:a", "wmav2", clip])
    ff.check([*run, "-i", cover, "-i", clip, "-map", "0", "-map", "1", "-c", "copy", out])
    return out


@pytest.mark.ffmpeg
def test_the_cover_is_not_the_video(covered):
    info = ff.probe(covered, use_cache=False)
    v = info.require_video()
    assert (v.codec, v.width) == ("wmv2", 320)
    assert [s.codec for s in info.streams if s.attached_pic] == ["mjpeg"]


@pytest.mark.ffmpeg
def test_previews_and_renders_show_the_video(covered):
    ff.probe(covered)
    assert ff.grab_frame_png(covered, 2.0, width=160) is not None  # was None: only the cover
    graph = ["-filter_complex", "[0:v]scale=64:64[o]", "-map", "[o]", "-t", "2"]
    cmd = [ff.ffmpeg_path(), "-v", "error", "-i", covered, *graph, "-f", "framecrc", "-"]
    r = proc.run(cmd, timeout=60)
    assert sum(ln.startswith("0,") for ln in r.stdout.splitlines()) >= 45  # not 1


def test_commands_name_the_video_stream(monkeypatch):
    info = ff.parse_probe_json(
        "x.wmv",
        {
            "streams": [
                {"index": 0, "codec_type": "video", "codec_name": "mjpeg"},
                {"index": 1, "codec_type": "audio", "codec_name": "wmav2"},
                {"index": 2, "codec_type": "video", "codec_name": "wmv3"},
            ]
        },
    )
    s = list(info.streams)
    s[0] = replace(s[0], attached_pic=True)
    info = replace(info, streams=tuple(s))
    monkeypatch.setattr(ff.os.path, "isfile", lambda p: p == "x.wmv")
    monkeypatch.setattr(ff, "_probe_key", lambda p: ("x.wmv", 1, 1))
    monkeypatch.setattr(ff, "_cached", lambda key: info)
    ffm = ff.ffmpeg_path()

    cmd = [ffm, "-i", "x.wmv", "-filter_complex", "[0:v]scale=2:2[v];[0:v:1]null[w]"]
    cmd += ["-map", "[v]", "-map", "0:v:0?", "-map", "0:a", "o.mp4"]
    out = ff.skip_covers(cmd)
    assert out[4] == "[0:2]scale=2:2[v];[0:v:1]null[w]"  # only "the first video" changes
    assert out[8] == "0:2?" and out[10] == "0:a" and "-discard:0" not in out

    auto = ff.skip_covers([ffm, "-ss", "3", "-i", "x.wmv", "-frames:v", "1", "o.png"])
    assert auto[3:7] == ["-discard:0", "all", "-i", "x.wmv"]  # FFmpeg's own pick skips it

    whole = [ffm, "-i", "x.wmv", "-map", "0", "-c", "copy", "o.mkv"]
    assert ff.skip_covers(whole) == whole  # a remux keeps everything
    other = [ffm, "-i", "y.mp4", "-filter_complex", "[0:v]null[v]", "o.mp4"]
    assert ff.skip_covers(other) == other  # files without such a cover: untouched


@pytest.mark.ffmpeg
def test_a_still_picture_previews_at_any_time(tmp_path):
    """FFmpeg 9.0.2 gives no frame of a JPEG after any seek, even to 0 s."""
    for name in ("photo.jpg", "photo.png"):
        path = str(tmp_path / name)
        src = ["-f", "lavfi", "-i", "testsrc2=s=320x240", "-frames:v", "1", path]
        ff.check([ff.ffmpeg_path(), "-v", "error", "-y", *src])
        for at in (0.0, 3.0):
            assert ff.grab_frame_png(path, at, width=160) is not None, (name, at)


def test_seeks_are_left_out_only_for_single_pictures():
    ffm = ff.ffmpeg_path()
    cmd = [ffm, "-ss", "2", "-i", "a.jpg", "-ss", "1", "-i", "b.mp4", "-loop", "1"]
    cmd += ["-ss", "3", "-i", "c.png", "o.mp4"]
    assert ff.still_seeks(cmd) == [ffm, "-i", "a.jpg", "-ss", "1", "-i", "b.mp4", *cmd[9:]]


def test_a_clock_rate_is_replaced_by_the_frames_own_rate(monkeypatch):
    """WMV keeps no average frame rate; FFmpeg's other figure is its 1000 Hz clock."""
    info = ff.parse_probe_json(
        "x.wmv",
        {
            "streams": [
                {
                    "index": 0,
                    "codec_type": "video",
                    "codec_name": "wmv3",
                    "r_frame_rate": "1000/1",
                    "avg_frame_rate": "0/0",
                }
            ]
        },
    )
    assert info.require_video().fps == 1000
    times = "\n".join(f"{n / 10 + (0.004 if n % 3 else 0):.3f}," for n in range(55))
    monkeypatch.setattr(ff.proc, "run", lambda *a, **k: proc.ProcResult((), 0, times, "", 0.0))
    assert ff._measured_fps(info, 5).require_video().fps == 10  # pyright: ignore[reportPrivateUsage]

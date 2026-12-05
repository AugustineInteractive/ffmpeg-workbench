"""The Timeline Editor: its project and rendering (core/timeline.py) and the page."""

from __future__ import annotations

import os
import subprocess
from dataclasses import asdict

import pytest

from core import ffmpeg as ff
from core import keyframes as kf
from core import timeline as tl


def _project(media, still: str) -> tl.Project:
    p = tl.Project.new(1280, 720, 30)
    text, over, main, music = p.tracks
    a = tl.clip_for(media["h264"], ff.probe(media["h264"]), 0)
    a.src_in, a.src_out, a.fade_in = 1.0, 4.0, 0.5
    b = tl.clip_for(media["h264_1080p25"], ff.probe(media["h264_1080p25"]), 2.5)
    b.crossfade, b.speed, b.effect, b.fade_out = 0.5, 2.0, "noir", 1.0
    main.clips = [a, b]
    img = tl.clip_for(still, None, 1.0)
    img.size, img.length = 30.0, 3.0
    img.keys = [asdict(kf.Key(0, 20, 20, 100, 0, 1)), asdict(kf.Key(3, 80, 70, 140, 30, 0.5))]
    over.clips = [img]
    text.clips = [tl.Clip("text", 0.5, text="Hello timeline", length=3, fade_in=0.3, fade_out=0.3)]
    music_clip = tl.clip_for(media["mp3"], ff.probe(media["mp3"]), 0, kind="audio")
    music_clip.volume, music_clip.fade_out = 0.3, 1.0
    music.clips = [music_clip]
    return p


@pytest.fixture
def still(tmp_path):
    path = str(tmp_path / "still.png")
    ff.check(
        [ff.ffmpeg_path(), "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360", "-frames:v", "1", path]
    )
    return path


def _run(cmd: list[str]) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(cmd, capture_output=True, timeout=240, stdin=subprocess.DEVNULL)


@pytest.mark.ffmpeg
def test_the_whole_project_renders(media, still, tmp_path):
    p = _project(media, still)
    assert p.duration == pytest.approx(8.0)  # the music is the longest
    out = str(tmp_path / "t.mp4")
    pl = tl.plan(p, folder=str(tmp_path))
    r = _run(
        [
            ff.ffmpeg_path(),
            "-y",
            "-v",
            "error",
            *pl.inputs,
            "-filter_complex",
            pl.graph,
            "-map",
            "[vout]",
            "-map",
            "[aout]",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            out,
        ]
    )
    assert r.returncode == 0, r.stderr[-800:]
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(8.0, abs=0.15) and (info.width, info.height) == (
        1280,
        720,
    )
    assert info.has_audio


@pytest.mark.ffmpeg
@pytest.mark.parametrize("at", [0.2, 1.5, 2.75, 3.5])
def test_a_preview_frame_is_the_render(media, still, tmp_path, at):
    """Mid-fade, mid-crossfade, mid-move: the one-frame preview equals the export."""
    p = _project(media, still)
    pl = tl.plan(p, folder=str(tmp_path), sound=False)
    full = str(tmp_path / "full.mp4")
    _run(
        [
            ff.ffmpeg_path(),
            "-y",
            "-v",
            "error",
            *pl.inputs,
            "-filter_complex",
            pl.graph,
            "-map",
            "[vout]",
            "-c:v",
            "libx264",
            "-qp",
            "0",
            "-preset",
            "ultrafast",
            full,
        ]
    )
    cmd = tl.preview_cmd(p, at, (320, 180), str(tmp_path))
    assert cmd is not None
    png = _run(cmd).stdout
    assert png.startswith(b"\x89PNG")
    head = [ff.ffmpeg_path(), "-v", "error"]
    grab = ["-vf", "scale=32:18,format=gray", "-f", "rawvideo", "-"]
    a = subprocess.run(
        [*head, "-f", "png_pipe", "-i", "-", *grab], input=png, capture_output=True, timeout=60
    ).stdout
    b = _run([*head, "-ss", f"{at}", "-i", full, "-frames:v", "1", *grab]).stdout
    diff = sum(abs(x - y) for x, y in zip(a, b, strict=True)) / len(a)
    assert diff < 12, (at, diff)


def test_editing_and_saving(tmp_path):
    p = tl.Project.new()
    main = next(t for t in p.tracks if t.kind == "main")
    clip = tl.Clip("video", 2.0, "/x/a.mp4", src_in=1.0, src_out=9.0, src_duration=10.0)
    clip.keys = [asdict(kf.Key(0, 10)), asdict(kf.Key(6, 90))]
    main.clips.append(clip)
    assert clip.duration == pytest.approx(8.0) and clip.end == pytest.approx(10.0)
    second = p.split(clip.id, 5.0)
    assert second is not None
    assert (clip.src_out, second.src_in, second.src_out) == (4.0, 4.0, 9.0)
    assert clip.end == pytest.approx(5.0) and second.end == pytest.approx(10.0)
    assert second.keys[0]["t"] == pytest.approx(3.0)  # the keys after the cut, in its own time
    assert p.split(clip.id, 9.0) is None  # not inside it
    path = str(tmp_path / "p.ffwtl")
    p.save(path)
    again = tl.Project.load(path)
    assert again.duration == pytest.approx(10.0) and len(again.tracks) == 4
    assert again.missing() == ["/x/a.mp4"]
    with pytest.raises(ValueError):
        tl.Project.from_json('{"version": 99}')


def test_speed_changes_length_and_sound_tempo():
    c = tl.Clip("video", 0.0, "a.mp4", src_in=0.0, src_out=10.0, speed=4.0)
    assert c.duration == pytest.approx(2.5)
    assert tl._tempo_steps(4.0) == [2.0, 2.0]
    assert tl._tempo_steps(0.25) == [0.5, 0.5]


def _page_project(ui, media, still):
    tab = ui.open("Timeline Editor")
    tab.player.stop()
    tab.session.replace(tl.Project.new(1280, 720, 30).to_json())
    tab.canvas.set_playhead(0.0)
    assert tab.load_file(media["h264"])  # the first file goes onto the main track
    ui.wait_for(lambda: any(c for tr in tab.project.tracks for c in tr.clips), 30)
    tab.edits.add_to_bin(media["h264_b"])
    tab.edits.place(media["h264_b"], "main")
    tab.edits.add_to_bin(still)
    pic = tab.edits.place(still, "overlay")
    assert pic is not None and pic.kind == "image"
    title = tab.edits.add_text()
    assert title is not None
    tab.edits.edit_clip(lambda c: setattr(c, "text", "It's 100% {working}"))
    return tab, next(t for t in tab.project.tracks if t.kind == "main")


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_the_page_edits_with_undo(ui, media, still):
    tab, main = _page_project(ui, media, still)
    assert [round(c.start, 2) for c in main.clips] == [0.0, 6.0]  # one after the other
    before = tab.project.to_json()
    tab.canvas.selected = main.clips[1].id
    tab.canvas.playhead = 8.0
    tab.edits.split()
    assert len(main.clips) == 3
    tab.session.undo()
    assert len(next(t for t in tab.project.tracks if t.kind == "main").clips) == 2
    tab.session.redo()
    tab.session.undo()
    assert tab.project.to_json() == before


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_the_page_previews_plays_and_renders(ui, media, outdir, still):
    tab, _main = _page_project(ui, media, still)
    tab.player.photo = None
    tab.canvas.set_playhead(1.0)
    ui.wait_for(lambda: tab.player.photo is not None, 60)
    tab.player.play()
    ui.wait_for(lambda: tab.canvas.playhead > 1.3, 30)  # it plays, moving the playhead
    tab.player.stop()
    out = str(outdir / "timeline.mp4")
    tab.out_row.set(out)
    tab.render()
    ui.wait_idle(300)
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(10.0, abs=0.2) and info.has_audio  # 6 s + 4 s
    assert os.path.getsize(out) > 0

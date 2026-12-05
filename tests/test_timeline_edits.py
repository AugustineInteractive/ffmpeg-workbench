"""Timeline editing: duplicate, paste, ripple delete, close gaps, detach the
sound, extra tracks (core/timeline.py)."""

from __future__ import annotations

import pytest

from core import timeline as tl


def _main(p: tl.Project) -> tl.Track:
    return next(t for t in p.tracks if t.kind == "main")


def _video(start: float, length: float) -> tl.Clip:
    return tl.Clip("video", start, "a.mp4", src_in=0.0, src_out=length, src_duration=60.0)


def _project() -> tl.Project:
    p = tl.Project.new()
    _main(p).clips = [_video(0, 4), _video(4, 3), _video(7, 5)]
    return p


def test_duplicate_on_the_main_track_makes_room():
    p = _project()
    first = _main(p).clips[0]
    copy = p.duplicate(first.id)
    starts = [c.start for c in _main(p).clips]
    assert copy.id != first.id and copy.start == 4.0
    assert starts == [0.0, 4.0, 8.0, 11.0]  # the rest moved 4 s later
    copy.keys.append({"t": 1.0})
    assert first.keys == []  # a real copy, not shared lists


def test_a_copy_on_an_overlay_track_covers_nothing_else():
    p = _project()
    overlay = next(t for t in p.tracks if t.kind == "overlay")
    clip = tl.Clip("image", 2.0, "pic.png", length=3.0)
    overlay.clips = [clip, tl.Clip("image", 6.0, "b.png", length=2.0)]
    copy = p.insert_copy(clip, overlay.id, 9.0)
    assert [c.start for c in overlay.clips] == [2.0, 6.0, 9.0]
    assert copy.path == "pic.png"


def test_ripple_delete_pulls_the_rest_back():
    p = _project()
    middle = _main(p).clips[1]
    p.ripple_remove(middle.id)
    assert [(c.start, c.end) for c in _main(p).clips] == [(0.0, 4.0), (4.0, 9.0)]


def test_close_gaps_keeps_crossfades_overlapping():
    p = tl.Project.new()
    a, b, c = _video(0, 4), _video(6, 3), _video(12, 2)
    c.crossfade = 1.0
    _main(p).clips = [a, b, c]
    p.close_gaps(_main(p).id)
    assert [x.start for x in _main(p).clips] == [0.0, 4.0, 6.0]  # c dissolves over b's last second


def test_detach_audio_lines_the_sound_up_and_mutes_the_picture():
    p = _project()
    clip = _main(p).clips[1]
    clip.speed = 2.0
    sound = p.detach_audio(clip.id)
    assert sound is not None and sound.kind == "audio"
    music = next(t for t in p.tracks if t.kind == "audio")
    assert sound in music.clips
    assert (sound.start, sound.duration, sound.speed) == (clip.start, clip.duration, 2.0)
    assert clip.volume == 0.0
    assert p.detach_audio(clip.id) is None  # nothing left to take


def test_extra_tracks_and_taking_them_away():
    p = tl.Project.new()
    overlay2 = p.add_track("overlay")
    music2 = p.add_track("audio")
    assert p.tracks[0] is overlay2 and p.tracks[-1] is music2
    assert (overlay2.name, music2.name) == ("Overlay 2", "Music 2")
    with pytest.raises(ValueError):
        p.add_track("main")
    assert p.remove_track(overlay2.id)
    first_music = next(t for t in p.tracks if t.kind == "audio")
    assert p.remove_track(music2.id)  # empty, and another music track is left
    assert not p.remove_track(first_music.id)  # the last music track stays
    loaded = tl.Project.from_json(p.to_json())
    assert [t.kind for t in loaded.tracks] == [t.kind for t in p.tracks]


@pytest.mark.ffmpeg
def test_two_overlay_tracks_render(media, tmp_path):
    from core import ffmpeg as ff

    info = ff.probe(media["h264"])
    p = tl.Project.new(640, 360, 25)
    _main(p).clips = [tl.clip_for(media["h264"], info, 0)]
    top = p.add_track("overlay")
    first = next(t for t in p.tracks if t.kind == "overlay" and t is not top)
    for tr, x in ((first, 25.0), (top, 75.0)):
        c = tl.clip_for(media["h264"], info, 0.5)
        c.src_out, c.size, c.x = 1.5, 30.0, x
        tr.clips = [c]
    pl = tl.plan(p, folder=str(tmp_path), sound=False)
    out = str(tmp_path / "two.mp4")
    cmd = [ff.ffmpeg_path(), "-y", "-v", "error", *pl.inputs, "-filter_complex", pl.graph]
    ff.check([*cmd, "-map", "[vout]", "-t", "1", "-c:v", "libx264", "-preset", "ultrafast", out])
    assert ff.probe(out, use_cache=False).require_video().width == 640

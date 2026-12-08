"""The Timeline Editor's sound while it plays (core/timeline.py sound_plan,
live_sound_cmd) and what both windows share (core/timeline_files.py)."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from core import proc
from core import timeline as tl
from core.timeline_files import clock


def _tracks(p: tl.Project) -> dict[str, tl.Track]:
    return {t.kind: t for t in reversed(p.tracks)}


def test_the_clock_reads_minutes_and_tenths():
    assert clock(0) == "0:00.0"
    assert clock(75.25) == "1:15.2"
    assert clock(-3) == "0:00.0"


def test_nothing_to_hear_is_none():
    p = tl.Project.new()
    assert tl.sound_plan(p) is None
    assert tl.live_sound_cmd(p, 0.0, 5.0) is None
    _tracks(p)["text"].clips = [tl.Clip("text", 0.0, text="Hi", length=3)]
    assert tl.sound_plan(p) is None  # words make no sound


def test_muted_and_hidden_tracks_are_not_heard():
    p = tl.Project.new()
    music = _tracks(p)["audio"]
    music.clips = [tl.Clip("audio", 0.0, "song.mp3", src_out=4.0, src_duration=10.0)]
    plan = tl.sound_plan(p, 1.0, 3.0)
    assert plan is not None and "[aout]" in plan.graph and plan.duration == pytest.approx(2.0)
    music.muted = True
    assert tl.sound_plan(p) is None


@pytest.mark.ffmpeg
def test_the_sound_comes_out_as_pcm_for_the_player(media):
    info = ff.probe(media["h264"])
    p = tl.Project.new(640, 360, 25)
    main = _tracks(p)["main"]
    main.clips = [tl.clip_for(media["h264"], info, 0.0)]
    cmd = tl.live_sound_cmd(p, 0.5, 1.0)
    assert cmd is not None
    r = proc.run(cmd, timeout=60, text=False)
    assert r.returncode == 0
    # one second of 16-bit stereo (give or take a frame of sound)
    assert abs(len(r.stdout) - tl.LIVE_RATE * 4) < tl.LIVE_RATE * 4 * 0.05
    main.hidden = True  # a hidden picture track is silent too
    assert tl.live_sound_cmd(p, 0.5, 1.0) is None

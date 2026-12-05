"""Timeline Editor (1.4.5): copy / paste / duplicate, delete and close the gap,
a clip's sound on its own clip, extra tracks, zoom to fit, the not-saved mark
and the timeline kept safe for the next session."""

from __future__ import annotations

import os

import pytest

pytestmark = [pytest.mark.gui, pytest.mark.ffmpeg]


def _main(tab):
    return next(t for t in tab.project.tracks if t.kind == "main")


def test_clip_tools(ui, media):
    tab = ui.open("Timeline Editor")
    tab.new_project()
    a = tab.place(media["h264"], "main")
    b = tab.place(media["h264_1080p25"], "main")
    assert a is not None and b is not None
    starts = [c.start for c in _main(tab).clips]

    tab.canvas.selected = a.id
    copy = tab.duplicate()
    assert copy is not None and len(_main(tab).clips) == 3
    assert _main(tab).clips[2].start == pytest.approx(starts[1] + a.duration)  # b made room

    tab.copy()
    tab.canvas.set_playhead(0.0)
    pasted = tab.paste()
    assert pasted is not None and pasted.start == 0.0 and len(_main(tab).clips) == 4

    tab.canvas.selected = pasted.id
    tab.ripple_delete()
    assert len(_main(tab).clips) == 3 and _main(tab).clips[0].start == 0.0

    tab.canvas.selected = b.id
    sound = tab.detach_audio()
    music = next(t for t in tab.project.tracks if t.kind == "audio")
    assert sound is not None and sound in music.clips and b.volume == 0

    tab.undo()  # one step back: the sound is with its picture again
    music = next(t for t in tab.project.tracks if t.kind == "audio")
    assert music.clips == []

    before = len(tab.project.tracks)
    tab.add_track("overlay")
    assert len(tab.project.tracks) == before + 1

    tab.zoom_fit()
    ui.pump(0.1)
    assert not ui.dialogs.errors()


def test_the_unsaved_mark_and_the_safe_copy(ui, media, tmp_path):
    from tabs.timeline_editor import autosave_path

    tab = ui.open("Timeline Editor")
    tab.new_project()
    assert not tab.unsaved and "•" not in tab.name_lbl.cget("text")
    tab.place(media["h264"], "main")
    ui.pump(0.1)
    assert tab.unsaved and "•" in tab.name_lbl.cget("text")
    tab.autosave()
    assert os.path.isfile(autosave_path())

    ui.answer_save_as(str(tmp_path / "mine.ffwtl"))
    tab.save_project()
    assert not tab.unsaved and not os.path.isfile(autosave_path())  # saved: no safe copy needed

    tab.place(media["h264"], "main")
    tab.autosave()
    kept = len(_main(tab).clips)
    # the next session: a new, empty timeline must not throw the safe copy away
    tab._saved = tab.project.to_json()
    tab.new_project()
    assert os.path.isfile(autosave_path())
    tab.restore()
    assert len(_main(tab).clips) == kept
    tab.discard_autosave()
    assert not os.path.isfile(autosave_path())


def test_clips_show_pictures_and_waveforms(ui, media):
    tab = ui.open("Timeline Editor")
    tab.new_project()
    video = tab.place(media["h264"], "main")
    tab.place(media["mp3"], "audio")
    looks = tab.canvas.looks
    ui.wait_for(lambda: video.path in looks.pictures and media["mp3"] in looks.peaks, timeout=60)
    assert len(looks.pictures[video.path]) >= 8
    assert max(looks.peaks[media["mp3"]]) > 0
    tab.refresh()  # drawn without errors
    ui.pump(0.2)

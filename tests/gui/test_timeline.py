"""The Timeline Editor on the Qt window: placing and editing clips (with undo),
dragging and trimming them on the tracks, the chosen clip's settings, the
project file and its safe copy, the preview and playing, saving a frame, and
a real export."""

from __future__ import annotations

import os

import pytest

from core import ffmpeg as ff
from core import timeline as tl

pytestmark = [pytest.mark.qt]


def _main(page) -> tl.Track:
    return next(t for t in page.project.tracks if t.kind == "main")


def _fresh(qt):
    page = qt.open("timeline")
    page.player.stop()
    qt.answer(0)  # "start a new timeline?" - yes
    page.files.new_project()
    qt.reset()
    page.canvas.set_playhead(0.0)
    return page


@pytest.fixture
def still(tmp_path):
    path = str(tmp_path / "still.png")
    ff.check(
        [ff.ffmpeg_path(), "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360", "-frames:v", "1", path]
    )
    return path


def test_the_page_shows_its_tools(qt):
    qt.open("timeline")
    texts = qt.texts("timeline")
    assert "Timeline Editor" in texts
    for label in ("Split at playhead", "Close gaps", "Delete and close the gap", "Media"):
        assert label in texts, label
    assert "Copy" in texts and "Add text" in texts  # the marks 1.4 drew before them are gone
    assert "RENDER TIMELINE" in texts


def test_an_empty_timeline_says_so(qt):
    page = _fresh(qt)
    page.render()
    assert qt.messages("warning")
    assert not page.job.busy
    qt.reset()
    page.stills.save()  # nothing to save a frame of: says so, asks nothing
    assert qt.messages("warning")


@pytest.mark.ffmpeg
def test_clip_tools(qt, media):
    page = _fresh(qt)
    a = page.edits.place(media["h264"], "main")
    b = page.edits.place(media["h264_1080p25"], "main")
    assert a is not None and b is not None
    starts = [c.start for c in _main(page).clips]

    page.canvas.selected = a.id
    copy = page.edits.duplicate()
    assert copy is not None and len(_main(page).clips) == 3
    assert _main(page).clips[2].start == pytest.approx(starts[1] + a.duration)  # b made room

    page.edits.copy()
    page.canvas.set_playhead(0.0)
    pasted = page.edits.paste()
    assert pasted is not None and pasted.start == 0.0 and len(_main(page).clips) == 4

    page.canvas.selected = pasted.id
    page.edits.ripple_delete()
    assert len(_main(page).clips) == 3 and _main(page).clips[0].start == 0.0

    page.canvas.selected = b.id
    sound = page.edits.detach_audio()
    music = next(t for t in page.project.tracks if t.kind == "audio")
    assert sound is not None and sound in music.clips and b.volume == 0

    page.session.undo()  # one step back: the sound is with its picture again
    music = next(t for t in page.project.tracks if t.kind == "audio")
    assert music.clips == []

    before = len(page.project.tracks)
    page.act("track_overlay")
    assert len(page.project.tracks) == before + 1
    assert len(page.canvas.rows) == before + 1  # the QML's list of tracks too

    page.edits.zoom_fit()
    qt.pump(0.1)
    assert not qt.messages("error")


@pytest.mark.ffmpeg
def test_split_undo_and_redo(qt, media):
    page = _fresh(qt)
    page.edits.place(media["h264"], "main")
    page.edits.place(media["h264_b"], "main")
    main = _main(page)
    assert [round(c.start, 2) for c in main.clips] == [0.0, 6.0]  # one after the other
    before = page.project.to_json()
    page.canvas.selected = main.clips[1].id
    page.canvas.playhead = 8.0
    page.act("split")
    assert len(_main(page).clips) == 3
    assert page.canvas.model.rowCount() == 3  # the tracks show it
    page.act("undo")
    assert len(_main(page).clips) == 2
    page.act("redo")
    page.act("undo")
    assert page.project.to_json() == before


@pytest.mark.ffmpeg
def test_dragging_moves_snaps_and_trims(qt, media):
    page = _fresh(qt)
    a = page.edits.place(media["h264"], "main")
    b = page.edits.place(media["h264_b"], "main")
    assert a is not None and b is not None
    canvas = page.canvas
    canvas.set_zoom(50.0)
    row = page.project.tracks.index(_main(page))
    steps = len(page.session.undo_steps)

    # b dragged 2 s later, then back to 0.1 s after a's end: it snaps to a's end
    x = (b.start + 1) * canvas.zoom
    canvas.press(x, row)
    assert canvas.selected == b.id
    canvas.motion(x + 100, row)
    assert b.start == pytest.approx(a.end + 2.0)
    canvas.motion(x + 5, row)
    assert b.start == pytest.approx(a.end) and canvas.snapAt == pytest.approx(a.end)
    canvas.release()
    assert len(page.session.undo_steps) == steps + 1  # one drag, one undo step

    # a's right end dragged in by a second: trimmed
    end = a.end
    canvas.press(end * canvas.zoom - 2, row)
    canvas.motion(end * canvas.zoom - 52, row)
    canvas.release()
    assert a.end == pytest.approx(end - 1.0, abs=0.05)
    assert canvas.cursorAt(a.end * canvas.zoom, row) == "trim"
    assert canvas.cursorAt((a.start + 1) * canvas.zoom, row) == "move"

    # a video can't go on the music track: dragged there, it stays on its own
    music = page.project.tracks.index(next(t for t in page.project.tracks if t.kind == "audio"))
    canvas.press((a.start + 1) * canvas.zoom, row)
    canvas.motion((a.start + 1) * canvas.zoom, music)
    canvas.release()
    assert a in _main(page).clips

    # the ruler moves the playhead; the eye hides a track (undoable)
    canvas.scrub(3.5 * canvas.zoom)
    assert canvas.playhead == pytest.approx(3.5) and page.position == pytest.approx(3.5)
    canvas.toggle(row)
    assert _main(page).hidden and canvas.rows[row]["off"]
    page.session.undo()
    assert not _main(page).hidden


@pytest.mark.ffmpeg
def test_the_clip_settings_change_the_chosen_clip(qt, media):
    page = _fresh(qt)
    clip = page.edits.place(media["h264"], "main")
    assert clip is not None
    insp = page.inspector
    assert insp.title == os.path.basename(media["h264"])
    attrs = [r["attr"] for r in insp.timing]
    assert attrs == [
        "start",
        "src_in",
        "src_out",
        "speed",
        "volume",
        "fade_in",
        "fade_out",
        "crossfade",
    ]
    speed = next(r for r in insp.timing if r["attr"] == "speed")
    speed["var"].set("2")
    insp.apply("speed")
    assert clip.speed == 2.0
    speed["var"].set("99")  # beyond what's allowed: the most there is
    insp.apply("speed")
    assert clip.speed == 16.0
    page.session.undo()
    clip = page.project.find(clip.id)[1]  # (the project came back from its saved state)
    assert clip.speed == 2.0
    page.canvas.press((clip.start + 0.5) * page.canvas.zoom, page.project.tracks.index(_main(page)))
    page.canvas.release()
    assert insp.title == os.path.basename(media["h264"])

    # an effect, and one of its settings
    insp.effectVar.set(next(n for n in insp.effects if "Noir" in n))
    clip = page.project.find(clip.id)[1]
    assert clip.effect == "noir" and insp.params
    first = insp.params[0]
    if "var" in first and first["kind"] == "number":
        first["var"].set(first["lo"])
        qt.wait_for(lambda: first["key"] in clip.effect_values, timeout=5)


@pytest.mark.ffmpeg
def test_a_title_s_words_and_keyframes(qt, media):
    page = _fresh(qt)
    page.edits.place(media["h264"], "main")
    insp = page.inspector
    title = page.edits.add_text()
    assert title is not None and insp.kind == "text"
    insp.setWords("Hello there")
    assert title.text == "Hello there"
    assert insp.hasKeys and not insp.hasEffect
    page.canvas.playhead = title.start + 1.0
    insp.keys.on_var.set(True)  # keyframes on: the first key starts where the title is
    insp.keys.add_here()
    assert [k["t"] for k in title.keys] == [0.0, 1.0]
    assert not qt.messages("error")


@pytest.mark.ffmpeg
def test_the_unsaved_mark_and_the_safe_copy(qt, media, tmp_path):
    from core.timeline_files import autosave_path

    page = _fresh(qt)
    assert not page.unsaved and "•" not in page.projectName
    page.edits.place(media["h264"], "main")
    qt.pump(0.1)
    assert page.unsaved and "•" in page.projectName
    page.session.autosave()
    assert os.path.isfile(autosave_path())

    qt.choose_file(str(tmp_path / "mine.ffwtl"))
    page.act("save")
    assert not page.unsaved and not os.path.isfile(autosave_path())  # saved: no safe copy
    assert page.projectName == "mine.ffwtl"

    page.edits.place(media["h264"], "main")
    page.session.autosave()
    kept = len(_main(page).clips)
    # the next session: a new, empty timeline must not throw the safe copy away
    page.session.saved = page.project.to_json()
    page.files.new_project()
    assert os.path.isfile(autosave_path())
    page.act("restore")
    assert len(_main(page).clips) == kept
    assert not page.restoreOffered
    page.act("discard")
    assert not os.path.isfile(autosave_path())

    # the saved project opens again (dropped on the page, too)
    qt.answer(0)
    assert page.load_file(str(tmp_path / "mine.ffwtl"))
    assert len(_main(page).clips) == 1 and page.session.path.endswith("mine.ffwtl")
    assert page.size_var.get() == "1920x1080"


@pytest.mark.ffmpeg
def test_clips_show_pictures_and_waveforms(qt, media):
    page = _fresh(qt)
    video = page.edits.place(media["h264"], "main")
    page.edits.place(media["mp3"], "audio")
    assert video is not None
    looks = page.canvas.looks
    looks.pictures_of(video.path, video.src_duration)
    looks.peaks_of(media["mp3"])
    qt.wait_for(lambda: video.path in looks.pictures and media["mp3"] in looks.peaks, timeout=60)
    assert len(looks.pictures[video.path]) >= 8
    assert max(looks.peaks[media["mp3"]]) > 0
    item = qt.item("timeline")
    fills = [i for i in qt.items(item) if i.metaObject().className() == "ClipFill"]
    assert len(fills) >= 2  # one per clip, drawn without errors
    qt.pump(0.2)


@pytest.mark.ffmpeg
def test_a_dropped_file_goes_in_the_bin_and_onto_the_track(qt, media):
    page = _fresh(qt)
    assert page.load_file(media["h264"])
    qt.wait_for(lambda: bool(_main(page).clips), 30)
    assert media["h264"] in page.media and page.bin.current == page.media.index(media["h264"])
    page.bin.put("overlay")  # the chosen one, onto the overlay track
    overlay = next(t for t in page.project.tracks if t.kind == "overlay")
    qt.wait_for(lambda: bool(overlay.clips), 30)


def _page_project(qt, media, still):
    page = _fresh(qt)
    page.size_var.set("1280x720")
    assert page.load_file(media["h264"])  # the first file goes onto the main track
    qt.wait_for(lambda: any(c for tr in page.project.tracks for c in tr.clips), 30)
    page.edits.add_to_bin(media["h264_b"])
    page.edits.place(media["h264_b"], "main")
    page.edits.add_to_bin(still)
    pic = page.edits.place(still, "overlay")
    assert pic is not None and pic.kind == "image"
    title = page.edits.add_text()
    assert title is not None
    page.edits.edit_clip(lambda c: setattr(c, "text", "It's 100% {working}"))
    return page


@pytest.mark.ffmpeg
def test_the_page_previews_plays_and_renders(qt, media, tmp_path, still):
    page = _page_project(qt, media, still)
    assert (page.project.width, page.project.height) == (1280, 720)
    page.player.image = None
    page.canvas.set_playhead(1.0)
    qt.wait_for(lambda: page.player.image is not None, 60)
    page.player.play()
    assert page.player.isPlaying
    qt.wait_for(lambda: page.canvas.playhead > 1.3, 30)  # it plays, moving the playhead
    page.player.stop()
    assert not page.player.isPlaying

    out = str(tmp_path / "timeline.mp4")
    page.out_row.set(out)
    page.render()
    assert page.job.busy
    qt.wait_idle(300)
    assert not qt.messages("error"), qt.messages("error")
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(10.0, abs=0.2) and info.has_audio  # 6 s + 4 s
    assert info.require_video().display_size == (1280, 720)


@pytest.mark.ffmpeg
@pytest.mark.parametrize("ext", [".png", ".jpg"])
def test_the_frame_at_the_playhead_is_saved(qt, media, tmp_path, ext):
    page = _fresh(qt)
    page.edits.place(media["h264"], "main")
    page.canvas.set_playhead(1.5)
    out = str(tmp_path / f"frame{ext}")
    qt.choose_file(out)
    page.act("save_frame")
    qt.wait_for(lambda: page.stills.last == out, 60)
    info = ff.probe(out, use_cache=False).require_video()
    assert info.display_size == (page.project.width, page.project.height)  # full size
    assert not qt.messages("error")


def test_hotkeys_and_transport(qt):
    page = qt.open("timeline")
    actions = page.hotkey_actions()
    from core import hotkeys

    ids = {a.id.removeprefix("timeline.") for a in hotkeys.in_scope("timeline")}
    assert ids <= set(actions)  # every key the tool has does something
    assert page.transport() is page
    assert "Ctrl+Z" in page.tip("undo")


@pytest.mark.ffmpeg
def test_the_mouse_on_the_tracks(qt, media):
    """Through the QML: a clip pressed is chosen, dragged it moves."""
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtTest import QTest

    page = _fresh(qt)
    clip = page.edits.place(media["h264"], "main")
    assert clip is not None
    page.canvas.selected = None
    page.canvas.set_zoom(60.0)
    page.edits.refresh()
    qt.pump(0.3)
    item = qt.item("timeline")
    view = next(i for i in qt.items(item) if i.metaObject().className().startswith("TrackView"))
    flick = next(c for c in view.childItems() if c.metaObject().className() == "QQuickFlickable")
    row = page.project.tracks.index(_main(page))
    scroller = item.property("contentItem")
    at = QPointF(1.0 * page.canvas.zoom, row * view.property("trackH") + 20)
    scroller.setProperty("contentY", 0)
    qt.pump(0.1)
    scroller.setProperty("contentY", max(0.0, flick.mapToScene(at).y() - 400))
    qt.pump(0.2)
    p = flick.mapToScene(at).toPoint()
    window = qt.root
    QTest.mousePress(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, p)
    qt.pump(0.05)
    assert page.canvas.selected == clip.id
    assert page.inspector.title == os.path.basename(media["h264"])
    for dx in range(10, 61, 10):
        QTest.mouseMove(window, p + QPointF(dx, 0).toPoint())
        qt.pump(0.02)
    QTest.mouseRelease(
        window,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        p + QPointF(60, 0).toPoint(),
    )
    qt.pump(0.1)
    assert clip.start == pytest.approx(1.0, abs=0.05)
    page.act("undo")
    assert _main(page).clips[0].start == 0.0

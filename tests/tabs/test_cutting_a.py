"""1.4.6 additions to the cutting room (group a), driven through their pages."""

from __future__ import annotations

import pytest


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_crossfader_fades_the_ends_when_asked(ui, media, outdir):
    tab = ui.open("Crossfader")
    assert tab.load_file(media["h264"]) and tab.load_file(media["h264_b"])
    out = str(outdir / "x.mp4")
    argv, _ = tab._prepare(out)
    assert "fade=t=in:st=0" not in argv[argv.index("-filter_complex") + 1]  # off by default
    tab.transition.ends_var.set("1.5")
    argv, _ = tab._prepare(out)
    graph = argv[argv.index("-filter_complex") + 1]
    assert "fade=t=in:st=0:d=1.500" in graph and "afade=t=out" in graph
    tab.transition.ends_var.set("soon")  # not a number: no fade, no error
    argv, _ = tab._prepare(out)
    assert "fade=t=in:st=0" not in argv[argv.index("-filter_complex") + 1]
    tab.transition.ends_var.set("0")  # pages are shared between tests


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_trimmer_shows_keyframes_and_snaps_the_start_to_one(ui, media, outdir):
    tab = ui.open("Quick Trimmer")
    assert tab.load_file(media["h264"])
    ui.wait_idle(60)
    assert tab.timeline.keyframes == pytest.approx([0, 1, 2, 3, 4, 5], abs=0.01)
    ui.pump(0.2)
    assert tab.timeline.canvas.find_withtag("keyframe")  # drawn on the track
    tab.marks.start.set("00:02.400")
    tab.marks.end.set("00:04.000")
    tab._apply_typed_times()
    tab._snap_start()
    assert tab.marks.start.get() == "00:02.000"
    tab._out_var.set(str(outdir / "snapped.mp4"))
    tab._run_trim()
    ui.wait_idle(120)
    assert "before your mark" not in ui.console_text(tab)  # nothing moved behind your back
    ui.assert_media(str(outdir / "snapped.mp4"), video=True, min_duration=1.9, max_duration=2.1)
    tab.export.copy.set(False)  # a frame-exact cut can start anywhere: no ticks
    ui.pump(0.2)
    assert not tab.timeline.canvas.find_withtag("keyframe")
    tab.export.copy.set(True)


@pytest.mark.gui
def test_trimmer_snap_before_keyframes_are_known_says_so(ui):
    tab = ui.open("Quick Trimmer")
    tab.keyframes.times = []  # a video whose keyframes are still being found
    tab._snap_start()
    ui.pump(0.3)  # the log is written on the next turn of the event loop
    assert "keyframes" in ui.console_text(tab).lower()


def _chaptered_video(src: str, folder) -> str:
    """*src* with three chapters: Opening (0-2 s), Middle (2-4 s), End (4-6 s)."""
    from core import ffmpeg as ff

    meta = folder / "chapters.txt"
    meta.write_text(
        ";FFMETADATA1\n"
        + "".join(
            f"[CHAPTER]\nTIMEBASE=1/1000\nSTART={a * 1000}\nEND={b * 1000}\ntitle={name}\n"
            for a, b, name in ((0, 2, "Opening"), (2, 4, "Middle"), (4, 6, "End"))
        )
    )
    out = str(folder / "chaptered.mp4")
    ff.check(
        [
            ff.ffmpeg_path(),
            "-y",
            "-i",
            src,
            "-i",
            str(meta),
            "-map",
            "0",
            "-map_chapters",
            "1",
            "-c",
            "copy",
            out,
        ]
    )
    return out


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_splitter_makes_a_clip_per_chapter(ui, media, tmp_path):
    import os

    from core import ffmpeg as ff

    src = _chaptered_video(media["h264"], tmp_path)
    tab = ui.open("Manual Multi-Splitter")
    tab.load_file(src)
    ui.wait_idle(60)
    tab.fill_bar.fill_chapters()
    assert [r.suffix.get() for r in tab.split_rows] == ["_01 Opening", "_02 Middle", "_03 End"]
    tab.copy_mode.set(False)
    tab._render_all()
    ui.wait_idle(180)
    base = os.path.splitext(src)[0]
    for i, name in enumerate(("Opening", "Middle", "End"), start=1):
        part = f"{base}_0{i} {name}.mp4"
        assert ff.probe(part, use_cache=False).duration == pytest.approx(2.0, abs=0.1)
    tab.copy_mode.set(True)


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_splitter_fills_from_a_copied_list_and_says_when_it_cannot(ui, media):
    tab = ui.open("Manual Multi-Splitter")
    tab.load_file(media["h264"])
    ui.wait_idle(60)
    tab.clipboard_clear()
    tab.clipboard_append("0:00 Intro\n0:01.5 - The bit in the middle\n0:04 Outro\n")
    tab.fill_bar.fill_clipboard()
    rows = [(r.start.get(), r.end.get(), r.suffix.get()) for r in tab.split_rows]
    assert rows == [
        ("00:00:00.000", "00:00:01.500", "_01 Intro"),
        ("00:00:01.500", "00:00:04.000", "_02 The bit in the middle"),
        ("00:00:04.000", "00:00:06.000", "_03 Outro"),
    ]
    tab.clipboard_clear()
    tab.clipboard_append("nothing useful here")
    tab.fill_bar.fill_clipboard()
    assert len(ui.dialogs.warnings()) == 1 and len(tab.split_rows) == 3  # said so; list stays
    tab.fill_bar.fill_chapters()  # a video without chapters says so too
    assert len(ui.dialogs.warnings()) == 2 and len(tab.split_rows) == 3


def _span(seg):
    from core import ffmpeg as ff

    return ff.parse_time(seg.start.get()), ff.parse_time(seg.end.get())


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_splicer_takes_the_next_part_of_a_clip_and_shows_the_total(ui, media, outdir):
    tab = ui.open("The Splicer")
    for _ in range(len(tab.segments)):
        tab._remove_last()
    assert tab.load_file(media["h264"])
    tab.segments[0].end.set("00:02")  # any time format; the row's length follows
    assert tab.segments[0].dur_lbl.cget("text") == "2.00s"
    tab._duplicate()  # the same clip again, from where the first part ends
    assert [s.path for s in tab.segments] == [media["h264"]] * 2
    assert _span(tab.segments[1]) == (2.0, 6.0)
    tab.segments[1].start.set("3")
    tab.segments[1].end.set("4.5")
    total = tab.total_lbl.cget("text")
    assert "2 segments" in total and "00:03.500" in total
    tab._select_row(0)
    tab._duplicate()  # a new part goes straight after the one it follows
    assert len(tab.segments) == 3 and _span(tab.segments[1]) == (2.0, 6.0)
    tab._remove_selected()
    assert [_span(s) for s in tab.segments] == [(0.0, 2.0), (3.0, 4.5)]
    out = str(outdir / "parts.mp4")
    tab.out_var.set(out)
    tab._render()
    ui.wait_idle(180)
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    ui.assert_media(out, video=True, audio=True, min_duration=3.4, max_duration=3.65)


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_batch_joiner_evens_out_the_volume_even_when_set_to_copy(ui, media, outdir):
    tab = ui.open("Batch Joiner")
    tab._clear()
    tab.file_paths[:] = [media["h264"], media["h264_b"]]  # could be joined losslessly...
    tab.reencode_var.set(False)
    tab.level_var.set(True)  # ...but evening out the volume re-encodes
    out = str(outdir / "level.mp4")
    tab.out_var.set(out)
    tab._render()
    ui.wait_idle(180)
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    assert "re-encod" in ui.console_text(tab).lower()
    ui.assert_media(out, video=True, audio=True, min_duration=9.8, max_duration=10.2)
    tab.level_var.set(False)


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_rotate_flip_turns_several_files_at_once(ui, media, tmp_path):
    import shutil

    from core import ffmpeg as ff

    phone = str(tmp_path / "phone.mp4")
    web = str(tmp_path / "web.webm")
    shutil.copyfile(media["h264"], phone)
    shutil.copyfile(media["vp9"], web)
    tab = ui.open("Rotate & Flip")
    tab.rot_var.set(90)
    tab.lossless_var.set(True)
    tab._render_many([phone, web])
    ui.wait_idle(180)
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    flagged = ff.probe(str(tmp_path / "phone_rotated.mp4"), use_cache=False).require_video()
    assert flagged.display_size == (720, 1280) and flagged.codec == "h264"  # copied, flag set
    turned = ff.probe(str(tmp_path / "web_rotated.mp4"), use_cache=False).require_video()
    src = ff.probe(web).require_video()
    assert turned.display_size == (src.height, src.width)  # the pixels themselves turned
    assert "2 of 2" in ui.console_text(tab)


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_rotate_flip_as_a_builder_step_turns_only_its_own_video(ui, media):
    from tests.tabs.test_builder import _builder, add_step

    tab = _builder(ui, media)

    def turn(page):
        assert not page.btn_many.winfo_ismapped()  # went with the hidden source row
        page.rot_var.set(180)

    step = add_step(ui, tab, "rotate_flip", turn)
    assert step.cmds and len(step.cmds) == 1


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_side_by_side_starts_each_clip_where_asked(ui, media, outdir):
    tab = ui.open("Side-by-Side")
    tab.rows[0].var.set(media["h264"])
    tab.rows[1].var.set(media["h264_b"])
    tab.starts[0].var.set("00:02.5")
    clips = tab._clips("side")
    assert [c.start for c in clips] == [2.5, 0.0]
    tab.starts[1].var.set("9")  # past the end of a 4 s clip
    assert tab._clips("side") is None and ui.dialogs.warnings()
    tab.starts[1].var.set("soon")
    assert tab._clips("side") is None and len(ui.dialogs.warnings()) == 2
    tab.starts[1].var.set("0")
    out = str(outdir / "sbs.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(180)
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    ui.assert_media(out, video=True, audio=True, min_duration=3.4, max_duration=3.6)
    tab.starts[0].var.set("0")


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_beat_sync_cuts_to_part_of_the_song_and_fades_it_out(ui, media, outdir, tmp_path):
    from core import ffmpeg as ff

    song = str(tmp_path / "song.m4a")
    ff.check(
        [
            ff.ffmpeg_path(),
            "-y",
            "-f",
            "lavfi",
            "-i",
            "aevalsrc='0.8*sin(2*PI*55*t)*exp(-25*mod(t,0.5))':s=44100:d=16",
            "-c:a",
            "aac",
            song,
        ]
    )
    tab = ui.open("Beat Sync Cutter")
    tab._clear()
    tab.src_var.set(song)
    ui.wait_for(lambda: len(tab.beats) > 20, 60)
    for key in ("h264", "h264_b"):
        assert tab.load_file(media[key])
    tab.song_part.set(20.0, None)  # past the end of the song
    tab._render()
    assert ui.dialogs.warnings()
    tab.song_part.set(4.0, 10.0)
    ui.pump(0.2)
    assert len(tab.canvas.find_withtag("unused")) == 2  # before and after, dimmed
    tab.fade_var.set(True)
    out = str(outdir / "part.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(300)
    tab.song_part.set(0.0, None)
    tab.fade_var.set(False)
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(6.0, abs=0.1) and info.has_audio
    from tests.test_cutting_a import _mean_db

    assert _mean_db(out, 5.8, 0.15) < _mean_db(out, 1.0, 2.0) - 15  # faded out

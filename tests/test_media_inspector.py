"""Media Inspector + FramePreview/EncoderPanel widgets, driven headlessly."""

import pytest


def _pump(root, seconds):
    root.after(int(seconds * 1000), root.quit)
    root.mainloop()


@pytest.fixture
def tkroot():
    from tests.gui_harness import ensure_display

    ensure_display()
    import tkinter as tk

    from core import ui

    root = tk.Tk()
    with ui.hosted_by(root, poll_ms=5):
        yield root
    root.destroy()


def _wait(root, ready, seconds: float = 10.0) -> None:
    """Pump the event loop until *ready()* (the probe answers in the background)."""
    import time

    deadline = time.monotonic() + seconds
    while not ready():
        assert time.monotonic() < deadline, "timed out waiting for the page"
        _pump(root, 0.05)


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_inspector_shows_streams_and_preview(tkroot, media):
    from tabs.transcoder.media_inspector import MediaInspectorTab

    tab = MediaInspectorTab(tkroot)
    tab.pack(fill="both", expand=True)
    assert tab.load_file(media["hevc10"])
    _wait(tkroot, lambda: tab.info is not None)
    rows = [tab.tree.item(i, "values") for i in tab.tree.get_children()]
    assert any(r[1] == "video" and "hevc" in r[2] for r in rows)
    assert any(r[1] == "audio" and "opus" in r[2] for r in rows)
    assert "10-bit" in tab.summary_lbl.cget("text")
    for _ in range(40):
        _pump(tkroot, 0.1)
        if tab.preview._photo is not None:
            break
    assert tab.preview._photo is not None, "frame preview never rendered"
    report = tab.report_text()
    assert "hevc" in report and "Streams" in report


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_inspector_diagnostics(tkroot, media, tmp_path):
    from core import ffmpeg as ff
    from core.media_notes import diagnose
    from tabs.transcoder.media_inspector import MediaInspectorTab

    notes = dict((m, lvl) for lvl, m in diagnose(ff.probe(media["vertical_noaudio"])))
    assert any("No audio" in m for m in notes)
    tab = MediaInspectorTab(tkroot)
    junk = tmp_path / "junk.mp4"
    junk.write_bytes(b"nope" * 50)
    tab.load_file(str(junk))
    _wait(tkroot, lambda: "Not a readable" in tab.summary_lbl.cget("text"))
    assert tab.info is None
    assert tab.load_file(media["mp3"])  # audio-only: no crash, no picture
    _wait(tkroot, lambda: tab.info is not None)
    _pump(tkroot, 0.3)


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_frame_preview_coalesces_requests(tkroot, media):
    from tabs.widgets import FramePreview

    fp = FramePreview(tkroot, width=320, height=180)
    fp.pack()
    fp.load(media["h264"], duration=6.0, at=0.0)
    for i in range(30):  # simulate a fast scrub
        fp.show(i * 0.2)
    for _ in range(60):
        _pump(tkroot, 0.1)
        if fp._shown_t is not None and fp._shown_t > 5.0 and not fp._busy:
            break
    assert fp._shown_t is not None and fp._shown_t > 5.0, fp._shown_t


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_encoder_panel_builds_working_args(tkroot, outdir):
    from core import ffmpeg as ff
    from tabs.widgets import EncoderPanel

    panel = EncoderPanel(tkroot)
    panel.pack()
    _pump(tkroot, 0.5)
    panel.set_codec("hevc")
    ve = panel.video_encode("mp4")
    assert ve.codec == "hevc" and "-c:v" in ve.args
    out = str(outdir / "p.mp4")
    res = ff.run(
        [
            ff.ffmpeg_path(),
            "-y",
            *ve.pre_input,
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=640x360:rate=30",
            "-t",
            "1",
            *ve.vf_args(),
            *ve.args,
            out,
        ]
    )
    assert res.ok, res.error_summary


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


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_inspector_checks_for_damage(tkroot, media, tmp_path):
    from tabs.transcoder.media_inspector import MediaInspectorTab

    tab = MediaInspectorTab(tkroot)
    tab.pack(fill="both", expand=True)
    for path, level in ((media["h264"], "ok"), (_damaged_copy(media["h264"], tmp_path), "warn")):
        tab.load_file(path)
        _wait(tkroot, lambda: tab.info is not None)
        tab.check_damage()
        _wait(tkroot, lambda: tab.check_report is not None, 60)
        notes, report = tab.notes.get("1.0", "end"), tab.check_report
        assert report is not None
        if level == "ok":
            assert report.count == 0 and "No damage found" in notes
        else:
            assert report.count > 0 and "decoding error" in notes
        assert tab.check_btn.cget("text") == "Check for damage"

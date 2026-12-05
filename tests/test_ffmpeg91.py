"""FFmpeg 9.1 (pinned for 1.4.6): the Framerate Interpolator's optical flow on the
graphics card (fruc_vulkan, NVIDIA RTX) - its filter, its device, and a real
render where the card can do it."""

from fractions import Fraction

import pytest

from core import capabilities
from core import ffmpeg as ff
from core.ops import scaler


def test_the_optical_flow_chain():
    chain = scaler.frame_rate_chain(scaler.OPTICAL, Fraction(60), Fraction(1))
    assert "fruc_vulkan=fps=60/1" in chain
    assert chain.startswith("format=nv12,hwupload,") and chain.endswith("format=yuv420p")
    slow = scaler.frame_rate_chain(scaler.OPTICAL, Fraction(30), Fraction(4))
    assert "fruc_vulkan=fps=120/1" in slow and "setpts=4.000000*PTS" in slow
    assert scaler.OPTICAL_DEVICE[0] == "-init_hw_device"


def test_the_bundled_ffmpeg_is_9_1_with_its_new_filters():
    from core import proc

    out = proc.run([ff.ffmpeg_path(), "-hide_banner", "-version"], timeout=20).stdout
    assert "version n9.1" in out
    assert {"fruc_vulkan", "gainmap", "latticepal"} <= set(capabilities.get("filters"))


@pytest.mark.ffmpeg
def test_optical_flow_doubles_the_frame_rate(tmp_path):
    if not capabilities.get("optical_flow"):
        pytest.skip("no graphics card with optical flow here")
    src = tmp_path / "in.mp4"
    out = tmp_path / "out.mp4"
    ff.run([ff.ffmpeg_path(), "-y", "-v", "error", "-f", "lavfi", "-i",
            "testsrc2=s=640x360:r=30:d=2", "-c:v", "libx264", str(src)], timeout=60)  # fmt: skip
    cmd = [ff.ffmpeg_path(), "-y", "-v", "error", *scaler.OPTICAL_DEVICE, "-i", str(src),
           "-vf", scaler.fps_filter(scaler.OPTICAL, Fraction(60)), "-c:v", "libx264", str(out)]  # fmt: skip
    assert ff.run(cmd, timeout=120).returncode == 0
    v = ff.probe(str(out), use_cache=False).require_video()
    assert round(v.fps) == 60
    assert ff.probe(str(out), use_cache=False).duration == pytest.approx(2.0, abs=0.1)


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_the_page_offers_and_uses_optical_flow(ui, media, outdir):
    from tabs.transcoder.scaler import FPS_METHODS

    if not capabilities.get("optical_flow"):
        pytest.skip("no graphics card with optical flow here")
    ui.reset()
    tab = ui.open("Framerate Interpolator")
    ui.wait_for(lambda: FPS_METHODS["optical"] in tab._method_box.cget("values"), 30)
    tab.load_file(media["h264"])
    ui.pump(0.3)
    tab.fps_var.set("60")
    tab.method_var.set(FPS_METHODS["optical"])
    tab.slowmo_var.set(False)
    out = str(outdir / "optical.mp4")
    tab.out_row.set(out)
    tab.btn_render.invoke()
    ui.wait_idle(240)
    assert not ui.dialogs.errors(), ui.dialogs.log
    assert round(ff.probe(out, use_cache=False).require_video().fps) == 60


def test_aac_gets_the_steady_rate_control(monkeypatch):
    from core import capabilities as caps

    monkeypatch.setattr(caps, "get", lambda name: name == "aac_rc")
    ffm = ff.ffmpeg_path()
    argv = [ffm, "-i", "a.wav", "-c:a", "aac", "-b:a", "192k", "out.m4a"]
    assert ff.steady_aac(argv) == [*argv[:5], "-aac_rc", "abr", *argv[5:]]
    two = [
        ffm,
        "-i",
        "a",
        "-map",
        "0:a:0",
        "-c:a:0",
        "aac",
        "-map",
        "0:a:1",
        "-c:a:1",
        "aac",
        "o.mkv",
    ]
    assert ff.steady_aac(two).count("-aac_rc") == 2
    assert ff.steady_aac([ffm, "-i", "a", "-c:a", "libopus", "o.webm"]).count("-aac_rc") == 0
    monkeypatch.setattr(caps, "get", lambda name: False)  # an FFmpeg without the option
    assert ff.steady_aac(argv) == argv


@pytest.mark.ffmpeg
def test_a_beep_in_silence_encodes_to_aac(tmp_path):
    """FFmpeg 9.1's default AAC rate control loops for ever on this; the app's doesn't."""
    from core import proc

    out = tmp_path / "beep.m4a"
    beep = "aevalsrc='0.5*sin(2*PI*1000*t)*between(t\\,1\\,1.15)':s=48000:d=3"
    cmd = [ff.ffmpeg_path(), "-y", "-v", "error", "-f", "lavfi", "-i", beep,
           "-c:a", "aac", "-b:a", "192k", str(out)]  # fmt: skip
    assert proc.run(cmd, timeout=30).ok
    assert ff.probe(str(out), use_cache=False).duration == pytest.approx(3.0, abs=0.1)

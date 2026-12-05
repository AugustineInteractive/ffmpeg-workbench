"""Audio tools, part 1 - what 1.4.6 added: sped-up pauses (Silence Remover)."""

import subprocess

import pytest

from core import ffmpeg as ff
from core.ops import silence as sil

# ── Silence Remover: the pauses sped up instead of cut ──────────────────────


def test_speed_segments_cover_the_whole_file():
    segs = sil.speed_segments([(0.0, 2.0), (5.0, 8.0)], 10.0, 4.0)
    assert segs == [(0.0, 2.0, 1.0), (2.0, 5.0, 4.0), (5.0, 8.0, 1.0), (8.0, 10.0, 4.0)]
    assert sil.output_length(segs) == pytest.approx(2 + 3 / 4 + 3 + 2 / 4)


def test_speed_segments_keep_a_tiny_pause_at_normal_speed():
    """A pause that would last under 0.1 s sped up is joined to its neighbours."""
    segs = sil.speed_segments([(0.0, 2.0), (2.2, 4.0)], 6.0, 8.0)
    assert segs == [(0.0, 4.0, 1.0), (4.0, 6.0, 8.0)]


def test_speed_graph_plays_pauses_faster_at_the_same_frame_rate():
    g = sil.speed_graph([(0.0, 2.0, 1.0), (2.0, 5.0, 4.0)], True, 30.0)
    assert "[vs1]trim=start=2.0000:end=5.0000,setpts=(PTS-STARTPTS)/4,fps=30[v1]" in g
    assert "[as1]atrim=start=2.0000:end=5.0000,asetpts=PTS-STARTPTS,atempo=4[a1]" in g
    assert "[vs0]trim=start=0.0000:end=2.0000,setpts=PTS-STARTPTS[v0]" in g
    assert g.endswith("concat=n=2:v=1:a=1[v][a]")
    assert "[v" not in sil.speed_graph([(0.0, 2.0, 1.0), (2.0, 5.0, 4.0)], False)


def test_pauses_graph_cuts_by_default():
    zones = [(0.0, 2.0), (5.0, 8.0)]
    graph, length = sil.pauses_graph(zones, 10.0, sil.Pauses.CUT, True, 30.0)
    assert graph == sil.cut_graph(zones, True, True) and length == pytest.approx(5.0)
    graph, length = sil.pauses_graph(zones, 10.0, sil.Pauses.X2, False)
    assert "atempo=2" in graph and length == pytest.approx(5.0 + 5.0 / 2)
    assert sil.Pauses.CUT.speed is None and sil.Pauses.X8.speed == 8.0


# ── The pages ────────────────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def ui():
    from tests.gui_harness import Harness

    return Harness.instance()


def _ok(ui):
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    assert not ui.dialogs.warnings(), ui.dialogs.warnings()


def _src(ui, tab, path):
    tab.src_var.set(path)
    ui.pump(0.6)


@pytest.fixture(scope="module")
def talk(media, tmp_path_factory):
    """6 s of picture with sound, silent from 2 s to 4 s."""
    out = str(tmp_path_factory.mktemp("talk") / "talk.mp4")
    cmd = [ff.ffmpeg_path(), "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=30"]
    cmd += ["-i", media["wav_silence"], "-t", "6", "-c:v", "libx264", "-pix_fmt", "yuv420p"]
    subprocess.run([*cmd, "-c:a", "aac", "-shortest", out], check=True, capture_output=True)
    return out


@pytest.mark.gui
@pytest.mark.ffmpeg
def test_silence_remover_speeds_up_the_pauses(ui, talk, outdir):
    """Sped up 4x, the pause stays in, a quarter as long: picture and sound
    keep the same length and the frame rate stays 30."""
    ui.reset()
    tab = ui.open("Silence Remover")
    _src(ui, tab, talk)
    tab.pauses.value = sil.Pauses.X4
    out = str(outdir / "sped.mp4")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(120)
    _ok(ui)
    info = ff.probe(out, use_cache=False)
    # kept: 0-2.15 and 3.85-6 (0.15 s around speech); the 1.7 s between, 4x faster
    assert info.duration == pytest.approx(2.15 + 2.15 + 1.7 / 4, abs=0.12)
    assert info.require_video().fps == pytest.approx(30, abs=0.5)
    assert info.require_audio().duration == pytest.approx(info.require_video().duration, abs=0.1)

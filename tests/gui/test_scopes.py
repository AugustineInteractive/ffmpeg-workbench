"""Video Scopes on the Qt window: the scope beside the picture, the whole-video
check, snapshots and scope videos."""

from __future__ import annotations

import subprocess

import pytest

from core import ffmpeg as ff
from core.ops import scopes as sc
from gui.pages.visuals.scopes import page as scopes

pytestmark = [pytest.mark.qt]


def test_the_page_shows_its_settings(qt):
    page = qt.open("scopes")
    texts = qt.texts("scopes")
    assert "Vectorscope" in texts and "False colour (exposure)" in texts
    assert page.helpFor("parade").startswith("Red, green and blue")


def test_checking_nothing_says_so(qt):
    page = qt.open("scopes")
    page.src_row.set("")
    page.check.toggle()
    assert qt.messages("warning") and not page.check.running


@pytest.mark.ffmpeg
def test_the_scope_follows_the_choice_and_the_view(qt, media):
    page = qt.open("scopes")
    page.load_file(media["h264"])
    page.scope_var.set("vectorscope")
    view = page.scope_view
    qt.wait_for(lambda: "vectorscope" in view._vf, 5)
    view.setViewSize(600, 400)
    assert view._vf.endswith("scale=400:400:flags=area,setsar=1")
    qt.wait_for(lambda: view.current_image() is not None, 30)
    page.scope_var.set("waveform")


@pytest.mark.ffmpeg
def test_scopes_check_the_whole_video_and_jump_to_a_problem(qt, tmp_path):
    src = str(tmp_path / "dark_middle.mp4")
    size = "size=320x180:rate=25:duration=2"
    graph = (
        f"testsrc2={size}[a];color=c=0x101010:{size}[b];testsrc2={size}[c];"
        "[a][b][c]concat=n=3:v=1:a=0[v]"
    )
    subprocess.run(
        [ff.ffmpeg_path(), "-v", "error", "-filter_complex", graph, "-map", "[v]", src],
        check=True,
        timeout=120,
    )
    page = qt.open("scopes")
    page.src_row.set(src)
    page.src_row.flush()
    page.check.toggle()
    assert page.check.running
    qt.wait_for(lambda: not page.check.running, 120)
    assert not qt.messages("error")
    assert [(f.issue, round(f.start)) for f in page.check.findings] == [(sc.Issue.DARK, 2)]
    assert len(page.check.rows) == 1
    page.check.pick(0)
    assert float(page.pos_var.get()) == pytest.approx(2.0, abs=0.01)  # the scopes went there


@pytest.mark.ffmpeg
def test_a_snapshot_is_saved(qt, media, tmp_path):
    page = qt.open("scopes")
    page.src_row.set(media["h264"])
    out = tmp_path / "snap.png"
    qt.choose_file(str(out))
    page.snapshot()
    qt.wait_idle()
    assert out.is_file() and "Snapshot saved" in page.log.text


@pytest.mark.ffmpeg
@pytest.mark.parametrize("layout", ["side", "grid"])
def test_scope_video(qt, media, tmp_path, layout):
    page = qt.open("scopes")
    page.src_row.set(media["vertical_noaudio"])
    page.scope_var.set("vectorscope")
    page.layout_var.set(scopes.LAYOUTS[layout])
    out = str(tmp_path / f"scope_{layout}.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    assert not qt.messages("error")
    info = ff.probe(out, use_cache=False)
    v = info.require_video()
    assert not info.has_audio and info.duration > 1.5
    assert v.width % 2 == 0 and v.height % 2 == 0
    page.scope_var.set("waveform")
    page.layout_var.set(scopes.LAYOUTS["side"])

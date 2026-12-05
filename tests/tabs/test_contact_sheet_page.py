"""The Contact Sheet page: the live preview, stepping through sets, saving."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from core.ops import contact_sheet as cs
from tabs.social import contact_sheet as page

pytestmark = [pytest.mark.gui, pytest.mark.ffmpeg]


def _no_errors(ui):
    assert not ui.dialogs.errors(), ui.dialogs.errors()
    assert not ui.dialogs.warnings(), ui.dialogs.warnings()


def _preview_shown(ui, tab):
    """Wait for the newest preview to be on screen; its file."""
    ui.wait_for(
        lambda: tab._after is None and (tab.preview.path or "").endswith(f"sheet{tab._gen}.png"), 90
    )
    return tab.preview.path


def _open(ui, src):
    ui.reset()
    tab = ui.open("Contact Sheet")
    tab.src_row.set(src)
    return tab


def test_the_sheet_appears_and_other_sets_can_be_seen(ui, media):
    tab = _open(ui, media["h264"])
    first = _preview_shown(ui, tab)
    assert "20 frames" in tab.status_lbl.cget("text")
    assert str(tab.btn_prev.cget("state")) == "disabled"

    tab.btn_next.invoke()
    second = _preview_shown(ui, tab)
    assert second != first
    assert tab.set_lbl.cget("text") == "Set 2"
    assert str(tab.btn_prev.cget("state")) == "normal"

    tab.btn_prev.invoke()
    _preview_shown(ui, tab)
    assert tab.set_lbl.cget("text") == "Set 1"

    tab._grid(3, 3)
    _preview_shown(ui, tab)
    assert "9 frames" in tab.status_lbl.cget("text")
    _no_errors(ui)


def test_a_wrong_number_is_explained_not_rendered(ui, media):
    tab = _open(ui, media["h264"])
    _preview_shown(ui, tab)
    tab.cols_var.set("0")
    ui.wait_for(lambda: tab._after is None and "Columns" in tab.status_lbl.cget("text"), 10)
    tab._render()
    assert ui.dialogs.warnings()


@pytest.mark.parametrize(
    ("picture", "sampling"),
    [(page.Picture.PNG, cs.Sampling.EVEN), (page.Picture.JPG, cs.Sampling.SCENES)],
)
def test_saving_makes_the_full_size_sheet(ui, media, outdir, picture, sampling):
    tab = _open(ui, media["h264"])
    tab.sampling.value = sampling
    tab._sampling_changed()
    tab.picture.value = picture
    tab._grid(3, 2)
    tab.text.numbers_var.set(True)
    _preview_shown(ui, tab)
    out = str(outdir / f"sheet.{picture.value}")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    _no_errors(ui)
    layout, labels, picking = tab._settings()
    expected = cs.plan(ff.probe(media["h264"]), layout, labels, picking).geo
    made = ff.probe(out, use_cache=False).require_video()
    assert (made.width, made.height) == (expected.width, expected.height)


def test_skip_dark_frames_shows_a_picture_not_the_black_gap(ui, tmp_path, outdir):
    from core import proc

    src = str(tmp_path / "black_gap.mp4")
    graph = (
        "testsrc2=s=320x180:d=2.5[a];color=black:s=320x180:d=1.5[b];"
        "testsrc2=s=320x180:d=2.5[c];[a][b][c]concat=n=3"
    )
    head = [ff.ffmpeg_path(), "-hide_banner", "-y", "-f", "lavfi", "-i", graph]
    assert proc.run([*head, "-pix_fmt", "yuv420p", src], timeout=60).ok

    def tile_darkness(sheet: str) -> float:
        layout, labels, picking = tab._settings()
        geo = cs.plan(ff.probe(src), layout, labels, picking).geo
        x, y = geo.cell(layout, 0)
        crop = f"crop={geo.tile_w}:{geo.tile_h}:{x}:{y},blackframe=amount=0"
        cmd = [ff.ffmpeg_path(), "-hide_banner", "-i", sheet, "-vf", crop, "-f", "null", "-"]
        dark = cs.parse_dark(proc.run(cmd, timeout=60, merge_stderr=True).stdout.splitlines())
        assert dark is not None
        return dark

    tab = _open(ui, src)
    tab.sampling.value = cs.Sampling.EVEN
    tab._sampling_changed()
    tab.picture.value = page.Picture.PNG
    tab._grid(1, 1)
    assert tile_darkness(_preview_shown(ui, tab)) > cs.DARK  # the middle is black

    tab.skip_dark_var.set(True)
    assert tile_darkness(_preview_shown(ui, tab)) < cs.DARK
    out = str(outdir / "sheet.png")
    tab.out_row.set(out)
    tab._render()
    ui.wait_idle(240)
    _no_errors(ui)
    assert tile_darkness(tab.out_row.path) < cs.DARK

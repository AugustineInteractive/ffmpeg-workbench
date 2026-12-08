"""LUT Applicator on the Qt window: built-in looks, LUT files, a first conversion."""

from __future__ import annotations

import shutil

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def _probe(path: str) -> ff.MediaInfo:
    return ff.probe(path, use_cache=False)


def test_the_page_shows_its_settings(qt):
    qt.open("lut")
    texts = qt.texts("lut")
    assert "LUT Applicator" in texts
    assert "Teal & orange" in qt.shell.page("lut").lookChoices
    assert any(t.startswith("Optional: a technical LUT") for t in texts)


def test_no_lut_chosen_says_so(qt, media):
    page = qt.open("lut")
    page.look_var.set(page.lookChoices[0])
    page.lut_row.set("")
    page.src_row.set(media["h264"])
    page.render()
    assert qt.messages("warning") == ["Select a LUT file."]


def test_surprise_picks_a_built_in_look(qt):
    page = qt.open("lut")
    page.look_var.set(page.lookChoices[0])
    page.surprise()
    assert page.look_var.get() in page.lookChoices[1:]


@pytest.mark.ffmpeg
@pytest.mark.parametrize("which", ["builtin", "weird_path", "hald"])
def test_lut_render(qt, media, tmp_path, which):
    page = qt.open("lut")
    page.first_row.set("")
    page.src_row.set(media["nasty"])
    if which == "builtin":
        page.look_var.set("Teal & orange")
        page.intensity_var.set(0.6)
    else:
        folder = tmp_path / "it's, a [dir]"
        folder.mkdir()
        if which == "weird_path":
            path = folder / "wa'rm, x.cube"
            shutil.copyfile(media["cube"], path)
        else:
            path = folder / "hald.png"
            ff.check(
                [ff.ffmpeg_path(), "-y", "-f", "lavfi", "-i", "haldclutsrc=8",
                 "-vf", "hue=h=40", "-frames:v", "1", str(path)]
            )  # fmt: skip
        page.look_var.set(page.lookChoices[0])
        page.lut_row.set(str(path))
    out = str(tmp_path / f"lut_{which}.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    assert not qt.messages("error") and not qt.messages("warning")
    info = _probe(out)
    assert info.has_video and info.has_audio and info.duration > 3.5


@pytest.mark.ffmpeg
def test_lut_converts_first_then_adds_the_look(qt, media, tmp_path):
    page = qt.open("lut")
    page.src_row.set(media["h264"])
    page.look_var.set("Warm film")
    page.first_row.set(str(tmp_path / "missing.cube"))
    page.out_row.set(str(tmp_path / "never.mp4"))
    page.render()
    assert qt.messages("warning")  # a first LUT that isn't there is said, not skipped
    qt.reset()
    page.first_row.set(media["cube"])
    page.intensity_var.set(0.7)
    assert page.chain().startswith("[in]lut3d=")  # the conversion comes first
    out = str(tmp_path / "converted_then_warm.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    assert not qt.messages("error") and not qt.messages("warning")
    info = _probe(out)
    assert info.has_video and info.has_audio and info.duration > 3.5
    page.first_row.set("")


@pytest.mark.ffmpeg
def test_the_after_side_shows_the_look(qt, media):
    page = qt.open("lut")
    page.first_row.set("")
    page.look_var.set("Sepia")
    page.load_file(media["h264"])
    after = page.compare.view_after
    qt.wait_for(lambda: "lut3d" in after._vf, 10)
    qt.wait_for(lambda: after.current_image() is not None, 30)

"""Contact Sheet on the Qt window: the live preview, other sets, saving."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from core.ops import contact_sheet as cs

pytestmark = [pytest.mark.qt]


def _shown(qt, page):
    """Wait for the newest preview to be on show; its file."""
    qt.wait_for(
        lambda: page._after is None and page.sheet_path.endswith(f"sheet{page._gen}.png"), 90
    )
    return page.sheet_path


def _open(qt, src):
    from gui.pages.social.contact_sheet import page as mod

    page = qt.open("contact_sheet")
    page.load_file(src)
    return page, mod


def test_the_page_shows_its_settings(qt):
    qt.open("contact_sheet")
    texts = qt.texts("contact_sheet")
    assert "Contact Sheet" in texts
    assert "Skipping leaves out opening titles and end credits." in texts


def test_only_a_video_is_taken(qt, media):
    page = qt.open("contact_sheet")
    assert not page.load_file(media["mp3"])


@pytest.mark.ffmpeg
def test_the_sheet_appears_and_other_sets_can_be_seen(qt, media):
    page, _mod = _open(qt, media["h264"])
    first = _shown(qt, page)
    assert "20 frames" in page.status and page.setNumber == 1
    page.step(1)
    second = _shown(qt, page)
    assert second != first and page.setNumber == 2
    page.step(-1)
    _shown(qt, page)
    assert page.setNumber == 1
    page.grid(3, 3)
    _shown(qt, page)
    assert "9 frames" in page.status
    page.grid(4, 5)


@pytest.mark.ffmpeg
def test_a_wrong_number_is_explained_not_rendered(qt, media):
    page, _mod = _open(qt, media["h264"])
    _shown(qt, page)
    page.cols_var.set("0")
    qt.wait_for(lambda: page._after is None and "Columns" in page.status, 10)
    assert page.statusBad
    page.render()
    page.cols_var.set("4")
    assert qt.messages("warning")


@pytest.mark.ffmpeg
@pytest.mark.parametrize(("picture", "scenes"), [("png", False), ("jpg", True)])
def test_saving_makes_the_full_size_sheet(qt, media, tmp_path, picture, scenes):
    page, mod = _open(qt, media["h264"])
    page.sampling.value = cs.Sampling.SCENES if scenes else cs.Sampling.EVEN
    page.picture.value = mod.Picture(picture)
    page.grid(3, 2)
    page.text.numbers_var.set(True)
    _shown(qt, page)
    out = tmp_path / f"sheet.{picture}"
    page.out_row.set(str(out))
    page.render()
    qt.wait_idle()
    layout, labels, picking = page._settings()
    page.sampling.value = cs.Sampling.EVEN
    page.picture.value = mod.Picture.PNG
    page.text.numbers_var.set(False)
    page.grid(4, 5)
    assert not qt.messages("error") and not qt.messages("warning")
    expected = cs.plan(ff.probe(media["h264"]), layout, labels, picking).geo
    made = ff.probe(str(out), use_cache=False).require_video()
    assert (made.width, made.height) == (expected.width, expected.height)

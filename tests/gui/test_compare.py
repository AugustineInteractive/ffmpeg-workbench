"""Compare & Quality on the Qt window: how much an encode lost."""

from __future__ import annotations

import json
import os

import pytest

from core import ffmpeg as ff
from tests.engine.test_compare import copies  # noqa: F401 - the fixture

pytestmark = [pytest.mark.qt]


def _both(qt, media, copy):
    page = qt.open("compare")
    page.ref_row.set("")
    page.dist_row.set("")
    page.load_file(media["h264"])  # dropped files: original first...
    page.load_file(copy)  # ...then the copy
    return page


def test_the_page_shows_its_settings(qt):
    qt.open("compare")
    texts = qt.texts("compare")
    assert "Compare & Quality" in texts and "MEASURE QUALITY" in texts
    assert "VMAF - what viewers notice" in texts


def test_nothing_chosen_says_so(qt):
    page = qt.open("compare")
    page.ref_row.set("")
    page.dist_row.set("")
    page.render()
    page.save_picture("side")
    assert len(qt.messages("warning")) == 2


@pytest.mark.ffmpeg
def test_a_bad_copy_is_measured(qt, media, copies, tmp_path):  # noqa: F811
    page = _both(qt, media, copies["bad"])
    assert page.ref_row.path == media["h264"] and page.dist_row.path == copies["bad"]
    assert "of the original's size" in page.about
    page.render()
    qt.wait_idle()
    assert not qt.messages("error") and not qt.messages("info")  # results show in the page
    assert page.result is not None
    vmaf = next(c for c in page.cards if c["name"] == "VMAF")
    assert float(vmaf["big"]) < 90
    assert "VMAF" in page.verdict and page.verdictTone in ("warn", "bad")
    assert len(page.worst) > 1 and len(page.graph["times"]) > 1
    out = str(tmp_path / "scores.csv")
    qt.choose_file(out)
    page.export()
    assert open(out, encoding="utf-8").readline().startswith("time,vmaf,ssim,psnr")
    assert json.load(open(os.path.splitext(out)[0] + ".json"))["summary"]["vmaf"]["frames"] == 180


@pytest.mark.ffmpeg
def test_a_moment_saved_as_a_picture(qt, media, copies, tmp_path):  # noqa: F811
    page = _both(qt, media, copies["bad"])
    page.ab.show(2.0)
    assert page.ab.times() == (2.0, 2.0)
    page.skip_dist_var.set("0.5")
    assert page.ab.times() == (2.0, 2.5)
    page.skip_dist_var.set("0")
    out = str(tmp_path / "moment.png")
    qt.choose_file(out)
    page.save_picture("difference")
    qt.wait_idle()
    assert not qt.messages("error") and not qt.messages("info")
    pic = ff.probe(out, use_cache=False).require_video()
    assert (pic.width, pic.height) == (1280, 720)
    assert "moment.png" in page.log.text

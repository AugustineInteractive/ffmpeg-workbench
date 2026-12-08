"""Auto Highlights on the Qt window: the list chosen from like a file list, a
reel of the chosen moments, and (with the Vision pack) the moments found."""

from __future__ import annotations

import os
import subprocess

import pytest

from core import ffmpeg as ff
from core import packs

pytestmark = [pytest.mark.qt]


def _moments():
    pytest.importorskip("numpy")  # (core.ops.highlights needs it; not installed for 3.11 on CI)
    from core.ops.highlights import Highlight

    return [
        Highlight(3.0, 5.0, 2.0, ("laughter", "loud")),
        Highlight(0.5, 2.0, 1.0, ()),
        Highlight(4.0, 5.5, 0.5, ("cuts",)),
    ]


def test_the_page_shows_its_settings(qt):
    page = qt.open("highlights")
    texts = qt.texts("highlights")
    assert "Auto Highlights" in texts
    assert "FIND HIGHLIGHTS" in texts  # the sparkle Tk put before it is gone
    assert "Make a reel" in texts and "Put them on the Timeline" in texts
    assert (page.length_var.get(), page.count_var.get(), page.speech_var.get()) == (30, 8, True)


def test_nothing_chosen_says_so(qt):
    page = qt.open("highlights")
    page.load_file("")
    page.render()
    assert qt.messages("warning")
    qt.reset()
    page.make_reel()  # nothing found yet: how it works is explained
    assert "Find the highlights first" in qt.messages()[0]


def test_rows_say_when_and_why_and_are_chosen_like_a_file_list(qt, media):
    page = qt.open("highlights")
    page.load_file(media["h264"])
    page._show(0, _moments())
    rows = page.rows
    assert [r["n"] for r in rows] == ["1", "2", "3"]
    assert rows[0]["why"] == "laughter, a loud moment" and rows[1]["why"] == "busy moment"
    assert rows[0]["length"] == "2 s"
    assert page.chosenRows == [0]  # the best is chosen at once
    page.pick(2, True, False)  # Ctrl: added
    assert page.chosenRows == [0, 2]
    page.pick(0, True, False)  # Ctrl again: taken away
    assert page.chosenRows == [2]
    page.pick(2, False, True)  # Shift: everything from the last click
    assert page.chosenRows == [0, 1, 2]
    page.pick(1, False, False)
    assert [h.start for h in page.chosen()] == [0.5]


@pytest.mark.ffmpeg
def test_a_reel_of_the_chosen_moments(qt, media, tmp_path):
    page = qt.open("highlights")
    src = str(tmp_path / "long.mp4")
    subprocess.run(
        [ff.ffmpeg_path(), "-v", "error", "-y", "-i", media["h264"], "-c", "copy", src], check=True
    )
    page.load_file(src)
    page._show(0, _moments())
    page.select([0, 1])
    page.make_reel()
    qt.wait_idle()
    out = os.path.join(tmp_path, "long_highlights.mp4")
    info = ff.probe(out, use_cache=False)
    assert info.has_video and info.duration == pytest.approx(3.5, abs=0.4)
    page.select([1])
    page.save_clips()
    qt.wait_idle()
    clip = ff.probe(os.path.join(tmp_path, "long_highlight2.mp4"), use_cache=False)
    assert clip.duration == pytest.approx(1.5, abs=0.3)


@pytest.mark.ffmpeg
@pytest.mark.skipif(not packs.available(), reason="the Vision pack is not installed")
def test_the_liveliest_moments_are_found(qt, media):
    page = qt.open("highlights")
    page.load_file(media["h264"])
    page.length_var.set(5)
    page.count_var.set(2)
    page.speech_var.set(False)
    page.find()
    qt.wait_idle(300)
    task = page.last_task
    assert page.found, (qt.messages(), task.error if task else None, page.log.text[-600:])
    assert page.rows and page.chosenRows == [0]

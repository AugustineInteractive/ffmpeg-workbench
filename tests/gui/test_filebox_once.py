"""A file box tells its page about a file once: flush() (a drop, File > Open)
doesn't leave the typing pause's call to run again a moment later."""

from __future__ import annotations

import pytest

pytestmark = [pytest.mark.qt]


def test_a_flushed_file_is_announced_once(qt, media):
    from gui.kit.page import FileBox

    seen: list[str] = []
    box = FileBox(on_change=seen.append, describe=False)
    box.set(media["h264"])
    box.flush()
    qt.pump(0.7)  # past the pause after typing
    assert seen == [media["h264"]]
    box.set(media["vp9"])  # typed: announced after the pause
    qt.pump(0.7)
    assert seen == [media["h264"], media["vp9"]]

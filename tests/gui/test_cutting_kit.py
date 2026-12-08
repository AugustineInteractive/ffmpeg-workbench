"""What the Cutting Room's pages rely on in the kit."""

from __future__ import annotations

import pytest

pytestmark = [pytest.mark.qt]


def test_a_flushed_file_box_reports_once(qt, media):
    """set() then flush() (a drop, Browse…): on_change runs once, not again when the
    typing pause ends - a page loading the file twice lost what it had found."""
    from gui.kit.page import FileBox

    seen: list[str] = []
    box = FileBox(on_change=seen.append, describe=False)
    box.set(media["h264"])
    box.flush()
    qt.pump(0.7)
    assert seen == [media["h264"]]
    box.set(media["h264_b"])  # typed: reported after the pause
    qt.pump(0.7)
    assert seen == [media["h264"], media["h264_b"]]

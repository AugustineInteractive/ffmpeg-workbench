"""Webcam Studio says so when a camera in a USB 2 port can't send the size
chosen (a 4K camera there only sends up to Full HD)."""

from __future__ import annotations

import pytest

from core.webcam import devices

FULL_HD = ((640, 480), (1280, 720), (1920, 1080))


def _shown(row) -> bool:
    return row.usb_hint.winfo_manager() == "grid"


@pytest.mark.gui
def test_the_usb2_hint_shows_beside_the_camera_size(ui):
    from tabs.kit.webcam_panels import KINDS

    tab = ui.fresh("Webcam Studio")
    row = tab.source_panel  # the camera layer's (chosen at the start)
    on_usb2 = devices.Camera("/dev/video0", "MX Brio (video0)", FULL_HD, True, 480.0)
    on_usb3 = devices.Camera("/dev/video2", "Other (video2)", FULL_HD, True, 5000.0)
    row.set_cameras([on_usb2, on_usb3])
    row.size.set("1280x720")
    ui.pump()
    assert not _shown(row)  # it sends what was asked for: nothing to say

    row.size.set("3840x2160")
    ui.pump()
    assert _shown(row)
    text = row.usb_hint.cget("text")
    assert "1920 x 1080" in text and "USB 3" in text
    assert int(row.usb_hint.grid_info()["row"]) == 3  # right under the size

    row.camera.set(on_usb3.label)  # USB 3 already: 1080p is the camera's own limit
    ui.pump()
    assert not _shown(row)
    row.camera.set(on_usb2.label)
    ui.pump()
    assert _shown(row)

    row.kind.set(KINDS["video"])  # not a camera any more
    ui.pump()
    assert not _shown(row)
    row.kind.set(KINDS["camera"])
    ui.pump()
    assert _shown(row)


@pytest.mark.gui
def test_the_video_can_be_4k(ui):
    from tkinter import ttk

    from tabs.kit.webcam_panels import CANVASES

    tab = ui.open("Webcam Studio")
    boxes = [w for w in ui.walk(tab) if isinstance(w, ttk.Combobox)]
    assert any(CANVASES["3840x2160"] in box.cget("values") for box in boxes)

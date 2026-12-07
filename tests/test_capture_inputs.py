"""Camera, microphone and screen inputs only use options FFmpeg 9 accepts.

FFmpeg 9 made -thread_queue_size an output-only option: given before -i it
stops FFmpeg with "Invalid argument", which left every Linux webcam black
and broke microphone and screen grabs.
"""

from __future__ import annotations

import pytest

from core import recorder
from core.webcam import devices

REJECTED_BEFORE_INPUT = {"-thread_queue_size"}


def _inputs() -> list[list[str]]:
    cam = devices.Camera("/dev/video0", "Camera", mjpeg=True)
    return [
        devices.camera_input(cam, 1920, 1080, 30),
        devices.camera_input(cam, 640, 480, 30),
        recorder.audio_input("default"),
        recorder.screen_input("30"),
    ]


@pytest.mark.parametrize("platform", ["linux", "win", "mac"])
def test_no_option_ffmpeg_9_rejects(monkeypatch: pytest.MonkeyPatch, platform: str) -> None:
    for module in (devices, recorder):
        monkeypatch.setattr(module, "IS_WIN", platform == "win")
        monkeypatch.setattr(module, "IS_MAC", platform == "mac")
    for args in _inputs():
        assert not REJECTED_BEFORE_INPUT & set(args), args

"""Screen Recorder: a countdown before recording (on screen, then gone), Stop
calling it off, and the window hidden while it records."""

from __future__ import annotations

import pytest

from core import ffmpeg as ff
from core import recorder

pytestmark = pytest.mark.gui


@pytest.mark.parametrize(("typed", "seconds"), [("", 0), ("0", 0), (" 3 ", 3), ("60", 60)])
def test_a_countdown_is_read(typed, seconds):
    assert recorder.countdown(typed) == seconds


@pytest.mark.parametrize("typed", ["soon", "-3", "2.5", "61"])
def test_a_countdown_that_cant_be_read_is_explained(typed):
    with pytest.raises(ValueError, match="0 to 60 seconds"):
        recorder.countdown(typed)


def _stand_in(out: str) -> list[str]:
    """A one-second "recording" (a test picture), for the recorder to run."""
    src = ["-re", "-f", "lavfi", "-i", "testsrc2=s=160x120:r=10"]  # as long as it says
    return [ff.ffmpeg_path(), "-hide_banner", "-y", *src, "-t", "1", "-pix_fmt", "yuv420p", out]

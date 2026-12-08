"""What several of the Special Effects page's effects share."""

from __future__ import annotations

from core import ffmpeg as ff
from core.i18n import Choices, Labels

#: Ken Burns pan (what the drop-down shows -> where the pan starts)
KB_PANS = Choices(
    "effects.kb_pans",
    {
        "Left → Right": "left",
        "Right → Left": "right",
        "Top → Bottom": "top",
        "Bottom → Top": "bottom",
        "Centre zoom only": "centre",
    },
)

SPLIT_AXES = Labels(
    "effects.split_axes", {"vertical": "Vertical (curtain)", "horizontal": "Horizontal (book)"}
)


def probe_duration(path: str) -> float:
    """Duration of *path* in seconds, or 0.0."""
    return ff.duration_of(path)


def probe_wh(path: str) -> tuple[int, int]:
    """Display width/height (rotation applied, even), or (1920, 1080)."""
    info = ff.try_probe(path)
    if info is None or not info.has_video:
        return 1920, 1080
    w, h = info.require_video().display_size
    return max(2, w // 2 * 2), max(2, h // 2 * 2)


def probe_length_and_size(src: str) -> tuple[float, tuple[int, int]]:
    return probe_duration(src), probe_wh(src)

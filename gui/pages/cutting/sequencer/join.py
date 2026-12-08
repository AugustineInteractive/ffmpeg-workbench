"""Multi-Clip Sequencer: the join's command - lossless when the clips match (trims
move to keyframes), else every clip made one size and frame rate in one pass."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import TYPE_CHECKING

from core import concat
from core import encoders as enc
from core.i18n import Labels, t
from gui.kit import common, dialogs

if TYPE_CHECKING:
    from gui.pages.cutting.sequencer.page import SequencerPage

SIZES = Labels(
    "sequencer.sizes",
    {
        "first": "Same as the first clip",
        "largest": "Largest clip",
        "1920x1080": "1920×1080",
        "1280x720": "1280×720",
        "1080x1920": "1080×1920 (vertical)",
    },
)


@dataclass
class Clip:
    """A clip in the sequence and the part of it to use."""

    path: str
    duration: float
    start: float
    end: float


def lossless_command(page: SequencerPage, out: str, pieces: list[concat.Piece]) -> list[str] | None:
    """Joining without re-encoding (None, after saying why, when the clips differ)."""
    problems = concat.copy_compatibility([p.info for p in pieces])
    if problems:
        dialogs.showwarning(
            t("common.warning"),
            t("sequencer.cant_join_losslessly", problems="\n".join(problems[:5])),
        )
        return None
    from core.paths import temp_dir

    lst = os.path.join(temp_dir("sequence_"), "list.txt")
    cmd = concat.copy_join_command(
        [c.path for c in page.clips],
        out,
        lst,
        inpoints=[c.start or None for c in page.clips],
        outpoints=[c.end if c.end < c.duration - 0.01 else None for c in page.clips],
    )
    page.log_line(t("sequencer.joining_losslessly_trims_snap_to_keyframes"))
    return cmd


def encoded_command(
    page: SequencerPage, out: str, pieces: list[concat.Piece]
) -> tuple[list[str], float]:
    """Joining with re-encoding to one size and frame rate; (command, length)."""
    key = SIZES.code_of(page.size_var.get(), "first")
    if "x" in key:
        w, h = (int(v) for v in key.split("x"))
        fps = concat.target_geometry(pieces, "first")[2]
    else:
        w, h, fps = concat.target_geometry(pieces, key)
    venc = page.encoder.video_encode(common.container_of(out))
    cmd, total = concat.filter_join_command(
        pieces,
        out,
        size=(w, h),
        fps=fps,
        venc=venc,
        audio_codec=enc.default_audio_for(common.container_of(out)),
    )
    page.log_line(
        t("sequencer.joining_pieces_clips_at_w_h_fps", pieces=len(pieces), w=w, h=h, fps=fps)
    )
    return cmd, total

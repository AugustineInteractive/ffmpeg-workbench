"""The Splicer: the join - lossless (each part from the keyframe at or before its
start, said when it moves) or every part cut exactly and made alike in one encode."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from core import concat
from core import encoders as enc
from core import ffmpeg as ff
from core.i18n import t
from core.ops.trim import keyframe_at_or_before

if TYPE_CHECKING:
    from gui.pages.cutting.splicer.page import SplicerPage


def splice_copy(page: SplicerPage, pieces: list[concat.Piece], out: str, inputs: list[str]) -> None:
    from core.paths import temp_dir

    ins: list[float] = []
    outs: list[float] = []
    for p in pieces:
        k = keyframe_at_or_before(p.path, p.start)
        k = p.start if k is None else k
        if p.start - k > 0.01:
            page.log_line(
                t(
                    "splicer.path_lossless_cut_starts_at_keyframe_k",
                    path=os.path.basename(p.path),
                    k=ff.format_time(k),
                    start=ff.format_time(p.start),
                )
            )
        ins.append(k)
        outs.append(p.start + p.length)
    list_path = os.path.join(temp_dir("splice_"), "list.txt")
    cmd = concat.copy_join_command(
        [p.path for p in pieces], out, list_path, inpoints=ins, outpoints=outs
    )
    page.run_ffmpeg(
        cmd,
        on_done=lambda rc: page.show_result(rc, out),
        duration=sum(o - i for i, o in zip(ins, outs, strict=True)),
        output=out,
        inputs=inputs,
        name="Splicer",
    )


def splice_reencode(
    page: SplicerPage, pieces: list[concat.Piece], out: str, inputs: list[str], container: str
) -> None:
    venc = enc.video(
        "vp9" if container == "webm" else "h264", "high", hw="auto", container=container
    )
    venc.set_quality(page.crf_var.get())
    cmd, total = concat.filter_join_command(
        pieces, out, venc=venc, audio_codec="opus" if container == "webm" else "aac"
    )
    page.log_line(
        t(
            "splicer.splicing_pieces_segments_total_label",
            pieces=len(pieces),
            total=ff.format_time(total, ms=False),
            label=venc.label,
        )
    )
    page.run_ffmpeg(
        cmd,
        on_done=lambda rc: page.show_result(rc, out),
        duration=total,
        output=out,
        inputs=inputs,
        name="Splicer",
    )

"""Quick Trimmer: the export's command - a lossless copy from the keyframe at or
before the start, a frame-exact re-encode, or everything but the selection -
each saying in the page's log what it will do."""

from __future__ import annotations

from typing import TYPE_CHECKING

from core import ffmpeg as ff
from core.i18n import t, t_or
from core.ops import trim
from gui.kit import dialogs

if TYPE_CHECKING:
    from gui.pages.cutting.trimmer.page import TrimmerPage

Built = tuple[list[str], float]


def copy_cmd(page: TrimmerPage, part: tuple[float, float], out: str, container: str) -> Built:
    """Lossless (stream copy) from the keyframe at or before the start."""
    ss, end = part
    k = trim.keyframe_at_or_before(page.file_path, ss)
    k = ss if k is None else k
    if ss - k > 0.01:
        page.log_line(
            t("trimmer.snapped_note").format(at=ff.format_time(k), before=ss - k),
            "info",
        )
    page.log_line(
        t(
            "trimmer.lossless_trim_k_end_end2",
            k=ff.format_time(k),
            end=ff.format_time(end),
            end2=ff.format_time(end - k),
        )
    )
    return trim.copy_cmd(page.file_path, k, end, out, container), end - k


def encode_cmd(page: TrimmerPage, part: tuple[float, float], out: str, container: str) -> Built:
    """Frame-exact: re-encoded with H.264 at the chosen CRF."""
    ss, end = part
    crf = page.crf_value()
    info = ff.try_probe(page.file_path)
    cmd = trim.encode_cmd(
        page.file_path,
        ss,
        end,
        out,
        container,
        crf,
        has_audio=bool(info and info.has_audio),
        fade=page.fade_value(),
    )
    page.log_line(
        t(
            "trimmer.frame_accurate_trim_ss_end_crf_crf",
            ss=ff.format_time(ss),
            end=ff.format_time(end),
            crf=crf,
        )
    )
    return cmd, end - ss


def cut_out_cmd(
    page: TrimmerPage, part: tuple[float, float], out: str, container: str
) -> Built | None:
    """Everything but the selection, joined (frame-exact, re-encoded)."""
    ss, end = part
    info = ff.try_probe(page.file_path)
    total = info.duration if info else page.duration
    try:
        cmd, dur = trim.cut_out_cmd(
            page.file_path,
            (ss, end),
            total,
            out,
            container,
            page.crf_value(),
            has_audio=bool(info and info.has_audio),
            fade=page.fade_value(),
        )
    except ValueError:
        dialogs.showwarning(t("common.warning"), t("trimmer.nothing_left"))
        return None
    page.log_line(
        t_or("trimmer.cutting_out", "Cutting out {ss} – {end}: {left} left").format(
            ss=ff.format_time(ss), end=ff.format_time(end), left=ff.format_time(dur)
        )
    )
    return cmd, dur

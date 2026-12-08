"""Crossfader: the command - the full render with the chosen encoder, or a quick
low-resolution preview of the transitions."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from core import encoders as enc
from core import ffmpeg as ff
from core.filters import even_below
from core.i18n import t
from core.ops.crossfader import Crossfade, build_command, validate
from gui.kit import dialogs

if TYPE_CHECKING:
    from gui.pages.cutting.crossfader.page import CrossfaderPage


def prepare(
    page: CrossfaderPage, out: str, preview: bool = False
) -> tuple[list[str], float] | None:
    """The command writing *out* and how long it runs; None after saying what's wrong."""
    clips = page.clips()
    T = page.transition_length()
    if T is None:
        dialogs.showwarning(t("common.warning"), t("crossfader.bad_duration"))
        return None
    freeze = page.trans_behavior_var.get() == "freeze"
    problem = validate(clips, T, freeze)
    if problem:
        dialogs.showwarning(t("common.warning"), problem)
        return None
    container = os.path.splitext(out)[1].lstrip(".").lower() or "mp4"
    if preview:
        venc = enc.video("h264", "low", speed="fastest", hw="auto", container="mp4")
        w0, h0 = clips[0].width, clips[0].height
        scale = min(1.0, 640 / max(w0, 1), 360 / max(h0, 1))
        size: tuple[int, int] | None = (even_below(w0 * scale), even_below(h0 * scale))
    else:
        if not enc.video_ok_for(container, page.encoder.codec):
            dialogs.showwarning(
                t("common.warning"),
                t("crossfader.codec_container").format(
                    codec=page.encoder.codec.upper(), ext=container
                ),
            )
            return None
        venc = page.encoder.video_encode(container)
        size = None
    fade = Crossfade(
        T,
        page.transitions(),
        freeze,
        page.audio_mode(),
        page.audio_curve_var.get(),
        page.transition.ends(),
    )
    return build_command(clips, out, fade, venc=venc, size=size)


def summary(page: CrossfaderPage) -> tuple[str, bool]:
    """What the result will be (or what's wrong: True)."""
    clips = page.clips()
    T = page.transition_length()
    if len(clips) < 2 or T is None:
        return "", False
    freeze = page.trans_behavior_var.get() == "freeze"
    problem = validate(clips, T, freeze)
    if problem:
        return problem, True
    from core.ops.crossfader import total_duration

    total = total_duration(clips, T, freeze)
    note = t("crossfader.summary").format(n=len(clips), d=ff.format_time(total, ms=False))
    if any(not c.has_audio for c in clips) and any(c.has_audio for c in clips):
        note += "  ·  " + t("crossfader.silence_note")
    return note, False

"""gui/kit/listen.py - hear what a sound filter does before rendering: a few
seconds of the source run through it, as a WAV, played by the system's player
(ffplay).  What the Tk pages did with tabs.common.preview_audio."""

from __future__ import annotations

import os
from collections.abc import Callable
from functools import partial
from typing import Any

from core import ffmpeg as ff
from core import tasks
from core.i18n import t
from core.ops.shared import preview_audio_cmd
from core.proc import ProcResult
from gui.kit import dialogs


def preview_audio(
    src: str,
    af: str,
    start: float = 0.0,
    seconds: float = 12.0,
    on_started: Callable[[Any], object] | None = None,
) -> None:
    """Render a short processed WAV of *src* through *af* in the background and play it;
    *on_started(player)* when it starts playing (the player's process, to watch)."""
    from core.hardware import launch_preview
    from core.paths import temp_dir

    if not src or not os.path.isfile(src):
        dialogs.showwarning(t("common.warning"), t("common.no_input"))
        return
    wav = os.path.join(temp_dir("preview_"), "preview.wav")
    cmd = preview_audio_cmd(src, af, start, seconds, wav)

    def done(res: ProcResult[str]) -> None:
        if res.returncode != 0 or not os.path.isfile(wav):
            dialogs.showerror(
                t("common.error"),
                "Preview failed:\n"
                + ff.summarize_error((res.stderr or "").splitlines(), res.returncode),
            )
            return
        player = launch_preview(wav)
        if player is None:
            dialogs.showinfo(
                t("common.warning"), t("common.no_player_available_the_preview_is_at", wav=wav)
            )
        elif on_started is not None:
            on_started(player)

    tasks.submit(partial(ff.capture, cmd, timeout=120), on_done=done, name="AudioPreview")

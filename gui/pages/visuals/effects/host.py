"""gui/pages/visuals/effects/host.py - what every effect on the Special Effects
page uses from the page: an overwrite-checked render, typed numbers read, the
x264 encode."""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from dataclasses import replace

from core import ffmpeg as ff
from core.encoders import VideoEncode
from core.i18n import t
from core.ops import effects as fx
from core.ops.shared import RenderJob
from gui.kit import common, dialogs
from gui.kit.page import Job, Log, Page
from gui.kit.var import StringVar


class EffectsHost(Page):
    """The Special Effects page as its effects see it."""

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.sources: list[StringVar] = []  # every effect page's source video

    def source_chosen(self, path: str) -> None:
        """*path* chosen for one effect: every effect gets it."""
        for var in self.sources:
            var.set(path)

    def run_ffmpeg(
        self,
        cmd: Sequence[object],
        console: Log | None = None,
        on_done: Callable[[int], object] | None = None,
        btn: Job | None = None,
        *,
        duration: float | None = None,
        output: str | None = None,
        inputs: Sequence[str] = (),
        name: str | None = None,
    ) -> str | None:
        """Effects that build their own command still get overwrite protection,
        playable 4:2:0 output, progress and the source as an input guard."""
        cmd = [str(c) for c in cmd]
        src = fx.first_input(cmd)
        if not inputs and src is not None:
            final = self.confirm_output(cmd[-1], [src])
            if not final:
                return None
            cmd[-1] = final
            fx.ensure_420(cmd)
            inputs = [src]
            if duration is None:
                duration = ff.duration_of(src) or None
        return super().run_ffmpeg(
            cmd, console, on_done, btn, duration=duration, output=output, inputs=inputs, name=name
        )

    @staticmethod
    def fx_num(var: StringVar, label: str, lo: float | None = None, hi: int | None = None) -> float:
        """Parse a numeric field ('1,5', '00:12.5' accepted); raises ValueError
        with a message naming the field."""
        return fx.typed_number(str(var.get()), label, lo, hi)

    def fx_begin(
        self, src_var: StringVar, out_var: StringVar, suffix: str = "fx"
    ) -> tuple[str, str, ff.MediaInfo] | None:
        """Validate source/output; returns (src, out, info) or None."""
        src = src_var.get().strip()
        if not src or not os.path.exists(src):
            dialogs.showwarning(t("common.warning"), t("common.no_input"))
            return None
        info = ff.try_probe(src)
        if info is None or not info.has_video:
            dialogs.showerror(t("common.error"), t("effects.not_a_readable_video_src", src=src))
            return None
        out = out_var.get().strip() or self.suggest_output(src, suffix, ".mp4")
        out = self.confirm_output(out, [src])
        if not out:
            return None
        out_var.set(out)
        return src, out, info

    def fx_run(self, job: RenderJob, crf_var: StringVar) -> None:
        """Queue *job* encoded with x264 at the CRF in *crf_var* (the audio is
        copied when it can be)."""
        if job.audio is None:
            job = replace(job, audio=fx.effect_audio(job.info))
        if job.duration is None:
            job = replace(job, duration=fx.geometry(job.info)[3])
        venc = VideoEncode("libx264", "h264", args=fx.x264_args(str(crf_var.get())))
        common.render(self, job, encoder=venc)

    def fx_command(self, cmd: list[str], out: str) -> None:
        """Queue an effect's own command; the result shown afterwards."""
        self.run_ffmpeg(cmd, on_done=lambda rc: self.show_result(rc, out))

    def warn(self, text: str) -> None:
        dialogs.showwarning(t("common.warning"), text)

    def no_files(self, src: str, out: str) -> bool:
        """True (having said why) when there's no source or no output."""
        if not src or not os.path.exists(src):
            dialogs.showwarning(t("common.warning"), t("common.no_input"))
            return True
        if not out:
            dialogs.showwarning(t("common.warning"), t("effects.please_set_an_output_path"))
            return True
        return False

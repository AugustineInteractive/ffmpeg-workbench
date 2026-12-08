"""gui/pages/transcoder/fps_interpolator.py - Framerate Interpolator

Change the frame rate by motion interpolation, frame blending or plain
drop/repeat, plus true slow motion.  Motion interpolation (single-threaded in
FFmpeg) is split into chunks that run in parallel; chunk edges fall where source
and output frames line up, so the joined video stays in sync with its audio.
A variable-frame-rate source (phones, screen recorders) is pointed out, with a
button that sets the page up to make its rate steady.
"""

from __future__ import annotations

import os
from fractions import Fraction

from PySide6.QtCore import Property, Signal, Slot

from core import capabilities
from core import ffmpeg as ff
from core.i18n import Labels, t
from core.ops import scaler as scaler_ops
from core.ops.scaler import rate_fraction
from core.ops.shared import frame_rate
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import BooleanVar, StringVar

RATES: list[str] = list(scaler_ops.STANDARD_RATES)
FACTORS = ["1.5", "2", "3", "4", "8"]
FPS_METHODS = Labels(
    "scaler.fps_methods",
    {
        "motion": "Smooth motion (motion interpolation - slowest, best)",
        "blend": "Blend frames (fast, slight ghosting)",
        "dup": "Drop / repeat frames (fastest, no smoothing)",
        "optical": "Smooth motion on the graphics card (NVIDIA optical flow - fast, best)",
    },
)


class FPSInterpolatorPage(Page):
    TOOL = ToolId.FRAMERATE_INTERPOLATOR

    shownChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self._info: ff.MediaInfo | None = None
        self._about = ""
        self._steady = ""  # the constant rate the steady button sets, or "" (hidden)
        self._optical = bool(capabilities.peek("optical_flow", False))
        self.src_row = FileBox(on_change=self._source_changed, describe=False)
        self.src_var = self.src_row.var
        self.fps_var = StringVar("60")
        self.method_var = StringVar(FPS_METHODS["motion"])
        self.slowmo_var = BooleanVar(False)
        self.factor_var = StringVar("2")
        self.audio_var = StringVar("slow")
        self.parallel_var = BooleanVar(True)
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "prores"))
        self.out_row = SaveBox(suggest=lambda: self.suggest_output(self.src_row.path, "interp"))
        self.out_var = self.out_row.var
        capabilities.on_ready("optical_flow", self._offer_methods)
        self.main_action = self._render

    # what the QML shows ────────────────────────────────────────────────────
    def _g_methods(self) -> list[str]:
        """The graphics card's optical flow only where it works (FFmpeg 9.1, NVIDIA RTX)."""
        return [v for k, v in FPS_METHODS.items() if k != scaler_ops.OPTICAL or self._optical]

    def _g_rates(self) -> list[str]:
        return RATES

    def _g_factors(self) -> list[str]:
        return FACTORS

    def _g_about(self) -> str:
        return self._about

    def _g_steady(self) -> str:
        return t("scaler.make_it_constant_rate", rate=self._steady) if self._steady else ""

    def _g_cores(self) -> int:
        return os.cpu_count() or 1

    methodChoices = Property("QVariantList", _g_methods, notify=shownChanged)  # type: ignore[assignment]
    rateChoices = Property("QVariantList", _g_rates, constant=True)  # type: ignore[assignment]
    factorChoices = Property("QVariantList", _g_factors, constant=True)  # type: ignore[assignment]
    about = Property(str, _g_about, notify=shownChanged)  # type: ignore[assignment]
    steadyText = Property(str, _g_steady, notify=shownChanged)  # type: ignore[assignment]
    cores = Property(int, _g_cores, constant=True)  # type: ignore[assignment]

    def _offer_methods(self, optical: object) -> None:
        self._optical = bool(optical)
        self.shownChanged.emit()

    # ── a variable frame rate ─────────────────────────────────────────────────
    def _show_steady(self, info: ff.MediaInfo | None) -> None:
        video = info.video if info is not None and not info.is_image else None
        self._steady = (
            scaler_ops.steady_rate(video)
            if video is not None and scaler_ops.is_variable_rate(video)
            else ""
        )
        self.shownChanged.emit()

    @Slot()
    def make_steady(self) -> None:
        """Set the page up to turn a variable frame rate into a constant one:
        the steady rate, frames dropped or repeated (nothing invented), no slow motion."""
        if not self._steady:
            return
        self.fps_var.set(self._steady)
        self.method_var.set(FPS_METHODS["dup"])
        self.slowmo_var.set(False)

    def _source_changed(self, path: str) -> None:
        self._info = info = ff.try_probe(path)
        if info is not None and info.has_video:
            self._about = t(
                "scaler.now_fps_3f_fps_duration",
                fps=info.require_video().fps,
                duration=ff.format_time(info.duration),
            )
        self._show_steady(info)
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "interp"))

    # ── the render ──────────────────────────────────────────────────────────
    def _rates(self, info: ff.MediaInfo) -> tuple[Fraction, Fraction, Fraction]:
        """(target rate, slow-motion factor, source rate); ValueError says what's wrong."""
        target = rate_fraction(self.fps_var.get())
        factor = (
            Fraction(self.factor_var.get()).limit_denominator(100)
            if self.slowmo_var.get()
            else Fraction(1)
        )
        if not 1 <= factor <= 16:
            raise ValueError("The slow-motion factor must be between 1 and 16.")
        return target, factor, rate_fraction(frame_rate(info))

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        try:
            target, factor, src_rate = self._rates(info)
        except (ValueError, ZeroDivisionError) as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        method = next((k for k, v in FPS_METHODS.items() if v == self.method_var.get()), "motion")
        out = common.output_for(
            self,
            self.out_row,
            src,
            "slowmo" if factor > 1 else f"{float(target):.3g}fps".replace(".", "_"),
        )
        if not out:
            return
        container = os.path.splitext(out)[1].lstrip(".").lower() or "mp4"
        venc = self.encoder.video_encode(container)
        dur = info.duration
        out_dur = dur * float(factor)
        # slow motion: make factor x more frames, then stretch time so they play at the target rate
        work_rate = target * factor
        chain = scaler_ops.frame_rate_chain(method, target, factor)
        audio_mode = self.audio_var.get() if factor > 1 else "keep"
        optical = method == scaler_ops.OPTICAL
        if optical and venc.pre_input:  # the encoder brings a graphics device of its own (VAAPI)
            dialogs.showwarning(t("common.warning"), t("scaler.optical_encoder"))
            return
        parts = 1
        if method == "motion" and self.parallel_var.get():
            limit = 4 if venc.hw else max(1, (os.cpu_count() or 2) - 1)
            parts = max(1, min(limit, int(dur // 4)))
        pieces = scaler_ops.chunks(dur, scaler_ops.chunk_step(src_rate, work_rate), parts)
        self.log_line(
            f"{float(src_rate):.3f} → {float(target):.3f} fps"
            + (f", {float(factor):g}× slow motion" if factor > 1 else "")
            + (f", {len(pieces)} parallel pieces" if len(pieces) > 1 else "")
        )
        job = scaler_ops.FrameRateJob(
            src, info, venc, chain, pieces, factor, audio_mode, out_dur, container,
            pre=scaler_ops.OPTICAL_DEVICE if optical else (),
        )  # fmt: skip
        common.queue_job(
            self,
            common.Job(
                name="Framerate Interpolator", out=out, work=job.run, duration=out_dur, inputs=[src]
            ),
        )

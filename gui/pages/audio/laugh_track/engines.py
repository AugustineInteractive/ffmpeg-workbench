"""Laugh Track Remover: its two engines.  The AI one says whether the separator
is installed (and how to install it) and which model separates the laughter;
the FFmpeg one stacks four steps - a noise profile, the centre channel, an EQ
dip and a gate - each on or off, and hands the page a core.ops.laugh_track.Cleanup."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from core.hardware import detect_gpu
from core.i18n import t
from core.ops import laugh_track as lt
from core.separator import find_separator, install_notes
from gui.kit import common
from gui.kit.time_fields import Span
from gui.kit.var import BooleanVar, DoubleVar, StringVar


class AiEngine(QObject):
    """The experimental AI engine: the separator installed or not, and the model."""

    page_part = True
    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.model = StringVar("mel_band_roformer_crowd_aufr33_viperx_sdr_8.7144.ckpt")
        self._ready: bool | None = None
        self._notes = ""

    @Slot()
    def check(self) -> None:
        """Is the separator there?  If not, how to install it."""
        self._ready = bool(find_separator())
        self._notes = "" if self._ready else install_notes(detect_gpu())
        self.changed.emit()

    def _g_status(self) -> str:
        if self._ready is None:
            return t("laugh_track.checking_for_ai_tools")
        return t(
            "laugh_track.ai_tools_detected_ready" if self._ready else "laugh_track.ai_tools_missing"
        )

    def _g_ready(self) -> bool:
        return bool(self._ready)

    def _g_notes(self) -> str:
        return self._notes

    def _g_model(self) -> QObject:
        return self.model

    status = Property(str, _g_status, notify=changed)  # type: ignore[assignment]
    ready = Property(bool, _g_ready, notify=changed)  # type: ignore[assignment]
    notes = Property(str, _g_notes, notify=changed)  # type: ignore[assignment]
    modelVar = Property(QObject, _g_model, constant=True)  # type: ignore[assignment]


class _Step:
    """One of the FFmpeg engine's steps: on or off."""

    def __init__(self, on: bool) -> None:
        self.use = BooleanVar(on)


class ClassicCleanup(QObject):
    """The FFmpeg engine: four steps that stack, each with its own settings - and,
    if asked, only between two times (the theme tunes left alone)."""

    page_part = True

    def __init__(self) -> None:
        super().__init__()
        self.profile = _Step(True)
        self.sample_start = StringVar("")
        self.sample_end = StringVar("")
        self.reduction = DoubleVar(20.0)
        self.noise_floor = DoubleVar(-30.0)
        self.centre = _Step(False)
        self.centre_mix = DoubleVar(0.8)
        self.centre_only = BooleanVar(False)
        self.eq = _Step(False)
        self.eq_low = StringVar("300")
        self.eq_high = StringVar("5000")
        self.eq_depth = DoubleVar(8.0)
        self.gate = _Step(False)
        self.gate_threshold = DoubleVar(-18.0)
        self.gate_ratio = DoubleVar(4.0)
        self.span_on = BooleanVar(False)
        self.span = Span(start="0", end="")

    def _g_vars(self) -> dict[str, QObject]:
        return {
            "profile": self.profile.use,
            "sampleStart": self.sample_start,
            "sampleEnd": self.sample_end,
            "reduction": self.reduction,
            "noiseFloor": self.noise_floor,
            "centre": self.centre.use,
            "centreMix": self.centre_mix,
            "centreOnly": self.centre_only,
            "eq": self.eq.use,
            "eqLow": self.eq_low,
            "eqHigh": self.eq_high,
            "eqDepth": self.eq_depth,
            "gate": self.gate.use,
            "gateThreshold": self.gate_threshold,
            "gateRatio": self.gate_ratio,
            "spanOn": self.span_on,
        }

    def _g_span(self) -> QObject:
        return self.span

    vars = Property("QVariantMap", _g_vars, constant=True)  # type: ignore[assignment]
    part = Property(QObject, _g_span, constant=True)  # type: ignore[assignment]

    def _sample(self) -> tuple[float, float] | None:
        start, end = self.sample_start.get().strip(), self.sample_end.get().strip()
        if not (self.profile.use.get() and (start or end)):
            return None
        first = common.number(start, t("laugh_track.laugh_sample_start_label"), 0)
        last = common.number(end, t("laugh_track.laugh_sample_end_label"), 0)
        if last <= first:
            raise ValueError(t("laugh_track.sample_order"))
        return first, last

    def _band(self) -> tuple[float, float]:
        if not self.eq.use.get():
            return lt.LAUGH_BAND
        low = common.number(self.eq_low.get(), t("laugh_track.low_cut_label"), 20, 20000)
        high = common.number(self.eq_high.get(), t("laugh_track.high_cut_label"), 20, 20000)
        if high <= low:
            raise ValueError(t("laugh_track.eq_order"))
        return low, high

    def cleanup(
        self, channels: int, rate: int = 48000, duration: float | None = None
    ) -> lt.Cleanup:
        """The settings for a source with *channels*, *rate* and *duration* (ValueError:
        a number that isn't one, or a range back to front)."""
        return lt.Cleanup(
            profile=self.profile.use.get(),
            reduction=self.reduction.get(),
            noise_floor=self.noise_floor.get(),
            sample=self._sample(),
            centre=self.centre.use.get(),
            centre_mix=float(self.centre_mix.get()),
            centre_only=self.centre_only.get(),
            channels=channels,
            eq=self.eq.use.get(),
            eq_band=self._band(),
            eq_depth=self.eq_depth.get(),
            gate=self.gate.use.get(),
            gate_threshold=self.gate_threshold.get(),
            gate_ratio=self.gate_ratio.get(),
            between=self.span.span(duration or None) if self.span_on.get() else None,
            rate=rate,
        )

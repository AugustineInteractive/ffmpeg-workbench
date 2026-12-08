"""gui/pages/transcoder/compare.py - Compare & Quality

How much quality did an encode lose?  Measures VMAF (what viewers notice),
SSIM and PSNR between an original and a copy (encoded, compressed, scaled,
uploaded and downloaded again...), shows the score over time, the worst
moments, and both videos side by side at any moment - which can be saved as a
picture, side by side or as the difference between them.  See core/quality.py.
"""

from __future__ import annotations

import json
import math
import os
from functools import partial
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import ffmpeg as ff
from core import quality as q
from core.i18n import Labels, t, t_or
from core.timecode import Timecode
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.page import FileBox, Page
from gui.kit.preview import Preview
from gui.kit.var import BooleanVar, DoubleVar, StringVar

if TYPE_CHECKING:
    from core.queue_manager import TaskContext

SPEEDS = Labels(
    "compare.speeds",
    {"1": "Every frame (most exact)", "2": "Every 2nd frame", "5": "Every 5th frame (fastest)"},
)

#: the VMAF models, named for the screen they suit
MODEL_LABELS = Labels("compare.models", {k: v[0] for k, v in q.MODELS.items()})


def _fmt(seconds: float) -> str:
    return f"{Timecode.of(seconds):m.1}"


def _size(n: int) -> str:
    return f"{n / 1e6:.1f} MB" if n >= 1e6 else f"{n / 1e3:.0f} KB"


class ABView(QObject):
    """The original and the copy side by side at the same moment."""

    page_part = True
    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.views = [Preview(400, 225), Preview(400, 225)]
        self.pos = DoubleVar(0.0)
        self.skip_ref = 0.0
        self.skip_dist = 0.0
        self.duration = 0.0

    def _g_ref(self) -> QObject:
        return self.views[0]

    def _g_dist(self) -> QObject:
        return self.views[1]

    def _g_length(self) -> float:
        return self.duration

    def _g_at(self) -> float:
        return float(self.pos.get())

    def _g_clock(self) -> str:
        return _fmt(float(self.pos.get()))

    ref = Property(QObject, _g_ref, constant=True)  # type: ignore[assignment]
    dist = Property(QObject, _g_dist, constant=True)  # type: ignore[assignment]
    length = Property(float, _g_length, notify=changed)  # type: ignore[assignment]
    at = Property(float, _g_at, notify=changed)  # type: ignore[assignment]
    clock = Property(str, _g_clock, notify=changed)  # type: ignore[assignment]

    def load(self, ref: str | None, dist: str | None, ref_dur: float, dist_dur: float) -> None:
        self.duration = ref_dur or dist_dur or 0.0
        at = self.duration * 0.25
        self.pos.set(at)
        self.views[0].load(ref, ref_dur, at)
        self.views[1].load(dist, dist_dur, self._dist_time(at))
        self.changed.emit()

    def _dist_time(self, at: float) -> float:
        return max(0.0, at - self.skip_ref + self.skip_dist)

    def times(self) -> tuple[float, float]:
        """(the original's moment shown, the copy's)."""
        at = max(0.0, min(float(self.pos.get()), self.duration))
        return at, self._dist_time(at)

    @Slot(float)
    def show(self, at: float) -> None:
        at = max(0.0, min(float(at), self.duration))
        self.pos.set(at)
        if self.views[0].path:
            self.views[0].show(at)
        if self.views[1].path:
            self.views[1].show(self._dist_time(at))
        self.changed.emit()


def score_cards(res: q.Result) -> list[dict[str, str]]:
    """VMAF, SSIM and PSNR as the cards show them: the big number and the line under it."""
    summary = res.summary()
    cards: list[dict[str, str]] = []
    for m, title in (("vmaf", "VMAF"), ("ssim", "SSIM"), ("psnr", "PSNR")):
        s = summary.get(m)
        big, small = "–", t("compare.not_measured")
        mean = s["mean"] if s else None
        if s and m == "ssim" and isinstance(mean, float):
            big = f"{mean:.4f}"
            small = t("compare.mean_1f_db_1_low_s_4f", mean=q.ssim_db(mean), s=s["low_1pct"])
        elif s and mean == "inf":
            big, small = "∞", t("compare.identical_pixels")
        elif s and isinstance(mean, float):
            unit = " dB" if m == "psnr" else ""
            big = f"{mean:.1f}{unit}"
            small = t("compare.1_low_s_1f_unit_lowest_s2", s=s["low_1pct"], unit=unit, s2=s["min"])
        cards.append({"name": title, "big": big, "small": small})
    return cards


def graph_of(res: q.Result | None) -> dict[str, Any]:
    """VMAF (or SSIM) frame by frame, for the graph: its range, guide lines and points."""
    series = (
        res.vmaf if res and res.vmaf.values else (res.ssim if res and res.ssim.values else None)
    )
    if res is None or series is None:
        return {}
    is_vmaf = series is res.vmaf
    lo, hi = (
        (min(60.0, series.minimum() - 2), 100.0) if is_vmaf else (min(0.9, series.minimum()), 1.0)
    )
    pts = [(t_, v) for t_, v in zip(series.times, series.values, strict=False) if math.isfinite(v)]
    step = max(1, len(pts) // 1500)
    return {
        "name": "VMAF" if is_vmaf else "SSIM",
        "lo": lo,
        "hi": hi,
        "t0": series.times[0],
        "t1": series.times[-1] or 1.0,
        "guides": [g for g in ((95, 90, 80, 70) if is_vmaf else (0.99, 0.98, 0.95)) if lo < g < hi],
        "times": [p[0] for p in pts[::step]],
        "values": [p[1] for p in pts[::step]],
    }


class CompareQualityPage(Page):
    TOOL = ToolId.COMPARE_AND_QUALITY

    shownChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.result: q.Result | None = None
        self._infos: tuple[ff.MediaInfo | None, ff.MediaInfo | None] = (None, None)
        self._about = t("compare.choose_the_original_and_the_encoded_or")
        self._verdict = ("", "")
        self.ref_row = FileBox(on_change=lambda _p: self._files_changed(), describe=False)
        self.dist_row = FileBox(on_change=lambda _p: self._files_changed(), describe=False)
        self.ab = ABView()
        self.metric_vars = {m: BooleanVar(True) for m in q.METRICS}
        self.model_var = StringVar(MODEL_LABELS["hd"])
        self.speed_var = StringVar(SPEEDS["1"])
        self.skip_ref_var = StringVar("0")
        self.skip_dist_var = StringVar("0")
        self.limit_on = BooleanVar(False)
        self.limit_var = StringVar("30")
        for v in (self.skip_ref_var, self.skip_dist_var):
            v.trace_add("write", lambda *_: self._skips_changed())
        self.main_action = self._run

    # what the QML shows ────────────────────────────────────────────────────
    def _g_about(self) -> str:
        return self._about

    def _g_cards(self) -> list[dict[str, str]]:
        return score_cards(self.result) if self.result else []

    def _g_verdict(self) -> str:
        return self._verdict[0]

    def _g_tone(self) -> str:
        return self._verdict[1]

    def _g_graph(self) -> dict[str, Any]:
        return graph_of(self.result)

    def _g_worst(self) -> list[dict[str, Any]]:
        res = self.result
        if res is None:
            return []
        worst = res.worst(6, gap=max(1.0, (res.vmaf.times[-1] if res.vmaf.times else 10) / 30))
        return [{"at": at, "text": f"{_fmt(at)}  ({value:.0f})"} for at, value in worst]

    def _g_metrics(self) -> list[dict[str, Any]]:
        names = {
            "vmaf": t_or("compare.vmaf_what_viewers_notice", "VMAF - what viewers notice"),
            "ssim": "SSIM - structure",
            "psnr": t_or("compare.psnr_pixel_error", "PSNR - pixel error"),
        }
        return [{"text": names[m], "var": v} for m, v in self.metric_vars.items()]

    def _g_models(self) -> list[str]:
        return list(MODEL_LABELS.values())

    def _g_speeds(self) -> list[str]:
        return list(SPEEDS.values())

    about = Property(str, _g_about, notify=shownChanged)  # type: ignore[assignment]
    cards = Property("QVariantList", _g_cards, notify=shownChanged)  # type: ignore[assignment]
    verdict = Property(str, _g_verdict, notify=shownChanged)  # type: ignore[assignment]
    verdictTone = Property(str, _g_tone, notify=shownChanged)  # type: ignore[assignment]
    graph = Property("QVariantMap", _g_graph, notify=shownChanged)  # type: ignore[assignment]
    worst = Property("QVariantList", _g_worst, notify=shownChanged)  # type: ignore[assignment]
    metrics = Property("QVariantList", _g_metrics, constant=True)  # type: ignore[assignment]
    modelChoices = Property("QVariantList", _g_models, constant=True)  # type: ignore[assignment]
    speedChoices = Property("QVariantList", _g_speeds, constant=True)  # type: ignore[assignment]

    # ── Files ─────────────────────────────────────────────────────────
    def load_file(self, path: str) -> bool:
        """Dropped files: the first is the original, the next the copy."""
        if not self.ref_row.path or (self.ref_row.path and self.dist_row.path):
            self.ref_row.set(path)
            self.dist_row.set("")
        else:
            self.dist_row.set(path)
        self._files_changed()
        return True

    def _files_changed(self) -> None:
        ref, dist = self.ref_row.path, self.dist_row.path
        ri = ff.try_probe(ref) if ref and os.path.isfile(ref) else None
        di = ff.try_probe(dist) if dist and os.path.isfile(dist) else None
        self._infos = (ri, di)
        parts: list[str] = []
        for label, info in ((t_or("compare.original_3", "Original"), ri), ("Copy", di)):
            if info is not None and info.has_video:
                v = info.require_video()
                w, h = v.display_size
                parts.append(
                    f"{label}: {w}×{h} {v.codec} {v.fps:.3g} fps · {_size(info.size)} · "
                    f"{_fmt(info.duration)}"
                )
        if ri is not None and di is not None and ri.size:
            parts.append(f"the copy is {di.size / ri.size * 100:.0f}% of the original's size")
        self._about = "\n".join(parts) or t("compare.choose_the_original_and_the_encoded_or")
        self.shownChanged.emit()
        self.ab.load(
            ref if ri else None,
            dist if di else None,
            ri.duration if ri else 0,
            di.duration if di else 0,
        )

    def _skips_changed(self) -> None:
        try:
            self.ab.skip_ref = max(0.0, float(self.skip_ref_var.get() or 0))
            self.ab.skip_dist = max(0.0, float(self.skip_dist_var.get() or 0))
        except ValueError:
            return
        self.ab.show(float(self.ab.pos.get()))

    # ── Measure ───────────────────────────────────────────────────────
    def _model(self) -> str:
        return MODEL_LABELS.code_of(self.model_var.get(), "hd")

    def _measure(self, ri: ff.MediaInfo, di: ff.MediaInfo) -> tuple[q.Measure, float | None]:
        """What to measure, as the page is set; ValueError names a bad box."""
        skip_ref = common.number(
            self.skip_ref_var.get() or "0", t("compare.skip_original"), 0, ri.duration
        )
        skip_dist = common.number(
            self.skip_dist_var.get() or "0", t("compare.skip_encoded"), 0, di.duration
        )
        seconds = (
            common.number(self.limit_var.get(), t("compare.seconds"), 0.5)
            if self.limit_on.get()
            else None
        )
        return q.Measure(
            metrics=[m for m, v in self.metric_vars.items() if v.get()],
            model=self._model(),
            skip_ref=skip_ref,
            skip_dist=skip_dist,
            seconds=seconds,
            subsample=int(SPEEDS.code_of(self.speed_var.get(), "1")),
        ), seconds

    def _run(self) -> None:
        ref, dist = self.ref_row.path, self.dist_row.path
        ri = common.check_source(self, ref, what=t_or("compare.original_4", "Original"))
        if ri is None:
            return
        di = common.check_source(self, dist, what="Encoded copy")
        if di is None:
            return
        try:
            measure, seconds = self._measure(ri, di)
            argv, files = q.build(ref, dist, ri, di, measure)
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        skip_ref = measure.skip_ref
        span = min(ri.duration - skip_ref, di.duration - measure.skip_dist)
        span = min(span, seconds) if seconds else span
        fps = ri.require_video().fps or 30.0
        if ri.require_video().is_hdr or di.require_video().is_hdr:
            self.log_line(t("compare.note_vmaf_is_made_for_normal_sdr"))

        def work(_p: object, _c: object, ctx: TaskContext) -> int:
            tmp = ctx.tempdir()
            ctx.log(t("compare.measuring_span_files", span=_fmt(span), files=", ".join(files)))
            ctx.run(argv, duration=span, cwd=tmp)
            res = q.read(tmp, files, fps, skip_ref)
            self.call_ui(self._show, res)
            return 0

        common.queue_job(
            self,
            common.Job(
                name="Compare & Quality", out="", work=work, duration=span, inputs=[ref, dist]
            ),
        )

    def show_result(self, returncode: int, out_path: str = "") -> None:
        if returncode != 0:  # success: the scores are shown in the page
            super().show_result(returncode, out_path)

    # ── A moment as a picture ────────────────────────────────────────
    @Slot(str)
    def save_picture(self, kind: str) -> None:
        """Save the moment shown as a picture: *kind* "side" (by side) or "difference"."""
        ref, dist = self.ref_row.path, self.dist_row.path
        if not (ref and dist):
            dialogs.showwarning(t("compare.compare_quality"), t("compare.choose_both_first"))
            return
        ri = common.check_source(self, ref, what=t_or("compare.original_4", "Original"))
        di = (
            common.check_source(self, dist, what=t_or("compare.encoded", "Encoded")) if ri else None
        )
        if ri is None or di is None:
            return
        at = self.ab.times()
        name = f"{os.path.splitext(dist)[0]} ({kind} {at[0]:.1f}s).png"
        path = dialogs.ask_save(name, kind="image", defaultextension=".png")
        if not path:
            return
        self.run_ffmpeg(
            q.moment_picture(ref, dist, ri, di, at, path, kind),
            on_done=partial(self._picture_saved, path),
            output=path,
            inputs=[ref, dist],
            name="Compare & Quality picture",
        )

    def _picture_saved(self, path: str, returncode: int) -> None:
        if returncode == 0:
            self.log_line(t("compare.picture_saved", name=os.path.basename(path)))
        else:
            self.show_result(returncode, path)

    # ── Results ───────────────────────────────────────────────────────
    def _show(self, res: q.Result) -> None:
        self.result = res
        summary = res.summary()
        self._verdict = ("", "")
        if "vmaf" in summary and isinstance(summary["vmaf"]["mean"], float):
            v = summary["vmaf"]["mean"]
            tone = "ok" if v >= 90 else "warn" if v >= 70 else "bad"
            self._verdict = (t("compare.v_vmaf_v2_1f", v=q.verdict(v), v2=v), tone)
        self.shownChanged.emit()
        worst = self._g_worst()
        if worst:
            self.ab.show(worst[0]["at"])
        self.log_line("Scores: " + json.dumps(summary))

    @Slot()
    def export(self) -> None:
        if not self.result:
            dialogs.showinfo(t("compare.compare_quality"), t("compare.measure_first"))
            return
        base = os.path.splitext(self.dist_row.path or "quality")[0] + " (quality)"
        path = dialogs.ask_save(base + ".csv", kind="any", defaultextension=".csv")
        if not path:
            return
        self.result.to_csv(path)
        with open(os.path.splitext(path)[0] + ".json", "w", encoding="utf-8") as fh:
            json.dump(
                {
                    "original": self.ref_row.path,
                    "copy": self.dist_row.path,
                    "model": self._model(),
                    "summary": self.result.summary(),
                },
                fh,
                indent=2,
            )
        self.log_line(t("compare.saved_path_and_the_json_summary", path=os.path.basename(path)))

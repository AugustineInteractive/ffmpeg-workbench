"""gui/pages/visuals/zoom.py - Animated Zoom & Pan

Punch-in zooms, Ken Burns moves, keyframed pans and zoom pulses.  The zoom
and the point to keep in view are expressions of time, so the clip keeps
its length and frame rate:

* GPU (Vulkan, libplacebo): sub-pixel crop - perfectly smooth motion.
* CPU: zoompan, one output frame per input frame, on a 2x supersampled
  picture (for sources up to 1080p) so slow moves don't jitter.
"""

from __future__ import annotations

from typing import Any, ClassVar

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core import filters as fl
from core import ui
from core.i18n import Labels, t
from core.ops import zoom as zm
from core.ops.shared import RenderJob, frame_rate
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.preview import Preview
from gui.kit.time_fields import Moment
from gui.kit.var import DoubleVar, StringVar

MODES = Labels(
    "zoom.modes",
    {
        "punch": "Punch-in (zoom in at a moment, then back out)",
        "kenburns": "Ken Burns (slow move over the clip)",
        "keyframes": "Keyframe pan (from one framing to another)",
        "pulse": "Zoom pulse (quick bump)",
    },
)
KB = Labels(
    "zoom.kb",
    {
        "in": "Zoom in",
        "out": "Zoom out",
        "lr": "Pan left → right",
        "rl": "Pan right → left",
        "tb": "Pan top → bottom",
        "bt": "Pan bottom → top",
    },
)
EASES = {"smooth": "Smooth", "snappy": "Snappy", "linear": "Linear"}
#: the number boxes (name: what it starts as)
NUMBERS = {
    "p_zoom": "1.5", "p_x": "50", "p_y": "40", "kb_zoom": "1.3",
    "k_x0": "50", "k_y0": "50", "k_z0": "1.0", "k_x1": "70", "k_y1": "35", "k_z1": "1.6",
    "u_dur": "0.4", "u_zoom": "1.3", "u_x": "50", "u_y": "50",
}  # fmt: skip
#: the time boxes (name: what it starts as)
TIMES = {"p_start": "1", "p_end": "3", "k_t0": "0", "k_t1": "", "u_time": "1"}


class AnimatedZoomPage(Page):
    TOOL = ToolId.ANIMATED_ZOOM
    #: the boxes were tab.vars[...] in 1.4 (``vars`` is the page's own map now)
    RECIPE_KEYS: ClassVar[dict[str, str]] = {
        f"fields[{k}]": f"vars[{k}]" for k in (*NUMBERS, *TIMES)
    }
    # i / o: the move starts / ends at the frame shown (for the chosen kind of move)
    _MARKS: ClassVar[dict[str, tuple[str, str | None]]] = {
        "punch": ("p_start", "p_end"),
        "keyframes": ("k_t0", "k_t1"),
        "pulse": ("u_time", None),
    }
    sourceChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self._info: ff.MediaInfo | None = None
        self._job: str | None = None
        self.src_var = StringVar()
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self.preview = Preview()
        self.pos_var = DoubleVar(0)
        self.mode_var = StringVar(MODES["punch"])
        self.kb_var = StringVar(KB["in"])
        self.ease_var = StringVar(EASES["smooth"])
        self.shake_var = DoubleVar(0.0)
        self.fields: dict[str, StringVar] = {k: StringVar(v) for k, v in NUMBERS.items()}
        self.moments: dict[str, Moment] = {}
        for key, value in TIMES.items():
            moment = Moment(
                value,
                source=lambda: self.src_row.path,
                here=lambda: float(self.pos_var.get()),
                on_change=self._changed,
            )
            self.moments[key] = moment
            self.fields[key] = moment.var
        for key in NUMBERS:
            self.fields[key].trace_add("write", lambda *_: self._changed())
        for var in (self.mode_var, self.kb_var, self.ease_var, self.shake_var):
            var.trace_add("write", lambda *_: self._changed())
        self.pos_var.trace_add("write", lambda *_: self.preview.show(float(self.pos_var.get())))
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9"))
        self.out_row = SaveBox(suggest=lambda: self.suggest_output(self.src_row.path, "zoom"))
        self.main_action = self._render

    # what the QML shows ────────────────────────────────────────────────────
    def _g_fields(self) -> dict[str, object]:
        return dict(self.fields)

    def _g_moments(self) -> dict[str, object]:
        return dict(self.moments)

    def _g_modes(self) -> list[dict[str, str]]:
        return [{"value": text, "text": text, "code": code} for code, text in MODES.items()]

    def _g_kbs(self) -> list[str]:
        return list(KB.values())

    def _g_eases(self) -> list[str]:
        return list(EASES.values())

    def _g_engine(self) -> str:
        return t("zoom.gpu_smoothest") if fl.vulkan_ok() else "CPU"

    def _g_length(self) -> float:
        return self._info.duration if self._info else 0.0

    fieldVars = Property("QVariantMap", _g_fields, constant=True)  # type: ignore[assignment]
    timeFields = Property("QVariantMap", _g_moments, constant=True)  # type: ignore[assignment]
    modeChoices = Property("QVariantList", _g_modes, constant=True)  # type: ignore[assignment]
    kbChoices = Property("QVariantList", _g_kbs, constant=True)  # type: ignore[assignment]
    easeChoices = Property("QVariantList", _g_eases, constant=True)  # type: ignore[assignment]
    engine = Property(str, _g_engine, constant=True)  # type: ignore[assignment]
    length = Property(float, _g_length, notify=sourceChanged)  # type: ignore[assignment]

    @Slot(result=str)
    def mode(self) -> str:
        return self._mode()

    # the window's i and o ──────────────────────────────────────────────────
    def _mark(self, which: int) -> None:
        name = self._MARKS.get(self._mode(), (None, None))[which]
        if name:
            self.fields[name].set(ff.format_time(float(self.pos_var.get())))

    def mark_in(self) -> None:
        self._mark(0)

    def mark_out(self) -> None:
        self._mark(1)

    # ── the move ────────────────────────────────────────────────────────────
    def _mode(self) -> str:
        return next((k for k, v in MODES.items() if v == self.mode_var.get()), "punch")

    def params(self, duration: float) -> dict[str, Any]:
        v = {k: str(var.get()).strip() for k, var in self.fields.items()}
        mode = self._mode()
        if mode == "punch":
            p = _punch(v)
        elif mode == "pulse":
            p = _pulse(v)
        elif mode == "kenburns":
            p = {
                "dir": next((k for k, x in KB.items() if x == self.kb_var.get()), "in"),
                "zoom": common.number(v["kb_zoom"], t("effects.zoom"), 1.01, 10),
            }
        else:
            p = _keyframes(v, duration)
        p["ease"] = next((k for k, x in EASES.items() if x == self.ease_var.get()), "smooth")
        return p

    def _exprs(self, duration: float) -> tuple[str, str, str]:
        """The move's zoom and point in view over time, with the shake on top."""
        exprs = zm.zoom_exprs(self._mode(), self.params(duration), duration)
        return zm.with_shake(exprs, float(self.shake_var.get()))

    def _source_changed(self, path: str) -> None:
        self._info = info = ff.try_probe(path)
        dur = info.duration if info else 0.0
        self.sourceChanged.emit()
        self.preview.load(path, dur, min(1.0, dur / 2))
        self.pos_var.set(min(1.0, dur / 2))
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "zoom"))
        self._changed()

    def _changed(self) -> None:
        if self._job is not None:
            ui.after_cancel(self._job)
        self._job = self.after(300, self._refresh)

    def _refresh(self) -> None:
        self._job = None
        info = self._info
        if info is None or not info.has_video:
            return
        try:
            exprs = self._exprs(info.duration)
        except ValueError:
            return
        self.preview.set_filter(
            zm.zoom_filter(
                exprs, common.even_size(info), frame_rate(info), gpu=False, supersample=False
            ),
            keep_time=True,
        )

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        try:
            exprs = self._exprs(info.duration)
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        out = common.output_for(self, self.out_row, src, "zoom")
        if not out:
            return
        size = common.even_size(info)
        gpu = fl.vulkan_ok()
        chain = zm.zoom_filter(
            exprs,
            size,
            frame_rate(info),
            gpu=gpu,
            pix_fmt="yuv420p10le" if self.encoder.ten_bit else "yuv420p",
            supersample=max(size) <= 1920,
        )
        common.render(
            self,
            RenderJob(
                src=src,
                info=info,
                out=out,
                chain=chain,
                name="Animated Zoom",
                pre_input=ff.VULKAN_DEVICE if gpu else (),
            ),
            encoder=self.encoder,
        )


def _punch(v: dict[str, str]) -> dict[str, Any]:
    num = common.number
    p: dict[str, Any] = {
        "start": ff.parse_time(v["p_start"] or "0"),
        "end": ff.parse_time(v["p_end"] or "0"),
        "zoom": num(v["p_zoom"], t("effects.zoom"), 1.01, 10),
        "x": num(v["p_x"], "X %", 0, 100),
        "y": num(v["p_y"], "Y %", 0, 100),
    }
    if p["end"] <= p["start"]:
        raise ValueError("The zoom must end after it starts.")
    return p


def _pulse(v: dict[str, str]) -> dict[str, Any]:
    num = common.number
    return {
        "time": ff.parse_time(v["u_time"] or "0"),
        "dur": num(v["u_dur"], t("intro_maker.length"), 0.05, 10),
        "zoom": num(v["u_zoom"], t("effects.zoom"), 1.01, 10),
        "x": num(v["u_x"], "X %", 0, 100),
        "y": num(v["u_y"], "Y %", 0, 100),
    }


def _keyframes(v: dict[str, str], duration: float) -> dict[str, Any]:
    num = common.number
    p: dict[str, Any] = {
        "from": (
            num(v["k_x0"], "X %", 0, 100),
            num(v["k_y0"], "Y %", 0, 100),
            num(v["k_z0"], t("effects.zoom"), 1, 10),
        ),
        "to": (
            num(v["k_x1"], "X %", 0, 100),
            num(v["k_y1"], "Y %", 0, 100),
            num(v["k_z1"], t("effects.zoom"), 1, 10),
        ),
        "t0": ff.parse_time(v["k_t0"] or "0"),
        "t1": ff.parse_time(v["k_t1"]) if v["k_t1"] else duration,
    }
    if p["t1"] <= p["t0"]:
        raise ValueError("The end time must be after the start time.")
    return p

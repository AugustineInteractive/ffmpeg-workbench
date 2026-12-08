"""gui/pages/visuals/speed_ramp/page.py - Speed Ramper

* Constant speed: 0.1x - 16x with pitch-preserving audio (or natural
  chipmunk / slow-voice pitch, or muted), and a choice of how slow-motion
  frames are made (duplicate, blend, or optical flow).
* Speed ramp: a smooth speed curve through any number of points, done in a
  single pass.  Video timestamps follow the exact integral of 1/speed and
  audio tempo follows the curve ten times per second, so picture and sound
  stay in sync.  Before the first point and after the last one the speed
  holds.
* Make it last (fit.py): the speed, or the whole ramp, set so the result
  lasts exactly as long as typed.
"""

from __future__ import annotations

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core import ui
from core.i18n import Choices, Labels, t
from core.ops import speed_ramp as sr_ops
from core.ops.shared import frame_rate
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import DoubleVar, StringVar
from gui.pages.visuals.speed_ramp.curve import curve
from gui.pages.visuals.speed_ramp.fit import FitLength

MIN_SPEED, MAX_SPEED = sr_ops.MIN_SPEED, sr_ops.MAX_SPEED
SLOWMO = Labels(
    "speed_ramp.slowmo",
    {
        "dup": "Duplicate frames (fast)",
        "blend": "Blend frames (smoother)",
        "flow": "Optical flow (smoothest, very slow)",
    },
)
AUDIO = Labels(
    "speed_ramp.audio",
    {
        "tempo": "Keep pitch",
        "pitch": "Natural pitch (chipmunk / deep)",
        "mute": "Mute",
    },
)
PRESETS = Choices(
    "speed_ramp.presets",
    {
        "Speed up in the middle": [(0.0, 1.0), (0.35, 1.0), (0.45, 4.0), (0.55, 4.0), (0.65, 1.0)],
        "Slow-mo in the middle": [(0.0, 1.0), (0.4, 1.0), (0.45, 0.3), (0.6, 0.3), (0.65, 1.0)],
        "Ramp up (1× → 4×)": [(0.0, 1.0), (0.8, 4.0)],
        "Ramp down (4× → 1×)": [(0.0, 4.0), (0.8, 1.0)],
        "Hit the beat (fast, slow, fast)": [
            (0.0, 3.0),
            (0.3, 3.0),
            (0.35, 0.4),
            (0.55, 0.4),
            (0.6, 3.0),
        ],
    },
)
QUICK = [
    (0.25, "¼×"),
    (0.5, "½×"),
    (0.75, "¾×"),
    (1.5, "1.5×"),
    (2.0, "2×"),
    (4.0, "4×"),
    (8.0, "8×"),
]


class SpeedRamperPage(Page):
    TOOL = ToolId.SPEED_RAMPER
    pointsChanged = Signal()  # a point added or taken away (the rows are made again)
    shownChanged = Signal()  # the curve, the result line, the audio choices

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.duration = 0.0
        #: the ramp's points: [time typed, speed typed]
        self.ramp_points: list[list[str]] = []
        self._job: str | None = None
        self._result = ""
        self._curve: dict[str, object] = {}
        self.src_var = StringVar()
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self.mode_var = StringVar("constant")
        self.speed_var = DoubleVar(2.0)
        self.preset_var = StringVar("")
        self.slowmo_var = StringVar(SLOWMO["dup"])
        self.audio_var = StringVar(AUDIO["tempo"])
        self.fit = FitLength(
            duration=lambda: self.duration,
            ramp=lambda: self.mode_var.get() == "ramp",
            set_speed=self._preset,
            points=self.parsed_points,
            set_speeds=self._set_ramp_speeds,
            warn=self._warn,
        )
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9", "prores", "dnxhr"))
        self.out_row = SaveBox(suggest=lambda: self.suggest_output(self.src_row.path, "speed"))
        self.mode_var.trace_add("write", lambda *_: self._on_mode())
        self.speed_var.trace_add("write", lambda *_: self._schedule())
        self._apply_preset("Speed up in the middle")
        self._on_mode()
        self.main_action = self._render

    # what the QML shows ────────────────────────────────────────────────────
    def _g_points(self) -> list[dict[str, str]]:
        return [{"time": tm, "speed": sp} for tm, sp in self.ramp_points]

    def _g_presets(self) -> list[str]:
        return list(PRESETS)

    def _g_quick(self) -> list[dict[str, object]]:
        return [{"value": v, "text": label} for v, label in QUICK]

    def _g_slowmo(self) -> list[str]:
        return list(SLOWMO.values())

    def _g_audio(self) -> list[str]:
        if self.mode_var.get() == "ramp":
            return [AUDIO["tempo"], AUDIO["mute"]]
        return list(AUDIO.values())

    def _g_result(self) -> str:
        return self._result

    def _g_curve(self) -> dict[str, object]:
        return self._curve

    points = Property("QVariantList", _g_points, notify=pointsChanged)  # type: ignore[assignment]
    presetChoices = Property("QVariantList", _g_presets, constant=True)  # type: ignore[assignment]
    quickSpeeds = Property("QVariantList", _g_quick, constant=True)  # type: ignore[assignment]
    slowmoChoices = Property("QVariantList", _g_slowmo, constant=True)  # type: ignore[assignment]
    audioChoices = Property("QVariantList", _g_audio, notify=shownChanged)  # type: ignore[assignment]
    result = Property(str, _g_result, notify=shownChanged)  # type: ignore[assignment]
    graph = Property("QVariantMap", _g_curve, notify=shownChanged)  # type: ignore[assignment]

    @Slot()
    def addPoint(self) -> None:
        self._add_point()
        self.pointsChanged.emit()

    @Slot(int)
    def removePoint(self, index: int) -> None:
        if 0 <= index < len(self.ramp_points):
            del self.ramp_points[index]
            self.pointsChanged.emit()
            self._schedule()

    @Slot(int, str, str)
    def editPoint(self, index: int, time_text: str, speed_text: str) -> None:
        """A point's time and speed as typed (the rows stay as they are)."""
        if 0 <= index < len(self.ramp_points):
            self.ramp_points[index] = [time_text, speed_text]
            self._schedule()

    @Slot()
    def presetChosen(self) -> None:
        self._apply_preset()

    @Slot(float)
    def quickSpeed(self, value: float) -> None:
        self._preset(value)

    # ── points ──────────────────────────────────────────────────────────────
    def _preset(self, value: float) -> None:
        self.speed_var.set(value)
        self._schedule()

    def _add_point(self, at: float | None = None, speed: float = 1.0) -> None:
        if at is None:
            last = self.ramp_points[-1][0] if self.ramp_points else "0"
            try:
                at = ff.parse_time(last) + 1.0
            except ValueError:
                at = 0.0
        self.ramp_points.append([f"{at:.2f}", f"{speed:g}"])
        self._schedule()

    def _apply_preset(self, name: str | None = None) -> None:
        name = name or self.preset_var.get()
        if name not in PRESETS:
            return
        self.ramp_points.clear()
        dur = self.duration or 10.0
        for frac, speed in PRESETS[name]:
            self._add_point(frac * dur, speed)
        self.pointsChanged.emit()

    def parsed_points(self) -> list[tuple[float, float]]:
        """[(time, speed)] from the rows; raises ValueError with a clear message."""
        pts: list[tuple[float, float]] = []
        for i, (time_text, speed_text) in enumerate(self.ramp_points, 1):
            try:
                tm = ff.parse_time(time_text)
            except ValueError:
                raise ValueError(f"Point {i}: '{time_text}' is not a time.") from None
            sp = common.number(speed_text, t("speed_ramp.point_i_speed", i=i), MIN_SPEED, MAX_SPEED)
            pts.append((tm, sp))
        if not pts:
            raise ValueError("Add at least one point.")
        return pts

    def _set_ramp_speeds(self, speeds: list[float]) -> None:
        for point, speed in zip(self.ramp_points, speeds, strict=True):
            point[1] = f"{speed:.6g}"
        self.pointsChanged.emit()
        self._schedule()

    def _warn(self, text: str) -> None:
        dialogs.showwarning(t("common.warning"), text)

    # ── display ─────────────────────────────────────────────────────────────
    def _on_mode(self) -> None:
        if self.mode_var.get() == "ramp" and self.audio_var.get() == AUDIO["pitch"]:
            self.audio_var.set(AUDIO["tempo"])
        self._schedule()

    def _source_changed(self, path: str) -> None:
        info = ff.try_probe(path)
        old = self.duration
        self.duration = info.duration if info else 0.0
        if self.duration and old != self.duration and self.preset_var.get() in PRESETS:
            self._apply_preset()
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "speed"))
        self._schedule()

    def _schedule(self) -> None:
        if self._job is not None:
            ui.after_cancel(self._job)
        self._job = self.after(120, self._refresh)

    def _refresh(self) -> None:
        self._job = None
        self._result = self._result_line()
        try:
            pts = sr_ops.normalise_points(self.parsed_points(), self.duration or 10.0)
            self._curve = curve(pts, self.duration or 10.0)
        except ValueError:
            self._curve = {}
        self.shownChanged.emit()

    def _result_line(self) -> str:
        dur = self.duration
        if not dur:
            return ""
        try:
            if self.mode_var.get() == "constant":
                new = dur / max(float(self.speed_var.get()), MIN_SPEED)
            else:
                new = sr_ops.output_duration(sr_ops.normalise_points(self.parsed_points(), dur))
        except ValueError as exc:
            return f"⚠ {exc}"
        return t(
            "speed_ramp.result_new_source_dur", new=ff.format_time(new), dur=ff.format_time(dur)
        )

    # ── render ──────────────────────────────────────────────────────────────
    def _plan(self, dur: float) -> tuple[float, list[sr_ops.Point] | None, float] | None:
        """(speed, the ramp's points or None, the new length); None having said why."""
        try:
            if self.mode_var.get() == "constant":
                speed = float(self.speed_var.get())
                if not MIN_SPEED <= speed <= MAX_SPEED:
                    raise ValueError(f"Speed must be between {MIN_SPEED}× and {MAX_SPEED}×.")
                return speed, None, dur / speed
            points = sr_ops.normalise_points(self.parsed_points(), dur)
            return 1.0, points, sr_ops.output_duration(points)
        except ValueError as exc:
            self._warn(str(exc))
            return None

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        plan = self._plan(info.duration)
        if plan is None:
            return
        speed, points, new_dur = plan
        out = common.output_for(self, self.out_row, src, "speed")
        if not out:
            return
        audio_mode = next((k for k, v in AUDIO.items() if v == self.audio_var.get()), "tempo")
        container = common.container_of(out)
        spec = sr_ops.Speed(
            points=points,
            speed=speed,
            slowmo=next((k for k, v in SLOWMO.items() if v == self.slowmo_var.get()), "dup"),
            rate=frame_rate(info),
            keep_pitch=audio_mode != "pitch",
            audio=info.has_audio and audio_mode != "mute",
            sample_rate=int(info.require_audio().sample_rate or 48000) if info.has_audio else 48000,
        )
        if points is None:
            self.log_line(
                t("speed_ramp.speed_speed_g_new_dur", speed=speed, new_dur=ff.format_time(new_dur))
            )
        else:
            self.log_line(
                t(
                    "speed_ramp.speed_ramp_through_points_points_new_dur",
                    points=len(points),
                    new_dur=ff.format_time(new_dur),
                )
            )
        job = sr_ops.SpeedJob(
            src=src,
            speed=spec,
            engine=sr_ops.tempo_engine(),
            venc=self.encoder.video_encode(container),
            container=container,
            duration=new_dur,
        )
        common.queue_job(
            self,
            common.Job(name="Speed Ramper", out=out, work=job.run, duration=new_dur, inputs=[src]),
        )

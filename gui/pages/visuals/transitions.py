"""gui/pages/visuals/transitions.py - Transition Studio

One cut between two clips, done with care: pick any of FFmpeg's 50+
transitions by family, its length and the audio crossfade curve, preview
just the seconds around the cut, then render.  Clips of different sizes,
frame rates, formats or without sound are normalised automatically (the
same engine as the Crossfader, which joins many clips at once).
"""

from __future__ import annotations

import os
import shutil
import tempfile

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core import tasks
from core.i18n import Choices, Labels, t
from core.ops import crossfader as xf
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.preview import Preview
from gui.kit.time_fields import Moment
from gui.kit.var import BooleanVar, StringVar

FAMILIES = Choices(
    "transitions.families",
    {
        "Dissolves": [
            ("fade", "Fade"),
            ("dissolve", "Dissolve"),
            ("fadeblack", "Through black"),
            ("fadewhite", "Through white"),
            ("fadegrays", "Through grey"),
            ("fadefast", "Fast fade"),
            ("fadeslow", "Slow fade"),
        ],
        "Wipes": [
            ("wipeleft", "Wipe left"),
            ("wiperight", "Wipe right"),
            ("wipeup", "Wipe up"),
            ("wipedown", "Wipe down"),
            ("wipetl", "Wipe to top-left"),
            ("wipetr", "Wipe to top-right"),
            ("wipebl", "Wipe to bottom-left"),
            ("wipebr", "Wipe to bottom-right"),
            ("radial", "Clock wipe"),
        ],
        "Slides & pushes": [
            ("slideleft", "Slide left"),
            ("slideright", "Slide right"),
            ("slideup", "Slide up"),
            ("slidedown", "Slide down"),
            ("coverleft", "Cover left"),
            ("coverright", "Cover right"),
            ("revealleft", "Reveal left"),
            ("revealright", "Reveal right"),
        ],
        "Shapes": [
            ("circleopen", "Circle open"),
            ("circleclose", "Circle close"),
            ("circlecrop", "Circle crop"),
            ("rectcrop", "Rectangle crop"),
            ("vertopen", "Doors open (vertical)"),
            ("horzopen", "Doors open (horizontal)"),
            ("diagtl", "Diagonal"),
        ],
        "Stylised": [
            ("smoothleft", "Smooth left"),
            ("smoothright", "Smooth right"),
            ("pixelize", "Pixelate"),
            ("hblur", "Blur"),
            ("zoomin", "Zoom in"),
            ("distance", "Distance"),
            ("squeezeh", "Squeeze"),
            ("hlslice", "Slices"),
            ("hlwind", "Wind"),
        ],
    },
)
CURVES = Labels(
    "transitions.curves",
    {
        "tri": "Linear",
        "qsin": "Smooth (quarter sine)",
        "hsin": "Smooth (half sine)",
        "exp": "Exponential",
        "log": "Logarithmic",
    },
)


LENGTHS = ["0.3", "0.5", "0.75", "1.0", "1.5", "2.0", "3.0"]


class TransitionStudioPage(Page):
    TOOL = ToolId.TRANSITION_STUDIO
    chosenChanged = Signal()
    previewChanged = Signal()
    previewReady = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self._preview_dir: str | None = None
        self._chosen = 0
        self._making = False
        self.src_var = StringVar()
        self.a_row = FileBox(self.src_var, on_change=self._a_chosen)
        self.b_row = FileBox()
        self.family_var = StringVar(FAMILIES.label("Dissolves"))
        self.dur_var = StringVar("1.0")
        self.freeze_var = BooleanVar(False)
        self.audio_var = StringVar("normal")
        self.curve_var = StringVar(CURVES["tri"])
        self.a_until = Moment(source=lambda: self.a_row.path)
        self.b_from = Moment(source=lambda: self.b_row.path)
        self.cut_preview = Preview()
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9"))
        self.out_row = SaveBox(suggest=lambda: self.suggest_output(self.a_row.path, "transition"))
        self.family_var.trace_add("write", lambda *_: self._family_changed())
        self.main_action = self._render

    @property
    def src_row(self) -> FileBox:
        return self.a_row

    # what the QML shows ────────────────────────────────────────────────────
    def _g_families(self) -> list[str]:
        return list(FAMILIES)

    def _g_items(self) -> list[str]:
        return [label for _key, label in FAMILIES.get(self.family_var.get(), [])]

    def _g_chosen(self) -> int:
        return self._chosen

    def _g_curves(self) -> list[str]:
        return list(CURVES.values())

    def _g_lengths(self) -> list[str]:
        return LENGTHS

    def _g_making(self) -> bool:
        return self._making

    familyChoices = Property("QVariantList", _g_families, constant=True)  # type: ignore[assignment]
    transitions = Property("QVariantList", _g_items, notify=chosenChanged)  # type: ignore[assignment]
    chosen = Property(int, _g_chosen, notify=chosenChanged)  # type: ignore[assignment]
    curveChoices = Property("QVariantList", _g_curves, constant=True)  # type: ignore[assignment]
    lengths = Property("QVariantList", _g_lengths, constant=True)  # type: ignore[assignment]
    making = Property(bool, _g_making, notify=previewChanged)  # type: ignore[assignment]

    @Slot(int)
    def choose(self, index: int) -> None:
        self._chosen = max(0, min(index, len(FAMILIES[self.family_var.get()]) - 1))
        self.chosenChanged.emit()

    @Slot()
    def preview(self) -> None:
        self._preview()

    # ── behaviour ───────────────────────────────────────────────────────────
    def _a_chosen(self, path: str) -> None:
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "transition"))

    def _family_changed(self) -> None:
        self._chosen = 0
        self.chosenChanged.emit()

    def _transition(self) -> str:
        items = FAMILIES[self.family_var.get()]
        return items[min(self._chosen, len(items) - 1)][0]

    def _settings(self) -> tuple[list[xf.Clip], float, str]:
        a, b = self.a_row.path, self.b_row.path
        for path, what in ((a, "First clip"), (b, "Second clip")):
            if not path or not os.path.isfile(path):
                raise ValueError(f"{what}: choose a video file.")
        T = common.number(self.dur_var.get(), t("intro_maker.length"), 0.04, 30)
        ends, starts = t("transitions.first_clip_ends"), t("transitions.second_clip_starts")
        first, second = xf.Clip.from_info(ff.probe(a)), xf.Clip.from_info(ff.probe(b))
        clips = [
            self._part(first, None, self.a_until.seconds(name=ends), ends),
            self._part(second, self.b_from.seconds(name=starts), None, starts),
        ]
        problem = xf.validate(clips, T, self.freeze_var.get())
        if problem:
            raise ValueError(problem)
        curve = next((k for k, v in CURVES.items() if v == self.curve_var.get()), "tri")
        return clips, T, curve

    @staticmethod
    def _part(clip: xf.Clip, start: float | None, end: float | None, what: str) -> xf.Clip:
        """*clip* from *start* to *end*; a ValueError says which box is wrong (*what*)."""
        try:
            return clip.part(start, end)
        except ValueError as exc:
            raise ValueError(f"{what}: {exc}") from exc

    # ── preview: only the seconds around the cut, small and fast ────────────
    def _preview(self) -> None:
        try:
            clips, T, curve = self._settings()
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        self.cut_preview.clear()
        if self._preview_dir:
            shutil.rmtree(self._preview_dir, ignore_errors=True)
        self._preview_dir = tmp = tempfile.mkdtemp(prefix="wme_transition_")
        trans, freeze, audio = self._transition(), self.freeze_var.get(), self.audio_var.get()
        self._set_making(True)

        def make() -> str:
            fade = xf.Crossfade(T, [trans], freeze, audio, curve)
            return xf.preview_cut(clips, fade, tmp)

        def done(path: str) -> None:
            self._set_making(False)
            self.cut_preview.load(path, at=0.0)
            self.previewReady.emit()

        def failed(exc: BaseException) -> None:
            self._set_making(False)
            dialogs.showerror(
                t("common.error"), t("transitions.the_preview_could_not_be_made_exc", exc=exc)
            )

        tasks.submit(make, on_done=done, on_error=failed, name="TransitionPreview")

    def _set_making(self, on: bool) -> None:
        self._making = on
        self.previewChanged.emit()

    def on_hide(self) -> None:
        super().on_hide()
        self.cut_preview.stop()

    def on_app_closing(self) -> None:
        self.cut_preview.clear()
        if self._preview_dir:
            shutil.rmtree(self._preview_dir, ignore_errors=True)

    # ── render ──────────────────────────────────────────────────────────────
    def _render(self) -> None:
        try:
            clips, T, curve = self._settings()
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        out = common.output_for(
            self, self.out_row, clips[0].path, "transition", inputs=[clips[1].path]
        )
        if not out:
            return
        venc = self.encoder.video_encode(common.container_of(out))
        fade = xf.Crossfade(
            T, [self._transition()], self.freeze_var.get(), self.audio_var.get(), curve
        )
        argv, secs = xf.build_command(clips, out, fade, venc=venc)
        self.log_line(
            t(
                "transitions.transition_t_g_s_secs_total",
                transition=self._transition(),
                t=T,
                secs=ff.format_time(secs),
            )
        )
        self.run_ffmpeg(
            argv,
            on_done=lambda rc: self.show_result(rc, out),
            duration=secs,
            output=out,
            inputs=[c.path for c in clips],
            name="Transition Studio",
        )

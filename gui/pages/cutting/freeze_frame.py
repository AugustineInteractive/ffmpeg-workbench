"""gui/pages/cutting/freeze_frame.py - Freeze Frame

Hold a frame: insert a freeze in the middle of a clip (picture pauses,
sound pauses with it or keeps playing), extend the end with the last frame,
or export just the frozen moment as a clip.  Optional flash, black-and-
white and caption while frozen - the classic "record scratch" moment.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import replace
from typing import Any

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core.i18n import Labels, t, t_or
from core.ops import freeze_frame as fz
from core.ops.shared import RenderJob, encoded_audio
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.preview import Preview
from gui.kit.time_fields import Moment, fps_of
from gui.kit.timeline import TimeRange
from gui.kit.var import BooleanVar, DoubleVar, StringVar

MODE_NAMES = Labels(
    "freeze_frame.modes",
    {
        "insert": "Insert a freeze",
        "end": "Freeze the ending",
        "only": "Freeze only",
    },
)
MODE_BLURBS = Labels(
    "freeze_frame.mode_blurbs",
    {
        "insert": "Pause the picture at the chosen moment, then carry on.",
        "end": "Hold the last frame at the end of the clip.",
        "only": "Export just the frozen moment as a still clip.",
    },
)


def modes() -> list[tuple[str, str, str]]:
    """(code, name, what it does) for each mode, in the language in force."""
    return [(k, MODE_NAMES[k], MODE_BLURBS[k]) for k in MODE_NAMES]


AUDIO = Labels(
    "freeze_frame.audio",
    {
        "pause": "Sound pauses during the freeze",
        "continue": "Sound keeps playing",
        "mute": "No sound",
    },
)


class FreezeFramePage(Page):
    TOOL = ToolId.FREEZE_FRAME
    momentsChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self._info: ff.MediaInfo | None = None
        self.preview = Preview()
        self.timeline = TimeRange(on_change=self._moved, show_handles=False)
        self.pos_var = DoubleVar(0.0)
        self.mode_var = StringVar("insert")
        self.at = Moment("0", source=self._source, here=self._here)
        self.hold_var = StringVar("2")
        self.more_var = StringVar("")
        self.audio_var = StringVar(AUDIO["pause"])
        self.flash_var = BooleanVar(False)
        self.mono_var = BooleanVar(False)
        self.caption_var = StringVar()
        self.zoom_var = DoubleVar(0.0)
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9"))
        self.out_row = SaveBox(suggest=self._suggest)
        self.more_var.trace_add("write", lambda *_: self.momentsChanged.emit())
        self.at.var.trace_add("write", lambda *_: self.momentsChanged.emit())
        self.main_action = self._render

    def _source(self) -> str:
        return self.src_row.path

    def _here(self) -> float:
        return self.timeline.get_playhead()

    def _suggest(self) -> str:
        return self.suggest_output(self.src_row.path, "freeze")

    def transport(self) -> TimeRange:
        return self.timeline

    # what the QML shows ────────────────────────────────────────────────────
    def _g_modes(self) -> list[dict[str, Any]]:
        return [{"value": k, "text": name, "blurb": blurb} for k, name, blurb in modes()]

    def _g_audio(self) -> list[str]:
        return list(AUDIO.values())

    def _moments(self) -> list[float]:
        return fz.parse_moments(self.more_var.get())

    def _g_moments(self) -> str:
        text = ", ".join(ff.format_time(m) for m in self._moments())
        return text or t("freeze_frame.no_more_moments")

    def _g_marks(self) -> list[float]:
        marks = list(self._moments())
        try:
            at = self.at.seconds(None)
        except ValueError:
            at = None
        return [*marks, at] if at is not None else marks

    modeChoices = Property("QVariantList", _g_modes, constant=True)  # type: ignore[assignment]
    audioChoices = Property("QVariantList", _g_audio, constant=True)  # type: ignore[assignment]
    momentsText = Property(str, _g_moments, notify=momentsChanged)  # type: ignore[assignment]
    marks = Property("QVariantList", _g_marks, notify=momentsChanged)  # type: ignore[assignment]

    @Slot()
    def addMoment(self) -> None:
        self._add_moment()

    @Slot()
    def clearMoments(self) -> None:
        self.more_var.set("")

    # ────────────────────────────────────────────────────────────────────────
    def _add_moment(self) -> None:
        """The moment in "At" joins the list (each moment once)."""
        try:
            at = self.at.seconds(0.0, "At") or 0.0
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        self.mode_var.set("insert")  # more than one freeze is inserted freezes
        self.more_var.set(fz.join_moments([*self._moments(), at]))

    def _source_changed(self, path: str) -> None:
        self._info = ff.try_probe(path)
        dur = self._info.duration if self._info else 0.0
        self.timeline.set_duration(dur, fps_of(path))
        self.preview.load(path, dur, dur / 2)
        self.timeline.seek(dur / 2)
        if not self.out_row.path:
            self.out_row.set(self._suggest())

    def _moved(self, _start: float, _end: float, pos: float) -> None:
        self.pos_var.set(pos)
        self.at.set(pos)
        self.preview.show(pos)

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        dur = info.duration
        try:
            at = self.at.seconds(0.0, "At") or 0.0
            hold = common.number(self.hold_var.get(), t("freeze_frame.hold_for"), 0.04, 600)
            if not 0 <= at < dur:
                raise ValueError(t("freeze_frame.inside_clip", end=ff.format_time(dur)))
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        out = common.output_for(self, self.out_row, src, "freeze")
        if not out:
            return
        audio_mode = next((k for k, v in AUDIO.items() if v == self.audio_var.get()), "pause")
        freeze = fz.Freeze(
            mode=self.mode_var.get(),
            at=at,
            hold=hold,
            audio_mode=audio_mode,
            flash=self.flash_var.get(),
            mono=self.mono_var.get(),
            zoom=float(self.zoom_var.get()) / 100,
            more=tuple(m for m in self._moments() if 0 <= m < dur),
        )
        work_dir = None
        if self.caption_var.get().strip():
            from core.paths import temp_dir

            work_dir = temp_dir("freeze_")
            starts = [a for a, _b in freeze.windows(dur)]
            sc = fz.caption_script(self.caption_var.get(), common.even_size(info), starts, hold)
            freeze = replace(freeze, caption_ass=sc.write(os.path.join(work_dir, "caption.ass")))
        graph, total, audio_out = fz.freeze_graph(
            freeze, dur, has_audio=info.has_audio, size=common.even_size(info)
        )
        audio = encoded_audio(common.container_of(out), audio_out)

        def done(rc: int) -> None:
            if work_dir:
                shutil.rmtree(work_dir, ignore_errors=True)
            self.show_result(rc, out)

        common.render(
            self,
            RenderJob(
                src=src,
                info=info,
                out=out,
                graph=graph,
                name=t_or("tab.freeze_frame", "Freeze Frame"),
                audio=audio,
                duration=total,
            ),
            encoder=self.encoder,
            on_done=done,
        )

"""Crossfader: the page

Join up to 20 clips with smooth video transitions (xfade) and audio crossfades
(acrossfade) in a single FFmpeg pass.  Clips of different sizes, frame rates,
aspect ratios and sample rates are normalised to the first clip; clips without
sound get matching silence.  "Overlap" transitions eat into both clips;
"Freeze" holds the last/first frame so no action is lost.  A quick
low-resolution preview renders the transitions and plays them in the page.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from typing import Any, ClassVar

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import ffmpeg as ff
from core.drop_route import from_uri
from core.i18n import Labels, t
from core.ops import transitions as tr
from core.ops.crossfader import TRANS_DEFAULT, Clip
from core.tools import ToolId
from gui.kit import dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.page import Job, Page, SaveBox
from gui.kit.preview import Preview
from gui.kit.var import BooleanVar, StringVar
from gui.kit.widgets import pick_other
from gui.pages.cutting.crossfader import render
from gui.pages.cutting.crossfader.rows import ClipRow, FadeEnds

#: every transition (core/ops/transitions.py), by its name
TRANSITIONS = list(tr.LABELS)
AUDIO_CURVES = ["tri", "qsin", "hsin", "esin", "log", "ipar", "qua", "cub", "squ", "cbr", "par", "exp"]  # fmt: skip
MAX_CLIPS = 20

AUDIO_MODES = Labels(
    "crossfader.audio",
    {"none": "No Audio", "normal": "Normal Audio", "hq": "HQ Audio"},
)


def _dropped(url: Any) -> str:
    """A dropped file's path."""
    if hasattr(url, "isLocalFile") and url.isLocalFile():
        return str(url.toLocalFile())
    return from_uri(url.toString() if hasattr(url, "toString") else str(url))


class CrossfaderPage(Page):
    TOOL = ToolId.CROSSFADER
    #: the output box's text has always been saved as out_var
    RECIPE_KEYS: ClassVar[dict[str, str]] = {"out_row.var": "out_var"}
    accepted_kinds: ClassVar[tuple[str, ...]] = ("video",)
    rowsChanged = Signal()
    summaryChanged = Signal()
    previewReady = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.clip_rows: list[ClipRow] = []
        self._summary = ("", False)
        self.audio_curve_var = StringVar("tri")
        self.trans_dur_var = StringVar("1.0")
        self.trans_type_var = StringVar(TRANS_DEFAULT)
        self.per_clip_trans = BooleanVar(False)
        self.trans_behavior_var = StringVar("overlap")
        self.transition = FadeEnds()
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9"), default_quality="high")
        self.audio_var = StringVar(AUDIO_MODES["normal"])
        self.out_row = SaveBox(suggest=self._suggest)
        self.preview = Preview()
        self.preview_job = Job(self.cancel_render)
        self.trans_type_var.trace_add("write", lambda *_: self._apply_global_trans())
        for var in (self.trans_dur_var, self.trans_behavior_var):
            var.trace_add("write", lambda *_: self._update_summary())
        self._add_clip_row()
        self._add_clip_row()
        self.main_action = self._start_render

    @property
    def out_var(self) -> StringVar:
        return self.out_row.var

    @property
    def clip_data(self) -> list[Clip | None]:
        return [r.clip for r in self.clip_rows]

    def _suggest(self) -> str:
        clips = self.clips()
        return self.suggest_output(clips[0].path, "crossfaded", ".mp4") if clips else ""

    # ── what the QML shows ──────────────────────────────────────────────────
    def _g_rows(self) -> list[QObject]:
        return list(self.clip_rows)

    def _g_summary(self) -> str:
        return self._summary[0]

    def _g_problem(self) -> bool:
        return self._summary[1]

    def _g_ready(self) -> bool:
        return len(self.clips()) >= 2

    rows = Property("QVariantList", _g_rows, notify=rowsChanged)  # type: ignore[assignment]
    summary = Property(str, _g_summary, notify=summaryChanged)  # type: ignore[assignment]
    problem = Property(bool, _g_problem, notify=summaryChanged)  # type: ignore[assignment]
    ready = Property(bool, _g_ready, notify=summaryChanged)  # type: ignore[assignment]
    transitionChoices = Property("QVariantList", lambda _s: TRANSITIONS, constant=True)  # type: ignore[assignment]
    curveChoices = Property("QVariantList", lambda _s: AUDIO_CURVES, constant=True)  # type: ignore[assignment]
    audioChoices = Property("QVariantList", lambda _s: list(AUDIO_MODES.values()), constant=True)  # type: ignore[assignment]
    maxClips = Property(int, lambda _s: MAX_CLIPS, constant=True)  # type: ignore[assignment]

    @Slot(str)
    def act(self, what: str) -> None:
        actions: dict[str, Callable[[], object]] = {
            "add": self._add_clip_row,
            "many": self._add_many,
            "surprise": self._surprise,
            "preview": self._start_preview,
        }
        actions[what]()

    def _g_ends(self) -> QObject:
        return self.transition.ends_var

    transitionEnds = Property(QObject, _g_ends, constant=True)  # type: ignore[assignment]

    @Slot(QObject, "QVariantList")
    def dropOn(self, row: QObject, urls: Sequence[Any]) -> None:
        """A file dropped on a clip's row."""
        if isinstance(row, ClipRow) and urls:
            row.var.set(_dropped(urls[0]))
            self._on_entry_update(row)

    @Slot(float, float)
    def streamRange(self, start: float, end: float) -> None:
        self.preview.play(seconds=max(0.1, end - start), loop=False)

    @Slot(QObject, str)
    def rowAct(self, row: QObject, what: str) -> None:
        if not isinstance(row, ClipRow) or row not in self.clip_rows:
            return
        if what == "browse":
            self._browse_clip(row)
        elif what == "typed":
            self._on_entry_update(row)
        elif what == "remove":
            self._remove_clip(row)
        else:
            self._move_clip(row, -1 if what == "up" else 1)

    # ── clip rows ───────────────────────────────────────────────────────────
    def _add_clip_row(self, path: str = "") -> ClipRow | None:
        if len(self.clip_rows) >= MAX_CLIPS:
            return None
        row = ClipRow(path, self.trans_type_var.get())
        self.clip_rows.append(row)
        self._renumber()
        if path:
            self._on_entry_update(row)
        return row

    def _add_many(self) -> None:
        for p in dialogs.ask_open_many("video", title=t("crossfader.add_clip")):
            self.load_file(p)

    def _remove_clip(self, row: ClipRow) -> None:
        if len(self.clip_rows) <= 2:
            row.clear()
        else:
            self.clip_rows.remove(row)
            self._renumber()
        self._update_summary()

    def _move_clip(self, row: ClipRow, direction: int) -> None:
        idx = self.clip_rows.index(row)
        new = idx + direction
        if 0 <= new < len(self.clip_rows):
            self.clip_rows[idx], self.clip_rows[new] = self.clip_rows[new], self.clip_rows[idx]
            self._renumber()
            self._update_summary()

    def _renumber(self) -> None:
        for i, r in enumerate(self.clip_rows):
            r.set_number(i + 1)
        self.rowsChanged.emit()

    def _apply_global_trans(self) -> None:
        for r in self.clip_rows:
            r.trans_var.set(self.trans_type_var.get())

    def _surprise(self) -> None:
        self.trans_type_var.set(pick_other(TRANSITIONS, self.trans_type_var.get()))

    def _browse_clip(self, row: ClipRow) -> None:
        path = dialogs.ask_open("video", title=t("crossfader.add_clip"))
        if path:
            row.var.set(path)
            self._on_entry_update(row)

    def load_file(self, path: str) -> bool:
        """Drag-and-drop / File > Open: fill the first empty row or add one."""
        for row in self.clip_rows:
            if not row.var.get().strip():
                row.var.set(path)
                self._on_entry_update(row)
                return True
        return self._add_clip_row(path) is not None

    def _on_entry_update(self, row: ClipRow) -> None:
        if not row.read():
            return
        if row is self.clip_rows[0] and row.clip and not self.out_var.get().strip():
            self.out_var.set(self.suggest_output(row.clip.path, "crossfaded", ".mp4"))
        self._update_summary()

    # ── state ───────────────────────────────────────────────────────────────
    def clips(self) -> list[Clip]:
        return [r.clip for r in self.clip_rows if r.clip is not None]

    def transitions(self) -> list[str]:
        rows = [r for r in self.clip_rows if r.clip is not None]
        if self.per_clip_trans.get():
            return [r.trans_var.get() for r in rows[1:]]
        return [self.trans_type_var.get()] * max(0, len(rows) - 1)

    def transition_length(self) -> float | None:
        try:
            return float(str(self.trans_dur_var.get()).replace(",", "."))
        except ValueError:
            return None

    def audio_mode(self) -> str:
        return AUDIO_MODES.code_of(self.audio_var.get(), "normal")

    def _update_summary(self) -> None:
        self._summary = render.summary(self)
        self.summaryChanged.emit()

    # ── rendering ───────────────────────────────────────────────────────────
    def _start_render(self) -> None:
        clips = self.clips()
        if len(clips) < 2:
            dialogs.showwarning(t("common.warning"), t("crossfader.need_two"))
            return
        out = self.out_var.get().strip() or self._suggest()
        out = self.confirm_output(out, [c.path for c in clips])
        if not out:
            return
        self.out_var.set(out)
        built = render.prepare(self, out)
        if not built:
            return
        cmd, seconds = built
        self.log_line(
            t(
                "crossfader.rendering_clips_clips_out_seconds_label",
                clips=len(clips),
                out=os.path.basename(out),
                seconds=ff.format_time(seconds, ms=False),
                label=self.encoder.video_encode().label,
            )
        )
        self.run_ffmpeg(
            cmd,
            on_done=lambda rc: self.show_result(rc, out),
            duration=seconds,
            output=out,
            inputs=[c.path for c in clips],
            name="Crossfader",
        )

    def _start_preview(self) -> None:
        if len(self.clips()) < 2 or self.preview_job.busy:
            return
        from core.paths import temp_dir

        out = os.path.join(temp_dir("crossfade_preview_"), "preview.mp4")
        built = render.prepare(self, out, preview=True)
        if not built:
            return
        cmd, seconds = built

        def done(rc: int) -> None:
            if rc == 0:
                self.preview.load(out)
                self.previewReady.emit()
            else:
                self.show_result(rc, out)

        self.run_ffmpeg(
            cmd,
            on_done=done,
            btn=self.preview_job,
            duration=seconds,
            output=out,
            name="Crossfader preview",
        )

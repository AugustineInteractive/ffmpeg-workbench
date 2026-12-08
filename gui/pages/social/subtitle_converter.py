"""gui/pages/social/subtitle_converter.py - Subtitle Converter

Turn a subtitle file - or a text subtitle track inside a video - into SRT,
WebVTT, ASS or LRC (song lyrics), whatever it was written in.  Optionally
move every line earlier or later, or fix subtitles made for another frame
rate (23.976 ↔ 25 and friends).  The work is in core/ops/subconvert.py.
"""

from __future__ import annotations

import os

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core.i18n import Labels, t
from core.ops import subconvert as sc
from core.queue_manager import TaskContext
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import BooleanVar, StringVar

FORMAT_LABELS = Labels(
    "subtitle_converter.formats",
    {
        "srt": "SRT (works almost everywhere)",
        "vtt": "WebVTT (web players, YouTube)",
        "ass": "ASS (styled subtitles)",
        "lrc": "LRC (song lyrics)",
    },
)
RATE_FIXES = Labels(
    "subtitle_converter.rate_fixes",
    {
        "none": "No change",
        "23.976_to_25": "Made for 23.976 fps, video is 25",
        "25_to_23.976": "Made for 25 fps, video is 23.976",
        "24_to_25": "Made for 24 fps, video is 25",
        "25_to_24": "Made for 25 fps, video is 24",
        "23.976_to_24": "Made for 23.976 fps, video is 24",
        "24_to_23.976": "Made for 24 fps, video is 23.976",
    },
)


class _SubtitleSave(SaveBox):
    """The output box: its Choose… dialog offers the chosen format's extension."""

    def __init__(self, page: SubtitleConverterPage) -> None:
        super().__init__(kind="subtitle", ext=".srt", suggest=page.suggest)
        self._page = page

    @Slot()
    def browse(self) -> None:
        current = self.path or self._page.suggest()
        path = dialogs.ask_save(current, kind="subtitle", defaultextension=self._page.ext())
        if path:
            self.set(path)


class SubtitleConverterPage(Page):
    TOOL = ToolId.SUBTITLE_CONVERTER
    accepted_kinds = ("subtitle", "video")
    tracksChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        #: (label, stream index) of a video's text tracks
        self.tracks: list[tuple[str, int]] = []
        self._note = ""
        self.src_row = FileBox(self.src_var, kind="subtitle_source", on_change=self._source_changed)
        self.track_var = StringVar()
        self.fmt_var = StringVar("srt")
        self.shift_var = StringVar("0")
        self.rate_var = StringVar(RATE_FIXES["none"])
        self.clean_var = BooleanVar(False)
        self.out_row = _SubtitleSave(self)
        self.fmt_var.trace_add("write", lambda *_: self._fmt_changed())
        self.main_action = self._convert

    # what the QML shows ────────────────────────────────────────────────────
    def _g_formats(self) -> list[dict[str, str]]:
        return [{"value": code, "text": label} for code, label in FORMAT_LABELS.items()]

    def _g_rates(self) -> list[str]:
        return list(RATE_FIXES.values())

    def _g_tracks(self) -> list[str]:
        return [label for label, _ in self.tracks]

    def _g_note(self) -> str:
        return self._note

    formatChoices = Property("QVariantList", _g_formats, constant=True)  # type: ignore[assignment]
    rateChoices = Property("QVariantList", _g_rates, constant=True)  # type: ignore[assignment]
    trackChoices = Property("QVariantList", _g_tracks, notify=tracksChanged)  # type: ignore[assignment]
    note = Property(str, _g_note, notify=tracksChanged)  # type: ignore[assignment]

    # ── Source ────────────────────────────────────────────────────────
    def load_file(self, path: str) -> bool:
        self.src_row.set(path)
        self.src_row.flush()  # look at it now, not after the typing pause
        return True

    def _source_changed(self, path: str) -> None:
        self.tracks = []
        self._note = ""
        if path and os.path.splitext(path)[1].lower() not in sc.SUBTITLE_FILE_EXTS:
            self._read_tracks(path)
        self.tracksChanged.emit()
        self._fmt_changed()

    def _read_tracks(self, path: str) -> None:
        info = ff.try_probe(path)
        streams: tuple[ff.Stream, ...] = info.streams if info else ()
        subs = [s for s in streams if s.type == "subtitle"]
        pictures = [s for s in subs if sc.is_picture(s.codec)]
        for n, s in enumerate(x for x in subs if not sc.is_picture(x.codec)):
            lang = (s.tags or {}).get("language", "")
            title = (s.tags or {}).get("title", "")
            label = f"{n + 1}: {s.codec}" + (f" · {lang}" if lang else "")
            self.tracks.append((label + (f" · {title}" if title else ""), s.index))
        if self.tracks:
            self.track_var.set(self.tracks[0][0])
        if pictures:
            self._note = t("subtitle_converter.picture_tracks_skipped", n=len(pictures))
        elif not self.tracks:
            self._note = t("subtitle_converter.no_text_subtitles")

    def _track(self) -> int | None:
        """The chosen track of a video (None for a subtitle file)."""
        if not self.tracks:
            return None
        return next((i for label, i in self.tracks if label == self.track_var.get()), None)

    # ── Output ────────────────────────────────────────────────────────
    def ext(self) -> str:
        return sc.FORMATS[self.fmt_var.get()][0]

    def suggest(self) -> str:
        src = self.src_row.path
        return self.suggest_output(src, "converted", self.ext()) if src else ""

    def _fmt_changed(self) -> None:
        """Keep the output's name, with the new format's extension."""
        out = self.out_row.path
        if out:
            self.out_row.set(os.path.splitext(out)[0] + self.ext())
        elif self.src_row.path:
            self.out_row.set(self.suggest())

    def retime(self) -> sc.Retime:
        """The timing change asked for (raises ValueError for a bad number)."""
        shift = common.number(
            self.shift_var.get().strip() or "0", t("subtitle_converter.move_by_s"), -36000, 36000
        )
        fix = RATE_FIXES.code_of(self.rate_var.get(), "none")
        return sc.Retime(shift, sc.FRAME_RATE_FIXES.get(fix, 1.0))

    def _convert(self) -> None:
        src = self.src_row.path
        if not src or not os.path.isfile(src):
            dialogs.showwarning(t("common.warning"), t("common.no_input"))
            return
        is_file = os.path.splitext(src)[1].lower() in sc.SUBTITLE_FILE_EXTS
        track = None if is_file else self._track()
        if not is_file and track is None:
            dialogs.showwarning(t("common.warning"), t("subtitle_converter.no_text_subtitles"))
            return
        try:
            retime = self.retime()
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        out = self.confirm_output(self.out_row.path or self.suggest(), [src], self.ext())
        if not out:
            return
        self.out_row.set(out)
        job = sc.Conversion(
            src=src,
            fmt=self.fmt_var.get(),
            track=track,
            retime=retime,
            clean=self.clean_var.get(),
        )

        def work(_p: object, _c: object, ctx: TaskContext) -> int:
            job.run(ctx.tempdir(), ctx.run, ctx.output(out), ctx.log)
            return 0

        common.queue_job(
            self, common.Job(name="Subtitle Converter", out=out, work=work, inputs=[src])
        )

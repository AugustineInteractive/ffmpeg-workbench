"""gui/pages/social/hard_subber.py - Hard-Subber

Burn subtitles into the picture: an external .srt/.vtt/.ass file or a
subtitle track already inside the video.  SRT/VTT get the chosen style (any
bundled font, size, colours, outline or box, position); ASS files keep their
own styling unless overridden.  A live preview shows the result.

Subtitle files in legacy encodings (Windows-1252, Latin-1…) are converted
to UTF-8 automatically, and odd file names can't break the filter.
"""

from __future__ import annotations

import logging
import os
import shutil

from PySide6.QtCore import Property, Signal, Slot

from core import ass, ui
from core import ffmpeg as ff
from core import filters as fl
from core.i18n import Labels, t, t_or
from core.ops.shared import RenderJob
from core.ops.subtitles import MAX_SHIFT, POSITIONS, force_style, shifted, to_utf8_copy
from core.paths import temp_dir
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.preview import Preview
from gui.kit.var import BooleanVar, DoubleVar, IntVar, StringVar
from gui.kit.widgets import ColourBox

logger = logging.getLogger("crossfader.social.hard_subber")

PICTURE_CODECS = ("hdmv_pgs_subtitle", "dvd_subtitle", "dvb_subtitle")


def _external() -> str:
    """The choice that means "the subtitle file chosen below", not a track in the video."""
    return t_or("hard_subber.external_file", "External subtitle file")


#: how POSITIONS is shown (in the current language)
POSITION_LABELS = Labels("hard_subber.positions", {k: v[0] for k, v in POSITIONS.items()})


class HardSubberPage(Page):
    TOOL = ToolId.HARD_SUBBER
    tracksChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self._info: ff.MediaInfo | None = None
        self._tracks: list[tuple[str, int, str]] = []  # (label, stream index, codec)
        self._work: str | None = None
        self._job: str | None = None
        self.src_row = FileBox(self.src_var, on_change=self._source_changed)
        self.track_var = StringVar(_external())
        self.sub_row = FileBox(kind="subtitle", on_change=lambda _p: self._subs_changed())
        self.shift_var = StringVar("0")
        self.preview = Preview(480, 270)
        self.pos_var = DoubleVar(0)
        self.font_var = StringVar("Open Sans")
        self.size_var = IntVar(22)
        self.col_btn = ColourBox("#FFFFFF", on_change=lambda _c: self._schedule())
        self.out_btn = ColourBox("#000000", on_change=lambda _c: self._schedule())
        self.outline_var = DoubleVar(2.0)
        self.box_var = BooleanVar(False)
        self.position_var = StringVar(POSITION_LABELS["bottom"])
        self.margin_var = IntVar(20)
        self.override_var = BooleanVar(False)
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1", "vp9"))
        self.out_row = SaveBox(suggest=lambda: self.suggest_output(self.src_row.path, "subbed"))
        for var in (
            self.track_var,
            self.shift_var,
            self.font_var,
            self.size_var,
            self.outline_var,
            self.box_var,
            self.position_var,
            self.margin_var,
            self.override_var,
        ):
            var.trace_add("write", lambda *_: self._schedule())
        self.pos_var.trace_add("write", lambda *_: self.preview.show(float(self.pos_var.get())))
        self.main_action = self._render

    # what the QML shows ────────────────────────────────────────────────────
    def _g_tracks(self) -> list[str]:
        return [_external(), *(label for label, _i, _c in self._tracks)]

    def _g_fonts(self) -> list[str]:
        fonts = ass.families(["Arial", "DejaVu Sans"])
        return fonts if self.font_var.get() in fonts else [self.font_var.get(), *fonts]

    def _g_positions(self) -> list[str]:
        return list(POSITION_LABELS.values())

    trackChoices = Property("QVariantList", _g_tracks, notify=tracksChanged)  # type: ignore[assignment]
    fontChoices = Property("QVariantList", _g_fonts, constant=True)  # type: ignore[assignment]
    positionChoices = Property("QVariantList", _g_positions, constant=True)  # type: ignore[assignment]

    def take_subtitles(self, video: str, subtitles: str) -> None:
        """Burn *subtitles* into *video* (handed over by Auto Subtitles)."""
        self.src_row.set(video)
        self.src_row.flush()
        self.sub_row.set(subtitles)
        self.sub_row.flush()

    # ── state ────────────────────────────────────────────────────────────────
    def _source_changed(self, path: str) -> None:
        self._info = ff.try_probe(path)
        info = self._info
        self._tracks = []
        if info is not None:
            subs = [s for s in info.streams if s.type == "subtitle"]
            for i, s in enumerate(subs):
                lang, title = s.language, s.title
                label = (
                    f"Track {i + 1}: {s.codec}"
                    + (f" [{lang}]" if lang else "")
                    + (f" {title}" if title else "")
                )
                if s.codec in PICTURE_CODECS:
                    label += " (picture-based)"
                self._tracks.append((label, i, s.codec))
        self.tracksChanged.emit()
        values = self._g_tracks()
        self.track_var.set(values[1] if len(values) > 1 and not self.sub_row.path else _external())
        dur = info.duration if info else 0.0
        at = min(dur * 0.2, 30.0)
        self.preview.load(path, dur, at)
        self.pos_var.set(at)
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "subbed"))
        self._schedule()

    @Slot()
    def editSubtitles(self) -> None:
        """The subtitle file, beside the video, to the Subtitle Editor."""
        subs = self.sub_row.path
        if not subs or not os.path.isfile(subs):
            dialogs.showinfo(t("tab.subtitle_editor"), t("hard_subber.choose_a_file_to_edit"))
            return
        page = self.goto_tool(ToolId.SUBTITLE_EDITOR)
        take = getattr(page, "take_subtitles", None)
        if callable(take):
            take(self.src_row.path, subs)

    def on_show(self) -> None:
        """Back from the Subtitle Editor: the preview shows the file as it is now."""
        self._schedule()

    def _subs_changed(self) -> None:
        self.track_var.set(_external())
        self._schedule()

    def _style(self) -> str:
        key = POSITION_LABELS.code_of(self.position_var.get(), "bottom")
        return force_style(
            font=self.font_var.get() or "Open Sans",
            size=int(self.size_var.get()),
            colour=self.col_btn.colour,
            outline_colour=self.out_btn.colour,
            outline=float(self.outline_var.get()),
            box=self.box_var.get(),
            position=key,
            margin=int(self.margin_var.get()),
        )

    def _shift(self) -> float:
        """The shift in seconds (ValueError naming the box when it isn't a number)."""
        text = self.shift_var.get().strip() or "0"
        return common.number(text, t("hard_subber.shift"), -MAX_SHIFT, MAX_SHIFT)

    def subtitle_filter(self, folder: str) -> str:
        """The burn filter, moved by the shift; external files are first copied
        (UTF-8) into *folder*."""
        shift = self._shift()
        return shifted(self._burn_filter(folder), shift)

    def _burn_filter(self, folder: str) -> str:
        track = next((tr for tr in self._tracks if tr[0] == self.track_var.get()), None)
        if track is not None:
            _label, index, codec = track
            if codec in PICTURE_CODECS:
                raise ValueError(
                    "Picture-based subtitle tracks are burned with the overlay "
                    "method - choose a text track or an external file."
                )
            return fl.subtitles_filter(
                self.src_row.path,
                stream_index=index,
                force_style=self._style(),
                fonts_dir=ass.fonts_dir(),
            )
        path = self.sub_row.path
        if not path or not os.path.isfile(path):
            raise ValueError("Choose a subtitle file (or a subtitle track inside the video).")
        copy = to_utf8_copy(path, folder)
        is_ass = copy.lower().endswith((".ass", ".ssa"))
        style = self._style() if (not is_ass or self.override_var.get()) else ""
        return fl.subtitles_filter(copy, force_style=style, fonts_dir=ass.fonts_dir())

    def _schedule(self) -> None:
        if self._job is not None:
            ui.after_cancel(self._job)
        self._job = self.after(300, self._refresh)

    def _refresh(self) -> None:
        self._job = None
        if not self.src_row.path:
            return
        if self._work is None:
            self._work = temp_dir("subber_preview_")
        try:
            vf = self.subtitle_filter(self._work)
        except (ValueError, OSError):
            self.preview.set_filter("")
            return
        self.preview.set_filter(vf, keep_time=True)

    # ── render ───────────────────────────────────────────────────────────────
    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        work = temp_dir("subber_")
        try:
            chain = self.subtitle_filter(work)
        except (ValueError, OSError) as exc:
            shutil.rmtree(work, ignore_errors=True)
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        out = common.output_for(
            self,
            self.out_row,
            src,
            "subbed",
            inputs=[self.sub_row.path] if self.sub_row.path else [],
        )
        if not out:
            shutil.rmtree(work, ignore_errors=True)
            return

        def done(rc: int) -> None:
            shutil.rmtree(work, ignore_errors=True)
            self.show_result(rc, out)

        common.render(
            self,
            RenderJob(src=src, info=info, out=out, chain=chain, name="Hard-Subber"),
            encoder=self.encoder,
            on_done=done,
        )

    def on_app_closing(self) -> None:
        if self._work:
            shutil.rmtree(self._work, ignore_errors=True)
            self._work = None  # a new one is made if the page is used again

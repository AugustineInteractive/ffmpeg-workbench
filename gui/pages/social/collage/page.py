"""gui/pages/social/collage/page.py - Video Collage / Grid

Up to 100 clips on one canvas, playing together.

* The layout is edited on a picture of it (social/CollageBoard.qml): each place
  shows its clip; files are dropped on a place or chosen for it, and a clip
  dragged onto another swaps places with it.
* Auto layout (default): the arrangement that shows every clip as large as
  possible while keeping them similar in size - uniform grids, gallery-style
  rows or columns for mixed shapes (see core/grid.py).  Fixed grids up to
  10×10 and a picture-in-picture layout are still there (layout.py).
* Fit (whole clips, bars where shapes differ) or fill (cells filled, edges
  cropped), gap and background colour.
* Length: the longest clip by default (shorter ones loop), the shortest, or
  any length.  With looping off, a finished clip holds its last frame,
  leaves the background showing, or the others re-arrange to fill its
  space ("reflow").
* Sound from the first clip, all clips mixed, or none.
* The clips (clips.py) are read in the background as they're added.
"""

from __future__ import annotations

import shutil
from functools import partial
from typing import Any

from PySide6.QtCore import Property, Signal, Slot

from core import cmdline, grid, ui
from core.i18n import Choices, Labels, t
from core.paths import temp_dir
from core.timecode import Timecode
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.page import Page, SaveBox
from gui.kit.var import BooleanVar, StringVar
from gui.pages.social.collage.clips import Clip, ClipList
from gui.pages.social.collage.layout import LAYOUTS, LayoutBox, LayoutSpec, NamesBox

BACKGROUNDS = Choices(
    "collage.backgrounds",
    {"Black": "black", "White": "white", "Grey": "gray", "Charcoal": "0x1E1E1E"},
)
AUDIO_MODES = Labels(
    "collage.audio_modes",
    {"first": "Audio from clip 1", "mix": "Mix all clips", "none": "No audio"},
)
LENGTHS = Labels(
    "collage.lengths",
    {
        "longest": "As long as the longest clip",
        "shortest": "As long as the shortest clip",
        "custom": "Custom length (seconds):",
    },
)
ENDS = Labels(
    "collage.ends",
    {
        "hold": "hold its last frame",
        "background": "show the background",
        "reflow": "re-arrange the others",
    },
)
SIZES = [(1920, 1080, "1080p"), (1280, 720, "720p"), (3840, 2160, "4K"), (1080, 1920, "9:16")]
SIZES.append((1080, 1080, "1:1"))


def _fmt(seconds: float) -> str:
    return f"{Timecode.of(seconds):.2}"


def ff_number(text: str, lo: float, hi: float) -> float:
    v = float(str(text).strip())
    if not lo <= v <= hi:
        raise ValueError(f"must be between {lo:g} and {hi:g}")
    return v


class CollagePage(Page):
    TOOL = ToolId.VIDEO_COLLAGE
    accepted_kinds = ("video",)
    boardChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self._job: str | None = None
        self._thumbs: str | None = None  # the clips' small pictures (made on first use)
        self._cells: list[dict[str, Any]] = []
        self._words = ""
        self.layout = LayoutBox()
        self.clips = ClipList(self._changed, self._note, self._thumb_folder)
        self._out_w, self._out_h = StringVar("1920"), StringVar("1080")
        self._pad_var = StringVar("4")
        self._bg_colour = StringVar(BACKGROUNDS.label("Black"))
        self._audio_mode = StringVar(AUDIO_MODES["first"])
        self._length_var = StringVar(LENGTHS["longest"])
        self._custom_len = StringVar("30")
        self._loop_var = BooleanVar(True)
        self._end_var = StringVar(ENDS["hold"])
        self.names = NamesBox(self._changed)
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1"), show_ten_bit=False)
        self._out_var = StringVar()
        self.out_box = SaveBox(
            self._out_var,
            suggest=lambda: (
                self.suggest_output(self.clips.slots[0].path, "collage") if self.clips.slots else ""
            ),
        )
        for var in (
            self.layout.var,
            self.layout.mode,
            self._out_w,
            self._out_h,
            self._pad_var,
            self._bg_colour,
            self._length_var,
            self._loop_var,
            self._end_var,
        ):
            var.trace_add("write", lambda *_: self._changed())
        self.main_action = self._render
        self._draw_preview()

    def _note(self, text: str) -> None:
        self.log_line(text)

    def _thumb_folder(self) -> str:
        self._thumbs = self._thumbs or temp_dir("collage_thumbs_")
        return self._thumbs

    # what the QML shows ────────────────────────────────────────────────────
    def _g_cells(self) -> list[dict[str, Any]]:
        return self._cells

    def _g_words(self) -> str:
        return self._words

    def _g_aspect(self) -> float:
        w, h = self._canvas_size()
        return w / max(1, h)

    def _g_lists(self) -> dict[str, Any]:
        return {
            "backgrounds": list(BACKGROUNDS),
            "audio": list(AUDIO_MODES.values()),
            "lengths": list(LENGTHS.values()),
            "ends": list(ENDS.values()),
            "sizes": [{"w": w, "h": h, "text": label} for w, h, label in SIZES],
        }

    def _g_bg(self) -> str:
        colour = BACKGROUNDS.get(self._bg_colour.get(), "black")
        return {"gray": "#808080", "0x1E1E1E": "#1E1E1E"}.get(colour, colour)

    cells = Property("QVariantList", _g_cells, notify=boardChanged)  # type: ignore[assignment]
    layoutWords = Property(str, _g_words, notify=boardChanged)  # type: ignore[assignment]
    aspect = Property(float, _g_aspect, notify=boardChanged)  # type: ignore[assignment]
    background = Property(str, _g_bg, notify=boardChanged)  # type: ignore[assignment]
    lists = Property("QVariantMap", _g_lists, constant=True)  # type: ignore[assignment]

    @Slot(result=bool)
    def custom_length(self) -> bool:
        return LENGTHS.code_of(self._length_var.get(), "longest") == "custom"

    @Slot(int, int)
    def set_out_size(self, w: int, h: int) -> None:
        self._out_w.set(str(w))
        self._out_h.set(str(h))

    # ── State helpers ─────────────────────────────────────────────────
    def _canvas_size(self) -> tuple[int, int]:
        try:
            return (
                int(ff_number(self._out_w.get(), 64, 8192)) // 2 * 2,
                int(ff_number(self._out_h.get(), 64, 8192)) // 2 * 2,
            )
        except ValueError:
            return 1920, 1080

    def _gap(self) -> int:
        try:
            return int(ff_number(self._pad_var.get() or "0", 0, 200))
        except ValueError:
            return 0

    def _changed(self) -> None:
        if self._job is not None:
            ui.after_cancel(self._job)
        self._job = self.after(120, self._draw_preview)

    def _draw_preview(self) -> None:
        """The cells the layout editor shows: each place, in shares of the picture
        (place i holds clip i)."""
        self._job = None
        W, H = self._canvas_size()
        try:
            places, self._words = self.layout.places(self.clips.slots, (W, H), self._gap())
        except ValueError:
            places = []
        self._cells = [
            {"index": i, "x": x / W, "y": y / H, "w": w / W, "h": h / H}
            for i, (x, y, w, h) in enumerate(places)
        ]
        self.boardChanged.emit()

    # ── Clips ─────────────────────────────────────────────────────────
    def load_file(self, path: str) -> bool:
        """Add *path* to the clips (read in the background)."""
        self.clips.add([path])
        return True

    # ── Render ────────────────────────────────────────────────────────
    def _length(self, clips: list[Clip], length_key: str) -> float | None:
        """The collage's length: the longest clip, the shortest, or the typed one
        (None: bad number, said)."""
        durs = [s.duration for s in clips]
        if length_key == "longest":
            return max(durs)
        if length_key == "shortest":
            return min(durs)
        try:
            return common.number(self._custom_len.get(), t("intro_maker.length"), 0.5, 24 * 3600)
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return None

    def _graph(
        self,
        spec: LayoutSpec,
        clips: list[Clip],
        geometry: tuple[int, int, str],
        total: float,
        length_key: str,
    ) -> tuple[str, bool]:
        """(filter graph, has sound): picture-in-picture, or the grid (fixed or automatic)."""
        W, H, fps = geometry
        loop = self._loop_var.get()
        end = ENDS.code_of(self._end_var.get(), "hold")
        audio = AUDIO_MODES.code_of(self._audio_mode.get(), "first")
        bg = BACKGROUNDS.get(self._bg_colour.get(), "black")
        if spec.pip:
            canvas = grid.Canvas(W, H, fps=fps, gap=self._gap(), background=bg)
            has_audio = [s.has_audio for s in clips]
            return grid.pip_filter(
                has_audio, canvas, shortest=length_key == "shortest", audio=audio
            )
        gclips = [grid.Clip(i, s.aspect, s.duration, s.has_audio) for i, s in enumerate(clips)]
        layouts: dict[grid.LayoutKey, grid.Layout] | None = (
            None
            if spec.auto
            else {"all": self.layout.arrange([c.aspect for c in gclips], (W, H), self._gap())}
        )
        if not spec.auto and not loop and end == "reflow":
            end = "hold"  # fixed grids keep their cells
        canvas = grid.Canvas(
            W, H, fps=fps, gap=self._gap(), mode=self.layout.mode.get(), background=bg
        )
        timing = grid.Timing(total, loop=loop, end=end, audio=audio)
        names = self.names.script(clips, grid.where_shown(gclips, canvas, timing, layouts), canvas)
        return grid.collage_filter(gclips, canvas, timing, layouts, names_ass=names)

    def _ready(self, spec: LayoutSpec, clips: list[Clip]) -> bool:
        """Whether the clips are read and enough for the layout (if not, says so)."""
        if self.clips.reading():
            self._note(t("collage.still_reading", count=self.clips.reading()))
            return False
        need = 2 if spec.auto else spec.slots
        if len(clips) < need:
            dialogs.showwarning(
                t("collage.not_enough_title"),
                t(
                    "collage.this_layout_needs_need_clips_slots_added",
                    need=need,
                    slots=len(self.clips.slots),
                ),
            )
            return False
        return True

    def _render(self) -> None:
        spec = LAYOUTS[self.layout.key()]
        clips = self.layout.clips(self.clips.slots)
        if not self._ready(spec, clips):
            return
        W, H = self._canvas_size()
        length_key = LENGTHS.code_of(self._length_var.get(), "longest")
        total = self._length(clips, length_key)
        if total is None:
            return
        paths = [s.path for s in clips]
        out = self._out_var.get().strip() or self.suggest_output(paths[0], "collage")
        out = self.confirm_output(out, paths)
        if not out:
            return
        self._out_var.set(out)
        container = common.container_of(out)
        venc = self.encoder.video_encode(container)
        graph, has_a = self._graph(spec, clips, (W, H, clips[0].fps), total, length_key)
        looped = self._loop_var.get() and not spec.pip
        cmd = grid.collage_cmd(paths, graph, venc, container, total, out, audio=has_a, loop=looped)
        if not cmdline.fits_at_all(cmd):
            dialogs.showwarning(t("common.warning"), t("collage.command_too_long"))
            return
        what = (
            spec.label
            if not spec.auto
            else self.layout.arrange([c.aspect for c in clips], (W, H), self._gap()).describe()
        )
        self.log_line(
            t(
                "collage.clips_clips_what_w_h_total",
                clips=len(clips),
                what=what,
                w=W,
                h=H,
                total=_fmt(total),
            )
        )
        self.run_ffmpeg(
            cmd,
            on_done=partial(self.show_result, out_path=out),
            duration=total,
            output=out,
            inputs=paths,
            name="Collage",
        )

    def on_app_closing(self) -> None:
        if self._thumbs:
            shutil.rmtree(self._thumbs, ignore_errors=True)
            self._thumbs = None

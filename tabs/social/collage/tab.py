"""
tabs/social/collage/tab.py  -  Video Collage / Grid

Up to 100 clips on one canvas, playing together.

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

import tkinter as tk
from collections.abc import Mapping
from functools import partial
from tkinter import messagebox, ttk

from core import cmdline, grid
from core.i18n import Choices, Labels, t
from core.scaling import px
from core.timecode import Timecode
from tabs import common
from tabs.base_tab import UI_FONT, BaseTab
from tabs.kit.tktyped import on_write
from tabs.social.collage.clips import ClipList, Slot
from tabs.social.collage.layout import LAYOUTS, LayoutBox, LayoutSpec, NamesBox
from tabs.widgets import EncoderPanel, SaveRow


def _fmt(seconds: float) -> str:
    return f"{Timecode.of(seconds):.2}"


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


class VideoCollageTab(BaseTab):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self._job: str | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        self.make_header(
            self,
            t("tab.video_collage"),
            t("collage.any_number_of_clips_on_one_screen"),
            icon="🎞",
        )
        self.layout = LayoutBox(self, self._changed)
        self.clips = ClipList(self, self._changed, self._note)
        or2, out_lf = self._build_output_settings()
        self._build_audio_mode(or2, out_lf)
        self._changed()

    def _note(self, text: str) -> None:
        self.log(self.console, text)

    def _set_out_size(self, w: int, h: int) -> None:
        self._out_w.set(str(w))
        self._out_h.set(str(h))

    def _build_output_settings(self) -> tuple[tk.Frame, tk.LabelFrame]:
        out_lf = tk.LabelFrame(
            self,
            text=f"  {t('collage.output_settings_section')}  ",
            padx=px(15),
            pady=px(6),
            font=(UI_FONT, 9, "bold"),
        )
        out_lf.pack(fill="x", padx=px(20), pady=px(4))
        or1 = tk.Frame(out_lf)
        or1.pack(fill="x", pady=px(2))
        tk.Label(or1, text=t("collage.output_resolution_label")).pack(side="left")
        self._out_w, self._out_h = tk.StringVar(value="1920"), tk.StringVar(value="1080")
        tk.Entry(or1, textvariable=self._out_w, width=6).pack(side="left", padx=px(4))
        tk.Label(or1, text="×").pack(side="left")
        tk.Entry(or1, textvariable=self._out_h, width=6).pack(side="left", padx=px(4))
        for w, h, lbl in [
            (1920, 1080, "1080p"),
            (1280, 720, "720p"),
            (3840, 2160, "4K"),
            (1080, 1920, "9:16"),
            (1080, 1080, "1:1"),
        ]:
            tk.Button(
                or1,
                text=lbl,
                relief="flat",
                width=5,
                command=partial(self._set_out_size, w, h),
            ).pack(side="left", padx=px(2))
        for v in (self._out_w, self._out_h):
            on_write(v, lambda: self._changed())
        or2 = tk.Frame(out_lf)
        or2.pack(fill="x", pady=px(2))
        tk.Label(or2, text=t("collage.grid_padding_label")).pack(side="left")
        self._pad_var = tk.StringVar(value="4")
        tk.Entry(or2, textvariable=self._pad_var, width=4).pack(side="left", padx=px(4))
        on_write(self._pad_var, lambda: self._changed())
        tk.Label(or2, text=t("collage.px_background")).pack(side="left")
        self._bg_colour = tk.StringVar(value=BACKGROUNDS.label("Black"))
        ttk.Combobox(
            or2, textvariable=self._bg_colour, width=9, values=list(BACKGROUNDS), state="readonly"
        ).pack(side="left", padx=px(4))
        return or2, out_lf

    def _build_audio_mode(self, or2: tk.Frame, out_lf: tk.LabelFrame) -> None:
        tk.Label(or2, text=t("collage.sound")).pack(side="left")
        self._audio_mode = tk.StringVar(value=AUDIO_MODES["first"])
        ttk.Combobox(
            or2,
            textvariable=self._audio_mode,
            values=list(AUDIO_MODES.values()),
            state="readonly",
            width=16,
        ).pack(side="left", padx=px(4))
        or3 = tk.Frame(out_lf)
        or3.pack(fill="x", pady=px(2))
        tk.Label(or3, text=t("collage.length")).pack(side="left")
        self._length_var = tk.StringVar(value=LENGTHS["longest"])
        lc = ttk.Combobox(
            or3,
            textvariable=self._length_var,
            values=list(LENGTHS.values()),
            state="readonly",
            width=28,
        )
        lc.pack(side="left", padx=px(4))
        lc.bind("<<ComboboxSelected>>", lambda _e: self._changed())
        self._custom_len = tk.StringVar(value="30")
        tk.Entry(or3, textvariable=self._custom_len, width=7).pack(side="left")
        or4 = tk.Frame(out_lf)
        or4.pack(fill="x", pady=px(2))
        self._loop_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            or4,
            text=t("collage.loop_shorter_clips"),
            variable=self._loop_var,
            command=self._changed,
        ).pack(side="left")
        tk.Label(or4, text=t("collage.otherwise_when_a_clip_ends")).pack(side="left")
        self._end_var = tk.StringVar(value=ENDS["hold"])
        self._end_cb = ttk.Combobox(
            or4, textvariable=self._end_var, values=list(ENDS.values()), state="readonly", width=24
        )
        self._end_cb.pack(side="left", padx=px(4))
        self._end_cb.bind("<<ComboboxSelected>>", lambda _e: self._changed())
        self.names = NamesBox(out_lf)
        self.encoder = EncoderPanel(out_lf, codecs=("h264", "hevc", "av1"), show_ten_bit=False)
        self.encoder.pack(anchor="w", pady=px(4, 0))

        self._out_var = tk.StringVar()
        SaveRow(self, t("common.output_file"), self._out_var).pack(
            fill="x", padx=px(20), pady=px(4)
        )
        self.btn_render = self.make_render_btn(
            self, t("collage.build_collage"), self._render, width=26
        )
        self.btn_render.pack(pady=px(6))
        self.console = self.make_console_block(self, height=4, pady=px(2, 10))

    # ── State helpers ─────────────────────────────────────────────────
    def _key(self, table: Mapping[str, str], var: tk.StringVar, default: str) -> str:
        return next((k for k, v in table.items() if v == var.get()), default)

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
        loop = self._loop_var.get()
        self._end_cb.config(state="disabled" if loop else "readonly")
        if self._job is not None:
            self.after_cancel(self._job)
        self._job = self.after(150, self._draw_preview)

    def _draw_preview(self) -> None:
        self._job = None
        self.layout.draw(self.clips.slots, self._canvas_size(), self._gap())

    # ── Clips ─────────────────────────────────────────────────────────
    def load_file(self, path: str) -> bool:
        """Add *path* to the clips (read in the background)."""
        self.clips.add([path])
        return True

    # ── Render ────────────────────────────────────────────────────────
    def _length(self, clips: list[Slot], length_key: str) -> float | None:
        """The collage's length: the longest clip, the shortest, or the typed one (None: bad number)."""
        durs = [s.duration for s in clips]
        if length_key == "longest":
            return max(durs)
        if length_key == "shortest":
            return min(durs)
        try:
            return common.number(self._custom_len.get(), t("intro_maker.length"), 0.5, 24 * 3600)
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return None

    def _graph(
        self,
        spec: LayoutSpec,
        clips: list[Slot],
        geometry: tuple[int, int, str],
        total: float,
        length_key: str,
    ) -> tuple[str, bool]:
        """(filter graph, has sound): picture-in-picture, or the grid (fixed or automatic)."""
        W, H, fps = geometry
        loop = self._loop_var.get()
        end = self._key(ENDS, self._end_var, "hold")
        audio = self._key(AUDIO_MODES, self._audio_mode, "first")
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

    def _ready(self, spec: LayoutSpec, clips: list[Slot]) -> bool:
        """Whether the clips are read and enough for the layout (if not, says so)."""
        if self.clips.reading():
            self._note(t("collage.still_reading", count=self.clips.reading()))
            return False
        need = 2 if spec.auto else spec.slots
        if len(clips) < need:
            messagebox.showwarning(
                t("collage.not_enough_title"),
                t(
                    "collage.this_layout_needs_need_clips_slots_added",
                    need=need,
                    slots=len(self.clips.slots),
                ),
                parent=self,
            )
            return False
        return True

    def _render(self) -> None:
        key = self.layout.key()
        spec = LAYOUTS[key]
        clips = self.layout.clips(self.clips.slots)
        if not self._ready(spec, clips):
            return
        W, H = self._canvas_size()
        length_key = self._key(LENGTHS, self._length_var, "longest")
        total = self._length(clips, length_key)
        if total is None:
            return
        paths = [s.path for s in clips]
        out = self._out_var.get().strip() or self.suggest_output(paths[0], "collage")
        out = self.confirm_output(out, paths)
        if not out:
            return
        self._out_var.set(out)
        loop = self._loop_var.get()
        container = common.container_of(out)
        venc = self.encoder.video_encode(container)
        graph, has_a = self._graph(spec, clips, (W, H, clips[0].fps), total, length_key)
        looped = loop and not spec.pip
        cmd = grid.collage_cmd(paths, graph, venc, container, total, out, audio=has_a, loop=looped)
        if not cmdline.fits_at_all(cmd):
            messagebox.showwarning(t("common.warning"), t("collage.command_too_long"), parent=self)
            return
        what = (
            spec.label
            if not spec.auto
            else self.layout.arrange(
                [c.aspect for c in clips], self._canvas_size(), self._gap()
            ).describe()
        )
        self.log(
            self.console,
            t(
                "collage.clips_clips_what_w_h_total",
                clips=len(clips),
                what=what,
                w=W,
                h=H,
                total=_fmt(total),
            ),
        )
        self.run_ffmpeg(
            cmd,
            self.console,
            on_done=lambda rc: self.show_result(rc, out),
            btn=self.btn_render,
            duration=total,
            output=out,
            inputs=paths,
            name="Collage",
        )


def ff_number(text: str, lo: float, hi: float) -> float:
    v = float(str(text).strip())
    if not lo <= v <= hi:
        raise ValueError(f"must be between {lo:g} and {hi:g}")
    return v

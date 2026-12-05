"""
tabs/builder/basic.py - "Quick adjustments": the All-in-One Builder's own step.

The everyday changes in one place, each switched on when wanted: trim, size,
frame rate, rotate and flip, speed, colour, denoise, sharpen, sound (volume,
loudness), a caption and fades.  It is the old fixed builder page, now one
step among the tools (core/ops/all_in_one.py builds its command).
"""

from __future__ import annotations

import os
import tkinter as tk
from functools import partial
from tkinter import messagebox
from typing import ClassVar

from core import tasks
from core.i18n import t
from core.ops import all_in_one as aio
from core.scaling import px
from tabs.base_tab import CLR, MONO_FONT, BaseTab, make_header
from tabs.builder.quick_sections import (
    AudioSection,
    ColourSection,
    DenoiseSection,
    FadeSection,
    FpsSection,
    RotateSection,
    ScaleSection,
    SharpenSection,
    SpeedSection,
    TextSection,
    TrimSection,
    entry,
    lbl,
    line,
)
from tabs.kit import dialogs
from tabs.kit.tktyped import on_write
from tabs.widgets import scroll_body


class QuickAdjustTab(BaseTab):
    """The everyday changes as one step of the All-in-One Builder: its sections
    (tabs/builder/quick_sections.py) each give their part of the recipe."""

    #: the names Builder recipes saved these settings under before they moved into sections
    RECIPE_KEYS: ClassVar[dict[str, str]] = {
        "_sec_trim.range.start.var": "_trim_range.start.var",
        "_sec_trim.range.end.var": "_trim_range.end.var",
        "_sec_scale.preset": "_scale_preset",
        "_sec_scale.width": "_scale_w",
        "_sec_scale.height": "_scale_h",
        "_sec_scale.algo": "_scale_algo",
        "_sec_scale.pad": "_scale_pad",
        "_sec_fps.fps": "_fps_val",
        "_sec_rotate.rotate": "_rotate_val",
        "_sec_rotate.flip_h": "_flip_h",
        "_sec_rotate.flip_v": "_flip_v",
        "_sec_speed.speed": "_speed_val",
        "_sec_speed.keep_pitch": "_speed_pitch",
        "_sec_colour.brightness": "_bri",
        "_sec_colour.contrast": "_con",
        "_sec_colour.saturation": "_sat",
        "_sec_colour.gamma": "_gam",
        "_sec_colour.hue": "_hue",
        "_sec_denoise.algo": "_denoise_algo",
        "_sec_denoise.strength": "_denoise_str",
        "_sec_sharpen.size": "_sharp_lx",
        "_sec_sharpen.amount": "_sharp_la",
        "_sec_audio.volume_on": "_vol_en",
        "_sec_audio.volume": "_vol_val",
        "_sec_audio.loudness_on": "_norm_en",
        "_sec_audio.loudness_target": "_norm_lufs",
        "_sec_text.text": "_text_val",
        "_sec_text.size": "_text_size",
        "_sec_text.colour": "_text_colour",
        "_sec_text.place": "_text_pos",
        "_sec_text.shown.start.var": "_text_shown.start.var",
        "_sec_text.shown.end.var": "_text_shown.end.var",
        "_sec_fade.fade_in_on": "_fi_en",
        "_sec_fade.fade_in": "_fi_dur",
        "_sec_fade.fade_out_on": "_fo_en",
        "_sec_fade.fade_out": "_fo_dur",
        "_sec_fade.with_sound": "_fade_audio",
    }

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self._probed_path: str | None = None
        self._duration = 0.0  # loaded video duration - needed for fade-out math
        self._last_cmd: list[str] = []  # most recently built command list
        self._build_ui()

    def _build_ui(self) -> None:
        make_header(self, t("builder.quick"), t("builder.quick_sub"), icon="🎛")
        # source and output stay in view; the sections scroll; render stays at the bottom
        io_frame = tk.Frame(self, bg=CLR["bg"], padx=px(12), pady=px(8))
        io_frame.pack(fill="x")
        self._build_io(io_frame)
        self._scroll_inner = scroll_body(self)
        self._build_sections(self._scroll_inner)
        self._build_bottom()

    def _build_io(self, parent: tk.Misc) -> None:
        self._src_var = tk.StringVar()
        self._out_var = tk.StringVar()

        r1 = line(parent, pady=2)
        lbl(r1, t("common.source_video"), bold=True).pack(side="left")
        entry(r1, self._src_var, width=62).pack(side="left", padx=px(8))
        tk.Button(
            r1, text=t("btn.browse"), command=self._browse_src, bg=CLR["panel"], fg=CLR["fg"]
        ).pack(side="left")
        self._dur_lbl = tk.Label(r1, text="", bg=CLR["bg"], fg=CLR["accent"], font=(MONO_FONT, 9))
        self._dur_lbl.pack(side="left", padx=px(10))

        self._src_job: str | None = None
        on_write(self._src_var, lambda: self._src_typed())

    def load_file(self, path: str) -> bool:
        """A video to adjust: its output is suggested and its length read at once."""
        self._probed_path = path
        self._src_var.set(path)
        self._out_var.set(self.suggest_output(path, "quick"))
        tasks.submit(partial(self._load_duration, path))
        return True

    def _browse_src(self) -> None:
        p = dialogs.askopenfilename(
            filetypes=[("Video", "*.mp4 *.mov *.mkv *.avi *.webm *.flv *.m4v"), ("All", "*.*")]
        )
        if not p:
            return
        self._src_var.set(p)
        base = os.path.splitext(p)[0]
        if not self._out_var.get():
            self._out_var.set(base + "_pipeline.mp4")
        # Load duration in background
        tasks.submit(partial(self._load_duration, p))
        self._rebuild_cmd()

    def _src_typed(self) -> None:
        """Typed / pasted / dropped paths are probed too (debounced)."""
        if self._src_job is not None:
            self.after_cancel(self._src_job)

        def go() -> None:
            self._src_job = None
            p = self._src_var.get().strip()
            if p and os.path.isfile(p) and p != self._probed_path:
                self._probed_path = p
                if not self._out_var.get():
                    self._out_var.set(self.suggest_output(p, "pipeline"))
                tasks.submit(partial(self._load_duration, p))

        self._src_job = self.after(400, go)

    def _load_duration(self, path: str) -> None:
        from core import ffmpeg as _ff

        info = _ff.try_probe(path)
        dur = info.duration if info else 0.0
        self._duration = dur
        self._sample_rate = (
            info.require_audio().sample_rate if info is not None and info.audio else 0
        )
        self.after(0, lambda: self._dur_lbl.config(text=f"{dur:.2f}s" if dur else ""))
        self.after(0, self._rebuild_cmd)

    def _build_sections(self, parent: tk.Misc) -> None:
        """Every optional section, in order, with a thin line between them."""

        def sep() -> None:
            tk.Frame(parent, bg=CLR["panel"], height=px(2)).pack(fill="x", pady=px(2))

        changed = self._rebuild_cmd
        self._sec_trim = TrimSection(parent, changed, self._source)
        sep()
        self._sec_scale = ScaleSection(parent, changed)
        sep()
        self._sec_fps = FpsSection(parent, changed)
        sep()
        self._sec_rotate = RotateSection(parent, changed)
        sep()
        self._sec_speed = SpeedSection(parent, changed)
        sep()
        self._sec_colour = ColourSection(parent, changed)
        sep()
        self._sec_denoise = DenoiseSection(parent, changed)
        sep()
        self._sec_sharpen = SharpenSection(parent, changed)
        sep()
        self._sec_audio = AudioSection(parent, changed)
        sep()
        self._sec_text = TextSection(parent, changed, self._source)
        sep()
        self._sec_fade = FadeSection(parent, changed)
        for section in (
            self._sec_trim,
            self._sec_scale,
            self._sec_fps,
            self._sec_rotate,
            self._sec_speed,
            self._sec_colour,
            self._sec_denoise,
            self._sec_sharpen,
            self._sec_audio,
            self._sec_text,
            self._sec_fade,
        ):
            section.follow_tick()

    def _build_bottom(self) -> None:
        bottom = tk.Frame(self, bg=CLR["panel"])
        bottom.pack(side="bottom", fill="x")
        self.btn_render = self.make_render_btn(
            bottom, t("all_in_one.render"), self._render, width=20
        )
        self.btn_render.pack(side="left", padx=px(12), pady=px(6))
        self.console = self.make_console_block(
            bottom, height=3, bg=CLR["panel"], fill="x", expand=False, padx=px(12), pady=px(0, 8)
        )

    # ── The command ────────────────────────────────────────────────────

    def _source(self) -> str:
        return self._src_var.get().strip()

    def _rebuild_cmd(self, *_: object) -> None:
        """Work out the command for every switched-on section (core/ops/all_in_one.py)."""
        src = self._src_var.get().strip()
        out = self._out_var.get().strip()
        if not src or not out:
            self._last_cmd = []
            return
        notes: list[str] = []
        built = aio.build(self._recipe(src, out, notes))
        self._notes = notes + built.notes
        self._last_cmd = built.argv
        self._expected_len = built.length or None

    def _recipe(self, src: str, out: str, notes: list[str]) -> aio.Recipe:
        start, end = self._sec_trim.span(notes)
        rotate, flip_h, flip_v = self._sec_rotate.value()
        return aio.Recipe(
            src=src,
            out=out,
            duration=float(getattr(self, "_duration", 0.0) or 0.0),
            sample_rate=int(getattr(self, "_sample_rate", 0) or 48000),
            start=start,
            end=end,
            speed=self._sec_speed.factor(notes),
            keep_pitch=self._sec_speed.keep_pitch.get(),
            rotate=rotate,
            flip_h=flip_h,
            flip_v=flip_v,
            scale=self._sec_scale.value(),
            fps=self._sec_fps.value(),
            colour=self._sec_colour.value(),
            denoise=self._sec_denoise.value(),
            sharpen=self._sec_sharpen.value(),
            caption=self._sec_text.caption(notes),
            fades=self._sec_fade.value(),
            volume=self._sec_audio.gain(),
            loudness=self._sec_audio.loudness(),
            encode=aio.Encode(
                True, "libx264", "aac", "18", "fast", "192k"
            ),  # the builder re-encodes
        )

    def _render(self) -> None:
        self._rebuild_cmd()
        cmd = list(self._last_cmd)
        src = self._src_var.get().strip()
        if not src or not os.path.exists(src):
            messagebox.showwarning(t("common.warning"), t("all_in_one.source_file_not_found"))
            return
        if not cmd:
            messagebox.showwarning(t("common.warning"), t("all_in_one.set_an_output_file_path"))
            return
        if getattr(self, "_notes", None):
            self.log(self.console, "⚠ " + "; ".join(self._notes))
        self.run_ffmpeg(
            cmd,
            self.console,
            on_done=lambda rc: self.show_result(rc, cmd[-1]),
            btn=self.btn_render,
            duration=getattr(self, "_expected_len", None),
            output=cmd[-1],
            inputs=[src],
            name="Quick adjustments",
        )

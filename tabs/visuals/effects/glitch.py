"""Special Effects: the Glitch & Vibe pages - RGB split, VHS, film grain, vignette,
light leak."""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import messagebox, ttk

from core.i18n import t
from core.ops import effects as fx
from core.ops.shared import RenderJob
from core.scaling import px
from tabs.base_tab import CLR
from tabs.kit.time_fields import frame_button, seconds_text
from tabs.visuals.effects.overlays import OverlaysPart
from tabs.visuals.effects.shared import combo, lf, probe_duration, spin


class GlitchPart(OverlaysPart):
    """Special Effects: the Glitch & Vibe pages - RGB split, VHS, film grain, vignette,"""

    def _build_glitch_tab(self, nb: ttk.Notebook) -> None:
        outer = ttk.Frame(nb)
        nb.add(outer, text=t("effects.glitch_vibe"))
        gl_nb = ttk.Notebook(outer)
        gl_nb.pack(fill="both", expand=True, padx=px(8), pady=px(8))
        self._build_gl_rgb(gl_nb)
        self._build_gl_vhs(gl_nb)
        self._build_gl_grain(gl_nb)
        self._build_gl_vignette(gl_nb)
        self._build_gl_lightleak(gl_nb)

    def _build_gl_rgb(self, nb: ttk.Notebook) -> None:
        inner, self._rgb_src, self._rgb_out = self._effect_page(
            nb,
            t("effects.rgb_glitch"),
            t("effects.rgb_chromatic_aberration_glitch"),
            t("effects.splits_the_red_green_and_blue_channels"),
            "_rgb",
        )

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))

        self._rgb_offset = tk.StringVar(value="6")
        self._rgb_start = tk.StringVar(value="0")
        self._rgb_dur = tk.StringVar(value="whole video")
        self._rgb_crf = tk.StringVar(value="18")

        spin(opts, t("effects.channel_offset_px"), self._rgb_offset, 1, 40, 1).pack(
            anchor="w", pady=px(3)
        )

        r = tk.Frame(opts, bg=CLR["bg"])
        r.pack(anchor="w", pady=px(3))
        tk.Label(r, text=t("effects.apply_from_s"), bg=CLR["bg"], fg=CLR["fg"]).pack(side="left")
        tk.Entry(
            r,
            textvariable=self._rgb_start,
            width=8,
            bg=CLR["panel"],
            fg=CLR["fg"],
            insertbackground=CLR["fg"],
        ).pack(side="left", padx=px(4))
        frame_button(r, self._rgb_start, lambda: self._rgb_src.get().strip(), seconds_text).pack(
            side="left"
        )
        tk.Label(r, text=t("effects.duration_s_or_whole_video"), bg=CLR["bg"], fg=CLR["fg"]).pack(
            side="left"
        )
        tk.Entry(
            r,
            textvariable=self._rgb_dur,
            width=12,
            bg=CLR["panel"],
            fg=CLR["fg"],
            insertbackground=CLR["fg"],
        ).pack(side="left", padx=px(4))
        spin(opts, "CRF:", self._rgb_crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self._rgb_btn = self.make_render_btn(
            inner, t("effects.apply_rgb_glitch"), self._render_rgb, width=30
        )
        self._rgb_btn.pack(pady=px(10))
        self._rgb_console = self.make_console_block(inner, height=7, bg=CLR["bg"])

    def _render_rgb(self) -> None:
        src = self._rgb_src.get().strip()
        out = self._rgb_out.get().strip()
        if not src or not os.path.exists(src):
            messagebox.showwarning(t("common.warning"), t("common.no_input"))
            return
        if not out:
            messagebox.showwarning(t("common.warning"), t("effects.please_set_an_output_path"))
            return

        try:
            offset = int(self._rgb_offset.get())
            start = float(self._rgb_start.get())
        except ValueError:
            offset, start = 6, 0.0

        crf = self._rgb_crf.get()
        dur_str = self._rgb_dur.get().strip()
        whole = dur_str.lower() == "whole video"
        total = probe_duration(src)
        end = total if whole else (start + float(dur_str))

        enable = f"between(t,{start},{end})"

        # Split channels, offset R right, B left, keep G centre
        # Then blend with addition
        cmd = fx.rgb_cmd(crf, enable, offset, out, src)
        self.run_ffmpeg(
            cmd,
            self._rgb_console,
            on_done=lambda rc: self.show_result(rc, out),
            btn=self._rgb_btn,
        )

    def _build_gl_vhs(self, nb: ttk.Notebook) -> None:
        inner, self._vhs_src, self._vhs_out = self._effect_page(
            nb,
            t("effects.vhs_retro"),
            t("effects.vhs_retro_effect"),
            t("effects.simulates_a_degraded_vhs_tape_colour_bleed"),
            "_vhs",
        )

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))
        self._vhs_strength = tk.StringVar(value="Medium")
        self._vhs_crf = tk.StringVar(value="18")

        combo(
            opts,
            t("lut.intensity_label"),
            self._vhs_strength,
            ["Subtle", "Medium", "Heavy"],
            width=10,
        ).pack(anchor="w", pady=px(3))
        spin(opts, "CRF:", self._vhs_crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self._vhs_btn = self.make_render_btn(
            inner, t("effects.apply_vhs_effect"), self._render_vhs, width=30
        )
        self._vhs_btn.pack(pady=px(10))
        self._vhs_console = self.make_console_block(inner, height=7, bg=CLR["bg"])

    def _render_vhs(self) -> None:
        src = self._vhs_src.get().strip()
        out = self._vhs_out.get().strip()
        if not src or not os.path.exists(src):
            messagebox.showwarning(t("common.warning"), t("common.no_input"))
            return
        if not out:
            messagebox.showwarning(t("common.warning"), t("effects.please_set_an_output_path"))
            return

        crf = self._vhs_crf.get()
        level = self._vhs_strength.get()

        # Noise strength / chroma blur / scanline opacity by level
        params = {
            "Subtle": (15, 1, 1.5, 0.10),
            "Medium": (35, 2, 2.5, 0.18),
            "Heavy": (60, 3, 4.0, 0.28),
        }
        noise, chroma_blur, luma_blur, scan_alpha = params.get(level, params["Medium"])
        luma_blur = min(float(luma_blur), 2.0)  # unsharp accepts -2..5

        cmd = fx.vhs_cmd(chroma_blur, crf, luma_blur, noise, out, scan_alpha, src)
        self.run_ffmpeg(
            cmd,
            self._vhs_console,
            on_done=lambda rc: self.show_result(rc, out),
            btn=self._vhs_btn,
        )

    def _build_gl_grain(self, nb: ttk.Notebook) -> None:
        inner, self._gr_src, self._gr_out = self._effect_page(
            nb,
            t("effects.film_grain"),
            t("effects.film_grain_cinematic_noise"),
            t("effects.adds_organic_temporal_film_grain_used_by"),
            "_grain",
        )

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))
        self._gr_amount = tk.StringVar(value="20")
        self._gr_crf = tk.StringVar(value="18")
        spin(opts, t("effects.grain_amount_0_100"), self._gr_amount, 1, 100, 5).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, "CRF:", self._gr_crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self._gr_btn = self.make_render_btn(
            inner, t("effects.apply_film_grain"), self._render_grain, width=30
        )
        self._gr_btn.pack(pady=px(10))
        self._gr_console = self.make_console_block(inner, height=7, bg=CLR["bg"])

    def _render_grain(self) -> None:
        src = self._gr_src.get().strip()
        out = self._gr_out.get().strip()
        if not src or not os.path.exists(src):
            messagebox.showwarning(t("common.warning"), t("common.no_input"))
            return
        if not out:
            messagebox.showwarning(t("common.warning"), t("effects.please_set_an_output_path"))
            return

        try:
            amount = int(self._gr_amount.get())
        except ValueError:
            amount = 20

        crf = self._gr_crf.get()
        cmd = fx.grain_cmd(amount, crf, out, src)
        self.run_ffmpeg(
            cmd,
            self._gr_console,
            on_done=lambda rc: self.show_result(rc, out),
            btn=self._gr_btn,
        )

    def _build_gl_vignette(self, nb: ttk.Notebook) -> None:
        inner, self._vi_src, self._vi_out = self._effect_page(
            nb,
            t("effects.vignette"),
            t("effects.cinematic_vignette"),
            t("effects.darkens_the_edges_of_the_frame_drawing"),
            "_vignette",
        )

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))
        self._vi_angle = tk.StringVar(value="0.628")
        self._vi_crf = tk.StringVar(value="18")
        spin(
            opts, t("effects.strength_angle_0_1_1_5"), self._vi_angle, 0.1, 1.5, 0.05, width=6
        ).pack(anchor="w", pady=px(3))
        spin(opts, "CRF:", self._vi_crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self._vi_btn = self.make_render_btn(
            inner, t("effects.apply_vignette"), self._render_vignette, width=30
        )
        self._vi_btn.pack(pady=px(10))
        self._vi_console = self.make_console_block(inner, height=7, bg=CLR["bg"])

    def _render_vignette(self) -> None:
        src = self._vi_src.get().strip()
        out = self._vi_out.get().strip()
        if not src or not os.path.exists(src):
            messagebox.showwarning(t("common.warning"), t("common.no_input"))
            return
        if not out:
            messagebox.showwarning(t("common.warning"), t("effects.please_set_an_output_path"))
            return

        angle = self._vi_angle.get()
        crf = self._vi_crf.get()
        cmd = fx.vignette_cmd(angle, crf, out, src)
        self.run_ffmpeg(
            cmd,
            self._vi_console,
            on_done=lambda rc: self.show_result(rc, out),
            btn=self._vi_btn,
        )

    def _build_gl_lightleak(self, nb: ttk.Notebook) -> None:
        inner, self._ll_src, self._ll_out = self._effect_page(
            nb,
            t("effects.light_leak"),
            t("effects.light_leak_lens_flare"),
            t("effects.simulates_a_burst_of_warm_light_sweeping"),
            "_lightleak",
        )

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))
        self._ll_start = tk.StringVar(value="2.0")
        self._ll_dur = tk.StringVar(value="1.0")
        self._ll_colour = tk.StringVar(value="Warm Orange")
        self._ll_crf = tk.StringVar(value="18")

        spin(
            opts,
            t("effects.appear_at_s"),
            self._ll_start,
            0,
            3600,
            0.5,
            source=lambda: self._ll_src.get().strip(),
        ).pack(anchor="w", pady=px(3))
        spin(opts, t("gif_maker.duration_label"), self._ll_dur, 0.2, 5, 0.2).pack(
            anchor="w", pady=px(3)
        )
        combo(
            opts,
            t("effects.light_colour"),
            self._ll_colour,
            ["Warm Orange", "Cool White", "Golden Yellow", "Soft Pink", "Electric Blue"],
            width=16,
        ).pack(anchor="w", pady=px(3))
        spin(opts, "CRF:", self._ll_crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self._ll_btn = self.make_render_btn(
            inner, t("effects.apply_light_leak"), self._render_lightleak, width=30
        )
        self._ll_btn.pack(pady=px(10))
        self._ll_console = self.make_console_block(inner, height=7, bg=CLR["bg"])

    def _render_lightleak(self) -> None:
        begun = self._fx_begin(self._ll_src, self._ll_out, "lightleak")
        if not begun:
            return
        src, out, info = begun
        try:
            start = self._fx_num(self._ll_start, t("btn.start"), 0)
            d = self._fx_num(self._ll_dur, t("splicer.column_duration"), 0.1, 30)
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        w, h, fps, dur = fx.geometry(info)
        colour = {
            "Warm Orange": "FFA040",
            "Cool White": "E8F0FF",
            "Golden Yellow": "FFD24A",
            "Soft Pink": "FF8FB8",
            "Electric Blue": "40A0FF",
        }.get(self._ll_colour.get(), "FFA040")
        half = d / 2
        graph = fx.lightleak_graph(colour, dur, fps, h, half, start, w)
        self._fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", graph=graph),
            self._ll_crf,
            self._ll_btn,
            self._ll_console,
        )

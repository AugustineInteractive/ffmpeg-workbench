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
from tabs.visuals.effects.page import EffectPage, EffectsHost
from tabs.visuals.effects.shared import combo, lf, probe_duration, spin


class RgbSplit(EffectPage):
    """RGB split: its settings and its render."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        super().__init__(
            tab,
            nb,
            t("effects.rgb_glitch"),
            t("effects.rgb_chromatic_aberration_glitch"),
            t("effects.splits_the_red_green_and_blue_channels"),
            "_rgb",
        )
        inner = self.inner

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))

        self.offset = tk.StringVar(value="6")
        self.start = tk.StringVar(value="0")
        self.dur = tk.StringVar(value="whole video")
        self.crf = tk.StringVar(value="18")

        spin(opts, t("effects.channel_offset_px"), self.offset, 1, 40, 1).pack(
            anchor="w", pady=px(3)
        )

        r = tk.Frame(opts, bg=CLR["bg"])
        r.pack(anchor="w", pady=px(3))
        tk.Label(r, text=t("effects.apply_from_s"), bg=CLR["bg"], fg=CLR["fg"]).pack(side="left")
        tk.Entry(
            r,
            textvariable=self.start,
            width=8,
            bg=CLR["panel"],
            fg=CLR["fg"],
            insertbackground=CLR["fg"],
        ).pack(side="left", padx=px(4))
        frame_button(r, self.start, lambda: self.src.get().strip(), seconds_text).pack(side="left")
        tk.Label(r, text=t("effects.duration_s_or_whole_video"), bg=CLR["bg"], fg=CLR["fg"]).pack(
            side="left"
        )
        tk.Entry(
            r,
            textvariable=self.dur,
            width=12,
            bg=CLR["panel"],
            fg=CLR["fg"],
            insertbackground=CLR["fg"],
        ).pack(side="left", padx=px(4))
        spin(opts, "CRF:", self.crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self.btn = self.tab.make_render_btn(
            inner, t("effects.apply_rgb_glitch"), self.render, width=30
        )
        self.btn.pack(pady=px(10))
        self.console = self.tab.make_console_block(inner, height=7, bg=CLR["bg"])

    def render(self) -> None:
        src = self.src.get().strip()
        out = self.out.get().strip()
        if not src or not os.path.exists(src):
            messagebox.showwarning(t("common.warning"), t("common.no_input"))
            return
        if not out:
            messagebox.showwarning(t("common.warning"), t("effects.please_set_an_output_path"))
            return

        try:
            offset = int(self.offset.get())
            start = float(self.start.get())
        except ValueError:
            offset, start = 6, 0.0

        crf = self.crf.get()
        dur_str = self.dur.get().strip()
        whole = dur_str.lower() == "whole video"
        total = probe_duration(src)
        end = total if whole else (start + float(dur_str))

        enable = f"between(t,{start},{end})"

        # Split channels, offset R right, B left, keep G centre
        # Then blend with addition
        cmd = fx.rgb_cmd(crf, enable, offset, out, src)
        self.tab.run_ffmpeg(
            cmd,
            self.console,
            on_done=lambda rc: self.tab.show_result(rc, out),
            btn=self.btn,
        )


class Vhs(EffectPage):
    """VHS: its settings and its render."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        super().__init__(
            tab,
            nb,
            t("effects.vhs_retro"),
            t("effects.vhs_retro_effect"),
            t("effects.simulates_a_degraded_vhs_tape_colour_bleed"),
            "_vhs",
        )
        inner = self.inner

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))
        self.strength = tk.StringVar(value="Medium")
        self.crf = tk.StringVar(value="18")

        combo(
            opts,
            t("lut.intensity_label"),
            self.strength,
            ["Subtle", "Medium", "Heavy"],
            width=10,
        ).pack(anchor="w", pady=px(3))
        spin(opts, "CRF:", self.crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self.btn = self.tab.make_render_btn(
            inner, t("effects.apply_vhs_effect"), self.render, width=30
        )
        self.btn.pack(pady=px(10))
        self.console = self.tab.make_console_block(inner, height=7, bg=CLR["bg"])

    def render(self) -> None:
        src = self.src.get().strip()
        out = self.out.get().strip()
        if not src or not os.path.exists(src):
            messagebox.showwarning(t("common.warning"), t("common.no_input"))
            return
        if not out:
            messagebox.showwarning(t("common.warning"), t("effects.please_set_an_output_path"))
            return

        crf = self.crf.get()
        level = self.strength.get()

        # Noise strength / chroma blur / scanline opacity by level
        params = {
            "Subtle": (15, 1, 1.5, 0.10),
            "Medium": (35, 2, 2.5, 0.18),
            "Heavy": (60, 3, 4.0, 0.28),
        }
        noise, chroma_blur, luma_blur, scan_alpha = params.get(level, params["Medium"])
        luma_blur = min(float(luma_blur), 2.0)  # unsharp accepts -2..5

        cmd = fx.vhs_cmd(chroma_blur, crf, luma_blur, noise, out, scan_alpha, src)
        self.tab.run_ffmpeg(
            cmd,
            self.console,
            on_done=lambda rc: self.tab.show_result(rc, out),
            btn=self.btn,
        )


class Grain(EffectPage):
    """Grain: its settings and its render."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        super().__init__(
            tab,
            nb,
            t("effects.film_grain"),
            t("effects.film_grain_cinematic_noise"),
            t("effects.adds_organic_temporal_film_grain_used_by"),
            "_grain",
        )
        inner = self.inner

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))
        self.amount = tk.StringVar(value="20")
        self.crf = tk.StringVar(value="18")
        spin(opts, t("effects.grain_amount_0_100"), self.amount, 1, 100, 5).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, "CRF:", self.crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self.btn = self.tab.make_render_btn(
            inner, t("effects.apply_film_grain"), self.render, width=30
        )
        self.btn.pack(pady=px(10))
        self.console = self.tab.make_console_block(inner, height=7, bg=CLR["bg"])

    def render(self) -> None:
        src = self.src.get().strip()
        out = self.out.get().strip()
        if not src or not os.path.exists(src):
            messagebox.showwarning(t("common.warning"), t("common.no_input"))
            return
        if not out:
            messagebox.showwarning(t("common.warning"), t("effects.please_set_an_output_path"))
            return

        try:
            amount = int(self.amount.get())
        except ValueError:
            amount = 20

        crf = self.crf.get()
        cmd = fx.grain_cmd(amount, crf, out, src)
        self.tab.run_ffmpeg(
            cmd,
            self.console,
            on_done=lambda rc: self.tab.show_result(rc, out),
            btn=self.btn,
        )


class Vignette(EffectPage):
    """Vignette: its settings and its render."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        super().__init__(
            tab,
            nb,
            t("effects.vignette"),
            t("effects.cinematic_vignette"),
            t("effects.darkens_the_edges_of_the_frame_drawing"),
            "_vignette",
        )
        inner = self.inner

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))
        self.angle = tk.StringVar(value="0.628")
        self.crf = tk.StringVar(value="18")
        spin(opts, t("effects.strength_angle_0_1_1_5"), self.angle, 0.1, 1.5, 0.05, width=6).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, "CRF:", self.crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self.btn = self.tab.make_render_btn(
            inner, t("effects.apply_vignette"), self.render, width=30
        )
        self.btn.pack(pady=px(10))
        self.console = self.tab.make_console_block(inner, height=7, bg=CLR["bg"])

    def render(self) -> None:
        src = self.src.get().strip()
        out = self.out.get().strip()
        if not src or not os.path.exists(src):
            messagebox.showwarning(t("common.warning"), t("common.no_input"))
            return
        if not out:
            messagebox.showwarning(t("common.warning"), t("effects.please_set_an_output_path"))
            return

        angle = self.angle.get()
        crf = self.crf.get()
        cmd = fx.vignette_cmd(angle, crf, out, src)
        self.tab.run_ffmpeg(
            cmd,
            self.console,
            on_done=lambda rc: self.tab.show_result(rc, out),
            btn=self.btn,
        )


class LightLeak(EffectPage):
    """Light leak: its settings and its render."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        super().__init__(
            tab,
            nb,
            t("effects.light_leak"),
            t("effects.light_leak_lens_flare"),
            t("effects.simulates_a_burst_of_warm_light_sweeping"),
            "_lightleak",
        )
        inner = self.inner

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))
        self.start = tk.StringVar(value="2.0")
        self.dur = tk.StringVar(value="1.0")
        self.colour = tk.StringVar(value="Warm Orange")
        self.crf = tk.StringVar(value="18")

        spin(
            opts,
            t("effects.appear_at_s"),
            self.start,
            0,
            3600,
            0.5,
            source=lambda: self.src.get().strip(),
        ).pack(anchor="w", pady=px(3))
        spin(opts, t("gif_maker.duration_label"), self.dur, 0.2, 5, 0.2).pack(
            anchor="w", pady=px(3)
        )
        combo(
            opts,
            t("effects.light_colour"),
            self.colour,
            ["Warm Orange", "Cool White", "Golden Yellow", "Soft Pink", "Electric Blue"],
            width=16,
        ).pack(anchor="w", pady=px(3))
        spin(opts, "CRF:", self.crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self.btn = self.tab.make_render_btn(
            inner, t("effects.apply_light_leak"), self.render, width=30
        )
        self.btn.pack(pady=px(10))
        self.console = self.tab.make_console_block(inner, height=7, bg=CLR["bg"])

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "lightleak")
        if not begun:
            return
        src, out, info = begun
        try:
            start = self.tab.fx_num(self.start, t("btn.start"), 0)
            d = self.tab.fx_num(self.dur, t("splicer.column_duration"), 0.1, 30)
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self.tab)
            return
        w, h, fps, dur = fx.geometry(info)
        colour = {
            "Warm Orange": "FFA040",
            "Cool White": "E8F0FF",
            "Golden Yellow": "FFD24A",
            "Soft Pink": "FF8FB8",
            "Electric Blue": "40A0FF",
        }.get(self.colour.get(), "FFA040")
        half = d / 2
        graph = fx.lightleak_graph(colour, dur, fps, h, half, start, w)
        self.tab.fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", graph=graph),
            self.crf,
            self.btn,
            self.console,
        )


class Glitch:
    """The Glitch & Vibe pages - RGB split, VHS, film grain, vignette, light leak: one tab, with an inner tab each."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        outer = ttk.Frame(nb)
        nb.add(outer, text=t("effects.glitch_vibe"))
        gl_nb = ttk.Notebook(outer)
        gl_nb.pack(fill="both", expand=True, padx=px(8), pady=px(8))
        self.rgb_split = RgbSplit(tab, gl_nb)
        self.vhs = Vhs(tab, gl_nb)
        self.grain = Grain(tab, gl_nb)
        self.vignette = Vignette(tab, gl_nb)
        self.light_leak = LightLeak(tab, gl_nb)

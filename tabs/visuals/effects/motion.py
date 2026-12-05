"""Special Effects: the Motion pages - camera shake, zoom punch, Ken Burns, whip pan."""

from __future__ import annotations

import os
import tkinter as tk
from functools import partial
from tkinter import messagebox, ttk

from core import tasks
from core.i18n import t
from core.ops import effects as fx
from core.ops.shared import RenderJob
from core.scaling import px
from tabs.base_tab import CLR
from tabs.kit.time_fields import frame_button, seconds_text
from tabs.visuals.effects.glitch import GlitchPart
from tabs.visuals.effects.shared import KB_PANS, combo, lf, probe_length_and_size, spin


class MotionPart(GlitchPart):
    """Special Effects: the Motion pages - camera shake, zoom punch, Ken Burns, whip pan."""

    def _build_motion_tab(self, nb: ttk.Notebook) -> None:
        outer = ttk.Frame(nb)
        nb.add(outer, text=t("effects.motion"))
        mo_nb = ttk.Notebook(outer)
        mo_nb.pack(fill="both", expand=True, padx=px(8), pady=px(8))
        self._build_mo_shake(mo_nb)
        self._build_mo_zoompunch(mo_nb)
        self._build_mo_kenburns(mo_nb)
        self._build_mo_whippan(mo_nb)

    def _build_mo_shake(self, nb: ttk.Notebook) -> None:
        inner, self._sh_src, self._sh_out = self._effect_page(
            nb,
            t("effects.camera_shake"),
            t("effects.camera_shake_2"),
            t("effects.simulates_an_unstabilised_handheld_camera_apply"),
            "_shake",
        )

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))
        self._sh_amp = tk.StringVar(value="10")
        self._sh_speed = tk.StringVar(value="Normal")
        self._sh_start = tk.StringVar(value="0")
        self._sh_dur = tk.StringVar(value="whole video")
        self._sh_crf = tk.StringVar(value="18")

        spin(opts, t("effects.amplitude_px"), self._sh_amp, 2, 60, 2).pack(anchor="w", pady=px(3))
        combo(
            opts,
            t("effects.shake_speed"),
            self._sh_speed,
            ["Slow", "Normal", "Fast", "Violent"],
            width=10,
        ).pack(anchor="w", pady=px(3))
        r = tk.Frame(opts, bg=CLR["bg"])
        r.pack(anchor="w", pady=px(3))
        tk.Label(r, text=t("common.start_s"), bg=CLR["bg"], fg=CLR["fg"]).pack(side="left")
        tk.Entry(
            r,
            textvariable=self._sh_start,
            width=8,
            bg=CLR["panel"],
            fg=CLR["fg"],
            insertbackground=CLR["fg"],
        ).pack(side="left", padx=px(4))
        frame_button(r, self._sh_start, lambda: self._sh_src.get().strip(), seconds_text).pack(
            side="left"
        )
        tk.Label(r, text=t("effects.duration_s_whole_video"), bg=CLR["bg"], fg=CLR["fg"]).pack(
            side="left"
        )
        tk.Entry(
            r,
            textvariable=self._sh_dur,
            width=14,
            bg=CLR["panel"],
            fg=CLR["fg"],
            insertbackground=CLR["fg"],
        ).pack(side="left", padx=px(4))
        spin(opts, "CRF:", self._sh_crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self._sh_btn = self.make_render_btn(
            inner, t("effects.apply_camera_shake"), self._render_shake, width=30
        )
        self._sh_btn.pack(pady=px(10))
        self._sh_console = self.make_console_block(inner, height=7, bg=CLR["bg"])

    def _render_shake(self) -> None:
        src = self._sh_src.get().strip()
        out = self._sh_out.get().strip()
        if not src or not os.path.exists(src):
            messagebox.showwarning(t("common.warning"), t("common.no_input"))
            return
        if not out:
            messagebox.showwarning(t("common.warning"), t("effects.please_set_an_output_path"))
            return

        # read the settings here, on the UI thread; only the probe runs in the background
        try:
            amp = int(self._sh_amp.get())
            start = float(self._sh_start.get())
        except ValueError:
            amp, start = 10, 0.0

        crf = self._sh_crf.get()
        speed_map = {"Slow": (7, 13), "Normal": (19, 31), "Fast": (37, 53), "Violent": (61, 79)}
        freq1, freq2 = speed_map.get(self._sh_speed.get(), (19, 31))

        dur_str = self._sh_dur.get().strip()
        try:
            span = None if dur_str.lower() == "whole video" else float(dur_str)
        except ValueError:
            messagebox.showwarning(
                t("common.warning"),
                t("effects.duration_must_be_seconds_or_whole_video", dur_str=dur_str),
            )
            return

        shake = fx.Shake(amp=amp, start=start, span=span, freq1=freq1, freq2=freq2, crf=crf)

        def _start(probed: tuple[float, tuple[int, int]]) -> None:
            total, size = probed
            cmd = fx.shake_cmd(src, out, size, total, shake)
            self.run_ffmpeg(
                cmd,
                self._sh_console,
                on_done=lambda rc: self.show_result(rc, out),
                btn=self._sh_btn,
            )

        tasks.submit(partial(probe_length_and_size, src), on_done=_start, name="render_shake")

    def _build_mo_zoompunch(self, nb: ttk.Notebook) -> None:
        inner, self._zp_src, self._zp_out = self._effect_page(
            nb,
            t("effects.zoom_punch"),
            t("effects.zoom_punch_impact_zoom"),
            t("effects.a_sudden_very_fast_zoom_in_at"),
            "_zoompunch",
        )

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))
        self._zp_at = tk.StringVar(value="5.0")
        self._zp_zoom = tk.StringVar(value="1.4")
        self._zp_attack = tk.StringVar(value="0.1")
        self._zp_hold = tk.StringVar(value="0.3")
        self._zp_release = tk.StringVar(value="0.5")
        self._zp_crf = tk.StringVar(value="18")

        spin(
            opts,
            t("effects.punch_at_s"),
            self._zp_at,
            0,
            3600,
            0.5,
            source=lambda: self._zp_src.get().strip(),
        ).pack(anchor="w", pady=px(3))
        spin(opts, t("effects.zoom_factor"), self._zp_zoom, 1.1, 4, 0.05).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, t("effects.attack_s"), self._zp_attack, 0.03, 0.5, 0.02).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, t("effects.hold_at_peak_s"), self._zp_hold, 0.05, 2, 0.05).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, t("effects.release_ease_s"), self._zp_release, 0.1, 3, 0.1).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, "CRF:", self._zp_crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self._zp_btn = self.make_render_btn(
            inner, t("effects.apply_zoom_punch"), self._render_zoompunch, width=30
        )
        self._zp_btn.pack(pady=px(10))
        self._zp_console = self.make_console_block(inner, height=7, bg=CLR["bg"])

    def _render_zoompunch(self) -> None:
        begun = self._fx_begin(self._zp_src, self._zp_out, "zoompunch")
        if not begun:
            return
        src, out, info = begun
        try:
            at = self._fx_num(self._zp_at, "At", 0)
            z = self._fx_num(self._zp_zoom, t("effects.zoom"), 1.0, 5)
            a = self._fx_num(self._zp_attack, t("effects.attack"), 0.01, 10)
            hold = self._fx_num(self._zp_hold, t("effects.hold"), 0, 10)
            rel = self._fx_num(self._zp_release, t("effects.release"), 0.01, 10)
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        w, h, fps, _dur = fx.geometry(info)
        t1, t2, t3 = at + a, at + a + hold, at + a + hold + rel
        zexpr = (
            f"if(lt(it,{at:.3f}),1,if(lt(it,{t1:.3f}),1+({z}-1)*(it-{at:.3f})/{a:.3f},"
            f"if(lt(it,{t2:.3f}),{z},if(lt(it,{t3:.3f}),{z}-({z}-1)*(it-{t2:.3f})/{rel:.3f},1))))"
        )
        graph = fx.zoompunch_graph(fps, h, w, zexpr)
        self._fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", chain=graph),
            self._zp_crf,
            self._zp_btn,
            self._zp_console,
        )

    def _build_mo_kenburns(self, nb: ttk.Notebook) -> None:
        inner, self._kb_src, self._kb_out = self._effect_page(
            nb,
            t("effects.ken_burns"),
            t("effects.ken_burns_pan_zoom"),
            t("effects.a_slow_cinematic_pan_and_zoom_across"),
            "_kenburns",
        )

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))
        self._kb_zoom_start = tk.StringVar(value="1.0")
        self._kb_zoom_end = tk.StringVar(value="1.15")
        self._kb_dir = tk.StringVar(value=next(iter(KB_PANS)))
        self._kb_crf = tk.StringVar(value="18")

        spin(opts, t("effects.zoom_start"), self._kb_zoom_start, 1.0, 2.0, 0.05).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, t("effects.zoom_end"), self._kb_zoom_end, 1.0, 2.0, 0.05).pack(
            anchor="w", pady=px(3)
        )
        combo(
            opts,
            t("effects.pan_direction"),
            self._kb_dir,
            list(KB_PANS),
            width=18,
        ).pack(anchor="w", pady=px(3))
        spin(opts, "CRF:", self._kb_crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self._kb_btn = self.make_render_btn(
            inner, t("effects.apply_ken_burns"), self._render_kenburns, width=30
        )
        self._kb_btn.pack(pady=px(10))
        self._kb_console = self.make_console_block(inner, height=7, bg=CLR["bg"])

    def _render_kenburns(self) -> None:
        begun = self._fx_begin(self._kb_src, self._kb_out, "kenburns")
        if not begun:
            return
        src, out, info = begun
        try:
            z0 = self._fx_num(self._kb_zoom_start, t("effects.start_zoom"), 1.0, 5)
            z1 = self._fx_num(self._kb_zoom_end, t("effects.end_zoom"), 1.0, 5)
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        w, h, fps, dur = fx.geometry(info)
        p = f"it/{max(dur, 0.1):.3f}"
        d = KB_PANS.get(self._kb_dir.get(), "centre")
        x, y = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
        if d == "left":
            x = f"(iw-iw/zoom)*{p}"
        elif d == "right":
            x = f"(iw-iw/zoom)*(1-{p})"
        elif d == "top":
            y = f"(ih-ih/zoom)*{p}"
        elif d == "bottom":
            y = f"(ih-ih/zoom)*(1-{p})"
        graph = fx.kenburns_graph(fps, h, p, w, x, y, z0, z1)
        self._fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", chain=graph),
            self._kb_crf,
            self._kb_btn,
            self._kb_console,
        )

    def _build_mo_whippan(self, nb: ttk.Notebook) -> None:
        inner, self._wp_src, self._wp_out = self._effect_page(
            nb,
            t("effects.whip_pan_blur"),
            t("effects.whip_pan_motion_blur"),
            t("effects.adds_an_extreme_horizontal_or_vertical_motion"),
            "_whippan",
        )

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))
        self._wp_at = tk.StringVar(value="5.0")
        self._wp_dur = tk.StringVar(value="0.3")
        self._wp_dir = tk.StringVar(value="Horizontal")
        self._wp_str = tk.StringVar(value="40")
        self._wp_crf = tk.StringVar(value="18")

        spin(
            opts,
            t("effects.apply_at_s"),
            self._wp_at,
            0,
            3600,
            0.5,
            source=lambda: self._wp_src.get().strip(),
        ).pack(anchor="w", pady=px(3))
        spin(opts, t("gif_maker.duration_label"), self._wp_dur, 0.1, 2, 0.05).pack(
            anchor="w", pady=px(3)
        )
        combo(opts, t("zoom.direction"), self._wp_dir, ["Horizontal", "Vertical"], width=12).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, t("effects.blur_strength"), self._wp_str, 5, 120, 5).pack(anchor="w", pady=px(3))
        spin(opts, "CRF:", self._wp_crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self._wp_btn = self.make_render_btn(
            inner, t("effects.apply_whip_pan_blur"), self._render_whippan, width=30
        )
        self._wp_btn.pack(pady=px(10))
        self._wp_console = self.make_console_block(inner, height=7, bg=CLR["bg"])

    def _render_whippan(self) -> None:
        begun = self._fx_begin(self._wp_src, self._wp_out, "whippan")
        if not begun:
            return
        src, out, info = begun
        try:
            at = self._fx_num(self._wp_at, "At", 0)
            d = self._fx_num(self._wp_dur, t("splicer.column_duration"), 0.01, 10)
            strength = int(self._fx_num(self._wp_str, t("region_blur.strength_col"), 1, 500))
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        w, h, _fps, _dur = fx.geometry(info)
        horizontal = self._wp_dir.get() != "Vertical"
        size = max(1, min(strength, (w if horizontal else h) // 2 - 1))
        sx, sy = (size, 1) if horizontal else (1, size)
        graph = fx.whippan_graph(at, d, sx, sy)
        self._fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", chain=graph),
            self._wp_crf,
            self._wp_btn,
            self._wp_console,
        )

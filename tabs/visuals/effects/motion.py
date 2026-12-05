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
from tabs.visuals.effects.page import EffectPage, EffectsHost
from tabs.visuals.effects.shared import KB_PANS, combo, lf, probe_length_and_size, spin


class Shake(EffectPage):
    """Shake: its settings and its render."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        super().__init__(
            tab,
            nb,
            t("effects.camera_shake"),
            t("effects.camera_shake_2"),
            t("effects.simulates_an_unstabilised_handheld_camera_apply"),
            "_shake",
        )
        inner = self.inner

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))
        self.amp = tk.StringVar(value="10")
        self.speed = tk.StringVar(value="Normal")
        self.start = tk.StringVar(value="0")
        self.dur = tk.StringVar(value="whole video")
        self.crf = tk.StringVar(value="18")

        spin(opts, t("effects.amplitude_px"), self.amp, 2, 60, 2).pack(anchor="w", pady=px(3))
        combo(
            opts,
            t("effects.shake_speed"),
            self.speed,
            ["Slow", "Normal", "Fast", "Violent"],
            width=10,
        ).pack(anchor="w", pady=px(3))
        r = tk.Frame(opts, bg=CLR["bg"])
        r.pack(anchor="w", pady=px(3))
        tk.Label(r, text=t("common.start_s"), bg=CLR["bg"], fg=CLR["fg"]).pack(side="left")
        tk.Entry(
            r,
            textvariable=self.start,
            width=8,
            bg=CLR["panel"],
            fg=CLR["fg"],
            insertbackground=CLR["fg"],
        ).pack(side="left", padx=px(4))
        frame_button(r, self.start, lambda: self.src.get().strip(), seconds_text).pack(side="left")
        tk.Label(r, text=t("effects.duration_s_whole_video"), bg=CLR["bg"], fg=CLR["fg"]).pack(
            side="left"
        )
        tk.Entry(
            r,
            textvariable=self.dur,
            width=14,
            bg=CLR["panel"],
            fg=CLR["fg"],
            insertbackground=CLR["fg"],
        ).pack(side="left", padx=px(4))
        spin(opts, "CRF:", self.crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self.btn = self.tab.make_render_btn(
            inner, t("effects.apply_camera_shake"), self.render, width=30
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

        # read the settings here, on the UI thread; only the probe runs in the background
        try:
            amp = int(self.amp.get())
            start = float(self.start.get())
        except ValueError:
            amp, start = 10, 0.0

        crf = self.crf.get()
        speed_map = {"Slow": (7, 13), "Normal": (19, 31), "Fast": (37, 53), "Violent": (61, 79)}
        freq1, freq2 = speed_map.get(self.speed.get(), (19, 31))

        dur_str = self.dur.get().strip()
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
            self.tab.run_ffmpeg(
                cmd,
                self.console,
                on_done=lambda rc: self.tab.show_result(rc, out),
                btn=self.btn,
            )

        tasks.submit(partial(probe_length_and_size, src), on_done=_start, name="render_shake")


class ZoomPunch(EffectPage):
    """Zoom punch: its settings and its render."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        super().__init__(
            tab,
            nb,
            t("effects.zoom_punch"),
            t("effects.zoom_punch_impact_zoom"),
            t("effects.a_sudden_very_fast_zoom_in_at"),
            "_zoompunch",
        )
        inner = self.inner

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))
        self.at = tk.StringVar(value="5.0")
        self.zoom = tk.StringVar(value="1.4")
        self.attack = tk.StringVar(value="0.1")
        self.hold = tk.StringVar(value="0.3")
        self.release = tk.StringVar(value="0.5")
        self.crf = tk.StringVar(value="18")

        spin(
            opts,
            t("effects.punch_at_s"),
            self.at,
            0,
            3600,
            0.5,
            source=lambda: self.src.get().strip(),
        ).pack(anchor="w", pady=px(3))
        spin(opts, t("effects.zoom_factor"), self.zoom, 1.1, 4, 0.05).pack(anchor="w", pady=px(3))
        spin(opts, t("effects.attack_s"), self.attack, 0.03, 0.5, 0.02).pack(anchor="w", pady=px(3))
        spin(opts, t("effects.hold_at_peak_s"), self.hold, 0.05, 2, 0.05).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, t("effects.release_ease_s"), self.release, 0.1, 3, 0.1).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, "CRF:", self.crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self.btn = self.tab.make_render_btn(
            inner, t("effects.apply_zoom_punch"), self.render, width=30
        )
        self.btn.pack(pady=px(10))
        self.console = self.tab.make_console_block(inner, height=7, bg=CLR["bg"])

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "zoompunch")
        if not begun:
            return
        src, out, info = begun
        try:
            at = self.tab.fx_num(self.at, "At", 0)
            z = self.tab.fx_num(self.zoom, t("effects.zoom"), 1.0, 5)
            a = self.tab.fx_num(self.attack, t("effects.attack"), 0.01, 10)
            hold = self.tab.fx_num(self.hold, t("effects.hold"), 0, 10)
            rel = self.tab.fx_num(self.release, t("effects.release"), 0.01, 10)
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self.tab)
            return
        w, h, fps, _dur = fx.geometry(info)
        t1, t2, t3 = at + a, at + a + hold, at + a + hold + rel
        zexpr = (
            f"if(lt(it,{at:.3f}),1,if(lt(it,{t1:.3f}),1+({z}-1)*(it-{at:.3f})/{a:.3f},"
            f"if(lt(it,{t2:.3f}),{z},if(lt(it,{t3:.3f}),{z}-({z}-1)*(it-{t2:.3f})/{rel:.3f},1))))"
        )
        graph = fx.zoompunch_graph(fps, h, w, zexpr)
        self.tab.fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", chain=graph),
            self.crf,
            self.btn,
            self.console,
        )


class KenBurns(EffectPage):
    """Ken burns: its settings and its render."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        super().__init__(
            tab,
            nb,
            t("effects.ken_burns"),
            t("effects.ken_burns_pan_zoom"),
            t("effects.a_slow_cinematic_pan_and_zoom_across"),
            "_kenburns",
        )
        inner = self.inner

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))
        self.zoom_start = tk.StringVar(value="1.0")
        self.zoom_end = tk.StringVar(value="1.15")
        self.dir = tk.StringVar(value=next(iter(KB_PANS)))
        self.crf = tk.StringVar(value="18")

        spin(opts, t("effects.zoom_start"), self.zoom_start, 1.0, 2.0, 0.05).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, t("effects.zoom_end"), self.zoom_end, 1.0, 2.0, 0.05).pack(
            anchor="w", pady=px(3)
        )
        combo(
            opts,
            t("effects.pan_direction"),
            self.dir,
            list(KB_PANS),
            width=18,
        ).pack(anchor="w", pady=px(3))
        spin(opts, "CRF:", self.crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self.btn = self.tab.make_render_btn(
            inner, t("effects.apply_ken_burns"), self.render, width=30
        )
        self.btn.pack(pady=px(10))
        self.console = self.tab.make_console_block(inner, height=7, bg=CLR["bg"])

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "kenburns")
        if not begun:
            return
        src, out, info = begun
        try:
            z0 = self.tab.fx_num(self.zoom_start, t("effects.start_zoom"), 1.0, 5)
            z1 = self.tab.fx_num(self.zoom_end, t("effects.end_zoom"), 1.0, 5)
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self.tab)
            return
        w, h, fps, dur = fx.geometry(info)
        p = f"it/{max(dur, 0.1):.3f}"
        d = KB_PANS.get(self.dir.get(), "centre")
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
        self.tab.fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", chain=graph),
            self.crf,
            self.btn,
            self.console,
        )


class WhipPan(EffectPage):
    """Whip pan: its settings and its render."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        super().__init__(
            tab,
            nb,
            t("effects.whip_pan_blur"),
            t("effects.whip_pan_motion_blur"),
            t("effects.adds_an_extreme_horizontal_or_vertical_motion"),
            "_whippan",
        )
        inner = self.inner

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))
        self.at = tk.StringVar(value="5.0")
        self.dur = tk.StringVar(value="0.3")
        self.dir = tk.StringVar(value="Horizontal")
        self.str = tk.StringVar(value="40")
        self.crf = tk.StringVar(value="18")

        spin(
            opts,
            t("effects.apply_at_s"),
            self.at,
            0,
            3600,
            0.5,
            source=lambda: self.src.get().strip(),
        ).pack(anchor="w", pady=px(3))
        spin(opts, t("gif_maker.duration_label"), self.dur, 0.1, 2, 0.05).pack(
            anchor="w", pady=px(3)
        )
        combo(opts, t("zoom.direction"), self.dir, ["Horizontal", "Vertical"], width=12).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, t("effects.blur_strength"), self.str, 5, 120, 5).pack(anchor="w", pady=px(3))
        spin(opts, "CRF:", self.crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self.btn = self.tab.make_render_btn(
            inner, t("effects.apply_whip_pan_blur"), self.render, width=30
        )
        self.btn.pack(pady=px(10))
        self.console = self.tab.make_console_block(inner, height=7, bg=CLR["bg"])

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "whippan")
        if not begun:
            return
        src, out, info = begun
        try:
            at = self.tab.fx_num(self.at, "At", 0)
            d = self.tab.fx_num(self.dur, t("splicer.column_duration"), 0.01, 10)
            strength = int(self.tab.fx_num(self.str, t("region_blur.strength_col"), 1, 500))
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self.tab)
            return
        w, h, _fps, _dur = fx.geometry(info)
        horizontal = self.dir.get() != "Vertical"
        size = max(1, min(strength, (w if horizontal else h) // 2 - 1))
        sx, sy = (size, 1) if horizontal else (1, size)
        graph = fx.whippan_graph(at, d, sx, sy)
        self.tab.fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", chain=graph),
            self.crf,
            self.btn,
            self.console,
        )


class Motion:
    """The Motion pages - camera shake, zoom punch, Ken Burns, whip pan: one tab, with an inner tab each."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        outer = ttk.Frame(nb)
        nb.add(outer, text=t("effects.motion"))
        mo_nb = ttk.Notebook(outer)
        mo_nb.pack(fill="both", expand=True, padx=px(8), pady=px(8))
        self.shake = Shake(tab, mo_nb)
        self.zoom_punch = ZoomPunch(tab, mo_nb)
        self.ken_burns = KenBurns(tab, mo_nb)
        self.whip_pan = WhipPan(tab, mo_nb)

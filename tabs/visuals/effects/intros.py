"""Special Effects: the Intros pages - fade in, zoom burst, slide in, spin in, split open."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from core.i18n import t, t_or
from core.ops import effects as fx
from core.ops.effects import first_visible_time
from core.ops.shared import RenderJob
from core.scaling import px
from tabs.base_tab import CLR
from tabs.visuals.effects.page import EffectPage, EffectsHost
from tabs.visuals.effects.shared import SPLIT_AXES, combo, lf, spin


class FadeIn(EffectPage):
    """Fade in: its settings and its render."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        super().__init__(
            tab,
            nb,
            t("effects.fade_in"),
            t("effects.fade_in_from_static_frame"),
            t("effects.a_still_frame_from_the_start_of"),
            "_fadein",
        )
        inner = self.inner

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))

        self.dur = tk.StringVar(value="2.5")
        self.start = tk.StringVar(value="auto")
        self.crf = tk.StringVar(value="18")

        r = spin(opts, t("muter.fade_label"), self.dur, 0.5, 10, 0.5)
        r.pack(anchor="w", pady=px(3))

        r2 = tk.Frame(opts, bg=CLR["bg"])
        r2.pack(anchor="w", pady=px(3))
        tk.Label(r2, text=t("effects.still_frame_source"), bg=CLR["bg"], fg=CLR["fg"]).pack(
            side="left"
        )
        for val, lbl in [
            ("auto", t_or("effects.auto_first_non_black", "Auto (first non-black)")),
            ("custom", t_or("effects.custom_timestamp_s", "Custom timestamp (s):")),
        ]:
            tk.Radiobutton(
                r2,
                text=lbl,
                value=val,
                variable=self.start,
                bg=CLR["bg"],
                fg=CLR["fg"],
                selectcolor=CLR["panel"],
                activebackground=CLR["bg"],
            ).pack(side="left", padx=px(8))
        self.custom_t = tk.StringVar(value="2.0")
        tk.Entry(
            r2,
            textvariable=self.custom_t,
            width=6,
            bg=CLR["panel"],
            fg=CLR["fg"],
            insertbackground=CLR["fg"],
        ).pack(side="left", padx=px(4))

        r3 = spin(opts, t("effects.crf_quality"), self.crf, 12, 30, 1)
        r3.pack(anchor="w", pady=px(3))

        self.btn = self.tab.make_render_btn(
            inner, t("effects.apply_fade_in"), self.render, width=30
        )
        self.btn.pack(pady=px(10))
        self.console = self.tab.make_console_block(inner, height=7, bg=CLR["bg"])

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "fadein")
        if not begun:
            return
        src, out, info = begun
        try:
            fade = self.tab.fx_num(self.dur, t("effects.fade_duration"), 0.1, 60)
            custom = (
                None
                if self.start.get() == "auto"
                else self.tab.fx_num(self.custom_t, t("chapter_markers.timestamp_col"), 0)
            )
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self.tab)
            return
        _w, _h, _fps, dur = fx.geometry(info)
        still_at = custom if custom is not None else first_visible_time(src)
        still_at = max(0.0, min(still_at, max(0.0, dur - 0.1)))
        self.tab.log(self.console, t("effects.still_frame_at_still_at_2f_s", still_at=still_at))
        graph = fx.fadein_graph(fade, still_at)
        self.tab.fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", graph=graph),
            self.crf,
            self.btn,
            self.console,
        )


class ZoomBurst(EffectPage):
    """Zoom burst: its settings and its render."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        super().__init__(
            tab,
            nb,
            t("effects.zoom_burst"),
            t("effects.zoom_burst_in"),
            t("effects.the_video_starts_massively_zoomed_in_and"),
            "_zoomburst",
        )
        inner = self.inner

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))

        self.dur = tk.StringVar(value="1.5")
        self.zoom = tk.StringVar(value="3.0")
        self.crf = tk.StringVar(value="18")

        spin(opts, t("effects.burst_duration_s"), self.dur, 0.3, 5, 0.1).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, t("effects.starting_zoom_factor"), self.zoom, 1.5, 8, 0.5).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, t("effects.crf_quality"), self.crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self.btn = self.tab.make_render_btn(
            inner, t("effects.apply_zoom_burst"), self.render, width=30
        )
        self.btn.pack(pady=px(10))
        self.console = self.tab.make_console_block(inner, height=7, bg=CLR["bg"])

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "zoomburst")
        if not begun:
            return
        src, out, info = begun
        try:
            d = self.tab.fx_num(self.dur, t("splicer.column_duration"), 0.1, 30)
            z = self.tab.fx_num(self.zoom, t("effects.zoom"), 1.0, 10)
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self.tab)
            return
        w, h, fps, _dur = fx.geometry(info)
        n = max(1, round(d * (info.require_video().fps or 30)))
        graph = fx.zoomburst_graph(fps, h, n, w, z)
        self.tab.fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", chain=graph),
            self.crf,
            self.btn,
            self.console,
        )


class SlideIn(EffectPage):
    """Slide in: its settings and its render."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        super().__init__(
            tab,
            nb,
            t("effects.slide_in"),
            t("effects.slide_in_2"),
            t("effects.the_video_frame_slides_onto_a_black"),
            "_slidein",
        )
        inner = self.inner

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))

        self.dir = tk.StringVar(value="Left")
        self.dur = tk.StringVar(value="1.2")
        self.crf = tk.StringVar(value="18")

        combo(
            opts,
            t("effects.slide_from"),
            self.dir,
            ["Left", "Right", "Top", "Bottom"],
            width=12,
        ).pack(anchor="w", pady=px(3))
        spin(opts, t("effects.slide_duration_s"), self.dur, 0.2, 5, 0.1).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, "CRF:", self.crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self.btn = self.tab.make_render_btn(
            inner, t("effects.apply_slide_in"), self.render, width=30
        )
        self.btn.pack(pady=px(10))
        self.console = self.tab.make_console_block(inner, height=7, bg=CLR["bg"])

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "slidein")
        if not begun:
            return
        src, out, info = begun
        try:
            d = self.tab.fx_num(self.dur, t("splicer.column_duration"), 0.1, 30)
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self.tab)
            return
        ease = f"pow(1-t/{d:.3f},2)"
        direction = self.dir.get().lower()
        x, y = "0", "0"
        if "right" in direction:
            x = f"if(lt(t,{d:.3f}),W*{ease},0)"
        elif "top" in direction or "up" in direction:
            y = f"if(lt(t,{d:.3f}),-H*{ease},0)"
        elif "bottom" in direction or "down" in direction:
            y = f"if(lt(t,{d:.3f}),H*{ease},0)"
        else:
            x = f"if(lt(t,{d:.3f}),-W*{ease},0)"
        graph = fx.slidein_graph(x, y)
        self.tab.fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", graph=graph),
            self.crf,
            self.btn,
            self.console,
        )


class SpinIn(EffectPage):
    """Spin in: its settings and its render."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        super().__init__(
            tab,
            nb,
            t("effects.spin_in"),
            t("effects.spin_in_2"),
            t("effects.the_video_rotates_in_from_a_small"),
            "_spinin",
        )
        inner = self.inner

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))

        self.dur = tk.StringVar(value="1.5")
        self.turns = tk.StringVar(value="1")
        self.crf = tk.StringVar(value="18")

        spin(opts, t("effects.spin_duration_s"), self.dur, 0.3, 5, 0.1).pack(anchor="w", pady=px(3))
        spin(opts, t("effects.number_of_rotations"), self.turns, 1, 5, 1).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, "CRF:", self.crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self.btn = self.tab.make_render_btn(
            inner, t("effects.apply_spin_in"), self.render, width=30
        )
        self.btn.pack(pady=px(10))
        self.console = self.tab.make_console_block(inner, height=7, bg=CLR["bg"])

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "spinin")
        if not begun:
            return
        src, out, info = begun
        try:
            d = self.tab.fx_num(self.dur, t("splicer.column_duration"), 0.1, 30)
            turns = self.tab.fx_num(self.turns, t("effects.turns"), 0, 20)
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self.tab)
            return
        k = f"if(lte(t,{d:.3f}),0.05+0.95*pow(t/{d:.3f},2),1)"
        graph = fx.spinin_graph(d, k, turns)
        self.tab.fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", graph=graph),
            self.crf,
            self.btn,
            self.console,
        )


class SplitOpen(EffectPage):
    """Split open: its settings and its render."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        super().__init__(
            tab,
            nb,
            t("effects.split_open"),
            t("effects.split_open_2"),
            t("effects.the_screen_is_split_horizontally_top_half"),
            "_splitopen",
        )
        inner = self.inner

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))

        self.dur = tk.StringVar(value="1.0")
        self.dir = tk.StringVar(value=SPLIT_AXES["vertical"])
        self.crf = tk.StringVar(value="18")

        spin(opts, t("effects.open_duration_s"), self.dur, 0.2, 4, 0.1).pack(anchor="w", pady=px(3))
        combo(
            opts,
            t("effects.split_axis"),
            self.dir,
            list(SPLIT_AXES.values()),
            width=22,
        ).pack(anchor="w", pady=px(3))
        spin(opts, "CRF:", self.crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self.btn = self.tab.make_render_btn(
            inner, t("effects.apply_split_open"), self.render, width=30
        )
        self.btn.pack(pady=px(10))
        self.console = self.tab.make_console_block(inner, height=7, bg=CLR["bg"])

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "splitopen")
        if not begun:
            return
        src, out, info = begun
        try:
            d = self.tab.fx_num(self.dur, t("splicer.column_duration"), 0.1, 30)
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self.tab)
            return
        w, h, fps, _dur = fx.geometry(info)
        trans = "vertopen" if SPLIT_AXES.code_of(self.dir.get()) == "vertical" else "horzopen"
        graph = fx.splitopen_graph(d, fps, h, trans, w)
        self.tab.fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", graph=graph),
            self.crf,
            self.btn,
            self.console,
        )


class Intros:
    """The Intros pages - fade in, zoom burst, slide in, spin in, split open: one tab, with an inner tab each."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        outer = ttk.Frame(nb)
        nb.add(outer, text=t("effects.intros"))

        intro_nb = ttk.Notebook(outer)
        intro_nb.pack(fill="both", expand=True, padx=px(8), pady=px(8))

        self.fade_in = FadeIn(tab, intro_nb)
        self.zoom_burst = ZoomBurst(tab, intro_nb)
        self.slide_in = SlideIn(tab, intro_nb)
        self.spin_in = SpinIn(tab, intro_nb)
        self.split_open = SplitOpen(tab, intro_nb)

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
from tabs.visuals.effects.engine import EnginePart
from tabs.visuals.effects.shared import SPLIT_AXES, combo, lf, spin


class IntrosPart(EnginePart):
    """Special Effects: the Intros pages - fade in, zoom burst, slide in, spin in, split open."""

    def _build_intros_tab(self, nb: ttk.Notebook) -> None:
        outer = ttk.Frame(nb)
        nb.add(outer, text=t("effects.intros"))

        intro_nb = ttk.Notebook(outer)
        intro_nb.pack(fill="both", expand=True, padx=px(8), pady=px(8))

        self._build_intro_fadein(intro_nb)
        self._build_intro_zoomburst(intro_nb)
        self._build_intro_slidein(intro_nb)
        self._build_intro_spin(intro_nb)
        self._build_intro_splitopen(intro_nb)

    def _build_intro_fadein(self, nb: ttk.Notebook) -> None:
        inner, self._fi_src, self._fi_out = self._effect_page(
            nb,
            t("effects.fade_in"),
            t("effects.fade_in_from_static_frame"),
            t("effects.a_still_frame_from_the_start_of"),
            "_fadein",
        )

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))

        self._fi_dur = tk.StringVar(value="2.5")
        self._fi_start = tk.StringVar(value="auto")
        self._fi_crf = tk.StringVar(value="18")

        r = spin(opts, t("muter.fade_label"), self._fi_dur, 0.5, 10, 0.5)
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
                variable=self._fi_start,
                bg=CLR["bg"],
                fg=CLR["fg"],
                selectcolor=CLR["panel"],
                activebackground=CLR["bg"],
            ).pack(side="left", padx=px(8))
        self._fi_custom_t = tk.StringVar(value="2.0")
        tk.Entry(
            r2,
            textvariable=self._fi_custom_t,
            width=6,
            bg=CLR["panel"],
            fg=CLR["fg"],
            insertbackground=CLR["fg"],
        ).pack(side="left", padx=px(4))

        r3 = spin(opts, t("effects.crf_quality"), self._fi_crf, 12, 30, 1)
        r3.pack(anchor="w", pady=px(3))

        self._fi_btn = self.make_render_btn(
            inner, t("effects.apply_fade_in"), self._render_fadein, width=30
        )
        self._fi_btn.pack(pady=px(10))
        self._fi_console = self.make_console_block(inner, height=7, bg=CLR["bg"])

    def _render_fadein(self) -> None:
        begun = self._fx_begin(self._fi_src, self._fi_out, "fadein")
        if not begun:
            return
        src, out, info = begun
        try:
            fade = self._fx_num(self._fi_dur, t("effects.fade_duration"), 0.1, 60)
            custom = (
                None
                if self._fi_start.get() == "auto"
                else self._fx_num(self._fi_custom_t, t("chapter_markers.timestamp_col"), 0)
            )
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        _w, _h, _fps, dur = fx.geometry(info)
        still_at = custom if custom is not None else first_visible_time(src)
        still_at = max(0.0, min(still_at, max(0.0, dur - 0.1)))
        self.log(self._fi_console, t("effects.still_frame_at_still_at_2f_s", still_at=still_at))
        graph = fx.fadein_graph(fade, still_at)
        self._fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", graph=graph),
            self._fi_crf,
            self._fi_btn,
            self._fi_console,
        )

    def _build_intro_zoomburst(self, nb: ttk.Notebook) -> None:
        inner, self._zb_src, self._zb_out = self._effect_page(
            nb,
            t("effects.zoom_burst"),
            t("effects.zoom_burst_in"),
            t("effects.the_video_starts_massively_zoomed_in_and"),
            "_zoomburst",
        )

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))

        self._zb_dur = tk.StringVar(value="1.5")
        self._zb_zoom = tk.StringVar(value="3.0")
        self._zb_crf = tk.StringVar(value="18")

        spin(opts, t("effects.burst_duration_s"), self._zb_dur, 0.3, 5, 0.1).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, t("effects.starting_zoom_factor"), self._zb_zoom, 1.5, 8, 0.5).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, t("effects.crf_quality"), self._zb_crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self._zb_btn = self.make_render_btn(
            inner, t("effects.apply_zoom_burst"), self._render_zoomburst, width=30
        )
        self._zb_btn.pack(pady=px(10))
        self._zb_console = self.make_console_block(inner, height=7, bg=CLR["bg"])

    def _render_zoomburst(self) -> None:
        begun = self._fx_begin(self._zb_src, self._zb_out, "zoomburst")
        if not begun:
            return
        src, out, info = begun
        try:
            d = self._fx_num(self._zb_dur, t("splicer.column_duration"), 0.1, 30)
            z = self._fx_num(self._zb_zoom, t("effects.zoom"), 1.0, 10)
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        w, h, fps, _dur = fx.geometry(info)
        n = max(1, round(d * (info.require_video().fps or 30)))
        graph = fx.zoomburst_graph(fps, h, n, w, z)
        self._fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", chain=graph),
            self._zb_crf,
            self._zb_btn,
            self._zb_console,
        )

    def _build_intro_slidein(self, nb: ttk.Notebook) -> None:
        inner, self._sl_src, self._sl_out = self._effect_page(
            nb,
            t("effects.slide_in"),
            t("effects.slide_in_2"),
            t("effects.the_video_frame_slides_onto_a_black"),
            "_slidein",
        )

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))

        self._sl_dir = tk.StringVar(value="Left")
        self._sl_dur = tk.StringVar(value="1.2")
        self._sl_crf = tk.StringVar(value="18")

        combo(
            opts,
            t("effects.slide_from"),
            self._sl_dir,
            ["Left", "Right", "Top", "Bottom"],
            width=12,
        ).pack(anchor="w", pady=px(3))
        spin(opts, t("effects.slide_duration_s"), self._sl_dur, 0.2, 5, 0.1).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, "CRF:", self._sl_crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self._sl_btn = self.make_render_btn(
            inner, t("effects.apply_slide_in"), self._render_slidein, width=30
        )
        self._sl_btn.pack(pady=px(10))
        self._sl_console = self.make_console_block(inner, height=7, bg=CLR["bg"])

    def _render_slidein(self) -> None:
        begun = self._fx_begin(self._sl_src, self._sl_out, "slidein")
        if not begun:
            return
        src, out, info = begun
        try:
            d = self._fx_num(self._sl_dur, t("splicer.column_duration"), 0.1, 30)
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        ease = f"pow(1-t/{d:.3f},2)"
        direction = self._sl_dir.get().lower()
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
        self._fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", graph=graph),
            self._sl_crf,
            self._sl_btn,
            self._sl_console,
        )

    def _build_intro_spin(self, nb: ttk.Notebook) -> None:
        inner, self._sp_src, self._sp_out = self._effect_page(
            nb,
            t("effects.spin_in"),
            t("effects.spin_in_2"),
            t("effects.the_video_rotates_in_from_a_small"),
            "_spinin",
        )

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))

        self._sp_dur = tk.StringVar(value="1.5")
        self._sp_turns = tk.StringVar(value="1")
        self._sp_crf = tk.StringVar(value="18")

        spin(opts, t("effects.spin_duration_s"), self._sp_dur, 0.3, 5, 0.1).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, t("effects.number_of_rotations"), self._sp_turns, 1, 5, 1).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, "CRF:", self._sp_crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self._sp_btn = self.make_render_btn(
            inner, t("effects.apply_spin_in"), self._render_spinin, width=30
        )
        self._sp_btn.pack(pady=px(10))
        self._sp_console = self.make_console_block(inner, height=7, bg=CLR["bg"])

    def _render_spinin(self) -> None:
        begun = self._fx_begin(self._sp_src, self._sp_out, "spinin")
        if not begun:
            return
        src, out, info = begun
        try:
            d = self._fx_num(self._sp_dur, t("splicer.column_duration"), 0.1, 30)
            turns = self._fx_num(self._sp_turns, t("effects.turns"), 0, 20)
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        k = f"if(lte(t,{d:.3f}),0.05+0.95*pow(t/{d:.3f},2),1)"
        graph = fx.spinin_graph(d, k, turns)
        self._fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", graph=graph),
            self._sp_crf,
            self._sp_btn,
            self._sp_console,
        )

    def _build_intro_splitopen(self, nb: ttk.Notebook) -> None:
        inner, self._spo_src, self._spo_out = self._effect_page(
            nb,
            t("effects.split_open"),
            t("effects.split_open_2"),
            t("effects.the_screen_is_split_horizontally_top_half"),
            "_splitopen",
        )

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))

        self._spo_dur = tk.StringVar(value="1.0")
        self._spo_dir = tk.StringVar(value=SPLIT_AXES["vertical"])
        self._spo_crf = tk.StringVar(value="18")

        spin(opts, t("effects.open_duration_s"), self._spo_dur, 0.2, 4, 0.1).pack(
            anchor="w", pady=px(3)
        )
        combo(
            opts,
            t("effects.split_axis"),
            self._spo_dir,
            list(SPLIT_AXES.values()),
            width=22,
        ).pack(anchor="w", pady=px(3))
        spin(opts, "CRF:", self._spo_crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self._spo_btn = self.make_render_btn(
            inner, t("effects.apply_split_open"), self._render_splitopen, width=30
        )
        self._spo_btn.pack(pady=px(10))
        self._spo_console = self.make_console_block(inner, height=7, bg=CLR["bg"])

    def _render_splitopen(self) -> None:
        begun = self._fx_begin(self._spo_src, self._spo_out, "splitopen")
        if not begun:
            return
        src, out, info = begun
        try:
            d = self._fx_num(self._spo_dur, t("splicer.column_duration"), 0.1, 30)
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        w, h, fps, _dur = fx.geometry(info)
        trans = "vertopen" if SPLIT_AXES.code_of(self._spo_dir.get()) == "vertical" else "horzopen"
        graph = fx.splitopen_graph(d, fps, h, trans, w)
        self._fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", graph=graph),
            self._spo_crf,
            self._spo_btn,
            self._spo_console,
        )

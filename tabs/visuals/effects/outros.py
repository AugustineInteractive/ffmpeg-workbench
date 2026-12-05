"""Special Effects: the Outros pages - fade out, freeze and zoom out, iris close."""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import messagebox, ttk

from core.i18n import t
from core.ops import effects as fx
from core.ops.shared import RenderJob
from core.scaling import px
from tabs.base_tab import CLR
from tabs.visuals.effects.page import EffectPage, EffectsHost
from tabs.visuals.effects.shared import lf, probe_duration, spin


class FadeOut(EffectPage):
    """Fade out: its settings and its render."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        super().__init__(
            tab,
            nb,
            t("effects.fade_out"),
            t("effects.fade_to_black"),
            t("effects.the_last_n_seconds_of_your_video"),
            "_fadeout",
        )
        inner = self.inner

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))
        self.dur = tk.StringVar(value="2.0")
        self.crf = tk.StringVar(value="18")
        spin(opts, t("muter.fade_label"), self.dur, 0.3, 10, 0.5).pack(anchor="w", pady=px(3))
        spin(opts, "CRF:", self.crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self.btn = self.tab.make_render_btn(
            inner, t("effects.apply_fade_out"), self.render, width=30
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

        dur = float(self.dur.get())
        crf = self.crf.get()
        total = probe_duration(src)
        start = max(0, total - dur)

        cmd = fx.fadeout_cmd(crf, dur, out, src, start)
        self.tab.run_ffmpeg(
            cmd,
            self.console,
            on_done=lambda rc: self.tab.show_result(rc, out),
            btn=self.btn,
        )


class FreezeZoom(EffectPage):
    """Freeze zoom: its settings and its render."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        super().__init__(
            tab,
            nb,
            t("effects.freeze_zoom_out"),
            t("effects.freeze_frame_zoom_out"),
            t("effects.the_last_frame_of_the_video_is"),
            "_freezezoom",
        )
        inner = self.inner

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))
        self.hold = tk.StringVar(value="2.5")
        self.fade = tk.StringVar(value="1.0")
        self.crf = tk.StringVar(value="18")
        spin(opts, t("effects.hold_duration_s"), self.hold, 0.5, 10, 0.5).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, t("muter.fade_label"), self.fade, 0.3, 5, 0.5).pack(anchor="w", pady=px(3))
        spin(opts, "CRF:", self.crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self.btn = self.tab.make_render_btn(
            inner, t("effects.apply_freeze_zoom_out"), self.render, width=30
        )
        self.btn.pack(pady=px(10))
        self.console = self.tab.make_console_block(inner, height=7, bg=CLR["bg"])

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "freezezoom")
        if not begun:
            return
        src, out, info = begun
        try:
            hold = self.tab.fx_num(self.hold, t("effects.hold"), 0.1, 60)
            fade = self.tab.fx_num(self.fade, t("muter.fade"), 0, 30)
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self.tab)
            return
        w, h, fps, dur = fx.geometry(info)
        extra = hold + fade
        audio, graph = fx.freezezoom_graph(dur, extra, fade, fps, h, hold, info, w)
        self.tab.fx_run(
            RenderJob(
                src=src,
                out=out,
                info=info,
                name="Special Effects",
                graph=graph,
                audio=audio,
                duration=dur + extra,
            ),
            self.crf,
            self.btn,
            self.console,
        )


class IrisClose(EffectPage):
    """Iris close: its settings and its render."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        super().__init__(
            tab,
            nb,
            t("effects.iris_close"),
            t("effects.iris_vignette_close"),
            t("effects.a_black_oval_vignette_closes_in_from"),
            "_irisclose",
        )
        inner = self.inner

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))
        self.dur = tk.StringVar(value="1.5")
        self.crf = tk.StringVar(value="18")
        spin(opts, t("effects.iris_duration_s"), self.dur, 0.3, 6, 0.5).pack(anchor="w", pady=px(3))
        spin(opts, "CRF:", self.crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self.btn = self.tab.make_render_btn(
            inner, t("effects.apply_iris_close"), self.render, width=30
        )
        self.btn.pack(pady=px(10))
        self.console = self.tab.make_console_block(inner, height=7, bg=CLR["bg"])

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "irisclose")
        if not begun:
            return
        src, out, info = begun
        try:
            d = self.tab.fx_num(self.dur, t("splicer.column_duration"), 0.1, 30)
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self.tab)
            return
        w, h, fps, dur = fx.geometry(info)
        d = min(d, max(0.1, dur - 0.05))
        start = max(0.0, dur - d)
        audio, graph = fx.irisclose_graph(d, dur, fps, h, info, start, w)
        self.tab.fx_run(
            RenderJob(
                src=src, out=out, info=info, name="Special Effects", graph=graph, audio=audio
            ),
            self.crf,
            self.btn,
            self.console,
        )


class Outros:
    """The Outros pages - fade out, freeze and zoom out, iris close: one tab, with an inner tab each."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        outer = ttk.Frame(nb)
        nb.add(outer, text=t("effects.outros"))
        outro_nb = ttk.Notebook(outer)
        outro_nb.pack(fill="both", expand=True, padx=px(8), pady=px(8))
        self.fade_out = FadeOut(tab, outro_nb)
        self.freeze_zoom = FreezeZoom(tab, outro_nb)
        self.iris_close = IrisClose(tab, outro_nb)

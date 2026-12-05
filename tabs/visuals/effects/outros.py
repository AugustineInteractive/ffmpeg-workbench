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
from tabs.visuals.effects.intros import IntrosPart
from tabs.visuals.effects.shared import lf, probe_duration, spin


class OutrosPart(IntrosPart):
    """Special Effects: the Outros pages - fade out, freeze and zoom out, iris close."""

    def _build_outros_tab(self, nb: ttk.Notebook) -> None:
        outer = ttk.Frame(nb)
        nb.add(outer, text=t("effects.outros"))
        outro_nb = ttk.Notebook(outer)
        outro_nb.pack(fill="both", expand=True, padx=px(8), pady=px(8))
        self._build_outro_fadeout(outro_nb)
        self._build_outro_freezezoom(outro_nb)
        self._build_outro_irisclose(outro_nb)

    def _build_outro_fadeout(self, nb: ttk.Notebook) -> None:
        inner, self._fo_src, self._fo_out = self._effect_page(
            nb,
            t("effects.fade_out"),
            t("effects.fade_to_black"),
            t("effects.the_last_n_seconds_of_your_video"),
            "_fadeout",
        )

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))
        self._fo_dur = tk.StringVar(value="2.0")
        self._fo_crf = tk.StringVar(value="18")
        spin(opts, t("muter.fade_label"), self._fo_dur, 0.3, 10, 0.5).pack(anchor="w", pady=px(3))
        spin(opts, "CRF:", self._fo_crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self._fo_btn = self.make_render_btn(
            inner, t("effects.apply_fade_out"), self._render_fadeout, width=30
        )
        self._fo_btn.pack(pady=px(10))
        self._fo_console = self.make_console_block(inner, height=7, bg=CLR["bg"])

    def _render_fadeout(self) -> None:
        src = self._fo_src.get().strip()
        out = self._fo_out.get().strip()
        if not src or not os.path.exists(src):
            messagebox.showwarning(t("common.warning"), t("common.no_input"))
            return
        if not out:
            messagebox.showwarning(t("common.warning"), t("effects.please_set_an_output_path"))
            return

        dur = float(self._fo_dur.get())
        crf = self._fo_crf.get()
        total = probe_duration(src)
        start = max(0, total - dur)

        cmd = fx.fadeout_cmd(crf, dur, out, src, start)
        self.run_ffmpeg(
            cmd,
            self._fo_console,
            on_done=lambda rc: self.show_result(rc, out),
            btn=self._fo_btn,
        )

    def _build_outro_freezezoom(self, nb: ttk.Notebook) -> None:
        inner, self._fz_src, self._fz_out = self._effect_page(
            nb,
            t("effects.freeze_zoom_out"),
            t("effects.freeze_frame_zoom_out"),
            t("effects.the_last_frame_of_the_video_is"),
            "_freezezoom",
        )

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))
        self._fz_hold = tk.StringVar(value="2.5")
        self._fz_fade = tk.StringVar(value="1.0")
        self._fz_crf = tk.StringVar(value="18")
        spin(opts, t("effects.hold_duration_s"), self._fz_hold, 0.5, 10, 0.5).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, t("muter.fade_label"), self._fz_fade, 0.3, 5, 0.5).pack(anchor="w", pady=px(3))
        spin(opts, "CRF:", self._fz_crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self._fz_btn = self.make_render_btn(
            inner, t("effects.apply_freeze_zoom_out"), self._render_freezezoom, width=30
        )
        self._fz_btn.pack(pady=px(10))
        self._fz_console = self.make_console_block(inner, height=7, bg=CLR["bg"])

    def _render_freezezoom(self) -> None:
        begun = self._fx_begin(self._fz_src, self._fz_out, "freezezoom")
        if not begun:
            return
        src, out, info = begun
        try:
            hold = self._fx_num(self._fz_hold, t("effects.hold"), 0.1, 60)
            fade = self._fx_num(self._fz_fade, t("muter.fade"), 0, 30)
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        w, h, fps, dur = fx.geometry(info)
        extra = hold + fade
        audio, graph = fx.freezezoom_graph(dur, extra, fade, fps, h, hold, info, w)
        self._fx_run(
            RenderJob(
                src=src,
                out=out,
                info=info,
                name="Special Effects",
                graph=graph,
                audio=audio,
                duration=dur + extra,
            ),
            self._fz_crf,
            self._fz_btn,
            self._fz_console,
        )

    def _build_outro_irisclose(self, nb: ttk.Notebook) -> None:
        inner, self._ir_src, self._ir_out = self._effect_page(
            nb,
            t("effects.iris_close"),
            t("effects.iris_vignette_close"),
            t("effects.a_black_oval_vignette_closes_in_from"),
            "_irisclose",
        )

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))
        self._ir_dur = tk.StringVar(value="1.5")
        self._ir_crf = tk.StringVar(value="18")
        spin(opts, t("effects.iris_duration_s"), self._ir_dur, 0.3, 6, 0.5).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, "CRF:", self._ir_crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self._ir_btn = self.make_render_btn(
            inner, t("effects.apply_iris_close"), self._render_irisclose, width=30
        )
        self._ir_btn.pack(pady=px(10))
        self._ir_console = self.make_console_block(inner, height=7, bg=CLR["bg"])

    def _render_irisclose(self) -> None:
        begun = self._fx_begin(self._ir_src, self._ir_out, "irisclose")
        if not begun:
            return
        src, out, info = begun
        try:
            d = self._fx_num(self._ir_dur, t("splicer.column_duration"), 0.1, 30)
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        w, h, fps, dur = fx.geometry(info)
        d = min(d, max(0.1, dur - 0.05))
        start = max(0.0, dur - d)
        audio, graph = fx.irisclose_graph(d, dur, fps, h, info, start, w)
        self._fx_run(
            RenderJob(
                src=src, out=out, info=info, name="Special Effects", graph=graph, audio=audio
            ),
            self._ir_crf,
            self._ir_btn,
            self._ir_console,
        )

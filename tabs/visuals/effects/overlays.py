"""Special Effects: the Overlays pages - emoji, lower third, subscribe, countdown,
progress bar."""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import messagebox, ttk

from core import filters as fl
from core import tasks
from core.i18n import t, t_or
from core.ops import effects as fx
from core.ops.shared import RenderJob
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT
from tabs.visuals.effects.outros import OutrosPart
from tabs.visuals.effects.shared import combo, lf, probe_wh, spin


class OverlaysPart(OutrosPart):
    """Special Effects: the Overlays pages - emoji, lower third, subscribe, countdown,"""

    def _build_overlays_tab(self, nb: ttk.Notebook) -> None:
        outer = ttk.Frame(nb)
        nb.add(outer, text=t("effects.overlays"))
        ov_nb = ttk.Notebook(outer)
        ov_nb.pack(fill="both", expand=True, padx=px(8), pady=px(8))
        self._build_ov_emoji(ov_nb)
        self._build_ov_lowerthird(ov_nb)
        self._build_ov_subscribe(ov_nb)
        self._build_ov_countdown(ov_nb)
        self._build_ov_progressbar(ov_nb)

    def _build_ov_emoji(self, nb: ttk.Notebook) -> None:
        inner, self._em_src, self._em_out = self._effect_page(
            nb,
            t("effects.emoji_burst"),
            t("effects.emoji_text_burst"),
            t("effects.slam_a_large_emoji_or_short_text"),
            "_emoji",
        )

        opts = lf(inner, t("effects.emoji_text_options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))

        self._em_text = tk.StringVar(value="😂")
        self._em_size = tk.StringVar(value="96")
        self._em_x = tk.StringVar(value="50")
        self._em_y = tk.StringVar(value="30")
        self._em_start = tk.StringVar(value="3.0")
        self._em_hold = tk.StringVar(value="2.0")
        self._em_crf = tk.StringVar(value="18")
        self._build_emoji_text_row(opts)
        self._build_emoji_timing(inner, opts)

    def _build_emoji_text_row(self, opts: tk.LabelFrame) -> None:
        """The emoji or text, its size, and where it goes on the frame."""
        r0 = tk.Frame(opts, bg=CLR["bg"])
        r0.pack(anchor="w", pady=px(3))
        tk.Label(r0, text=t("effects.text_emoji"), bg=CLR["bg"], fg=CLR["fg"]).pack(side="left")
        tk.Entry(
            r0,
            textvariable=self._em_text,
            width=24,
            font=(UI_FONT, 14),
            bg=CLR["panel"],
            fg=CLR["fg"],
            insertbackground=CLR["fg"],
        ).pack(side="left", padx=px(6))
        tk.Label(
            r0,
            text=t("effects.supports_emoji_ascii_latin_text"),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
        ).pack(side="left")

        spin(opts, t("effects.font_size_px"), self._em_size, 24, 256, 8).pack(
            anchor="w", pady=px(3)
        )

        r1 = tk.Frame(opts, bg=CLR["bg"])
        r1.pack(anchor="w", pady=px(3))
        tk.Label(r1, text=t("effects.position_x_from_left"), bg=CLR["bg"], fg=CLR["fg"]).pack(
            side="left"
        )
        tk.Spinbox(
            r1,
            from_=0,
            to=100,
            textvariable=self._em_x,
            width=5,
            bg=CLR["panel"],
            fg=CLR["fg"],
            buttonbackground=CLR["panel"],
            insertbackground=CLR["fg"],
        ).pack(side="left", padx=px(4))
        tk.Label(r1, text=t("effects.y_from_top"), bg=CLR["bg"], fg=CLR["fg"]).pack(side="left")
        tk.Spinbox(
            r1,
            from_=0,
            to=100,
            textvariable=self._em_y,
            width=5,
            bg=CLR["panel"],
            fg=CLR["fg"],
            buttonbackground=CLR["panel"],
            insertbackground=CLR["fg"],
        ).pack(side="left", padx=px(4))

    def _build_emoji_timing(self, inner: tk.Frame, opts: tk.LabelFrame) -> None:
        """When it appears, how long it stays, quality, and the button."""
        spin(
            opts,
            t("effects.appear_at_s"),
            self._em_start,
            0,
            3600,
            0.5,
            source=lambda: self._em_src.get().strip(),
        ).pack(anchor="w", pady=px(3))
        spin(opts, t("effects.hold_for_s"), self._em_hold, 0.2, 30, 0.5).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, "CRF:", self._em_crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self._em_btn = self.make_render_btn(
            inner, t("effects.burn_emoji_onto_video"), self._render_emoji, width=30
        )
        self._em_btn.pack(pady=px(10))
        self._em_console = self.make_console_block(inner, height=7, bg=CLR["bg"])

    def _render_emoji(self) -> None:
        src = self._em_src.get().strip()
        out = self._em_out.get().strip()
        if not src or not os.path.exists(src):
            messagebox.showwarning(t("common.warning"), t("common.no_input"))
            return
        if not out:
            messagebox.showwarning(t("common.warning"), t("effects.please_set_an_output_path"))
            return

        # read the settings here, on the UI thread; only the probe runs in the background
        try:
            size = int(self._em_size.get())
            xpct = float(self._em_x.get()) / 100.0
            ypct = float(self._em_y.get()) / 100.0
            start = float(self._em_start.get())
            hold = float(self._em_hold.get())
        except ValueError:
            size, xpct, ypct, start, hold = 96, 0.5, 0.3, 3.0, 2.0

        text = self._em_text.get()
        crf = self._em_crf.get()

        pop = fx.Pop(text=text, size=size, xpct=xpct, ypct=ypct, start=start, hold=hold, crf=crf)

        def _start(probed: tuple[int, int]) -> None:
            cmd = fx.emoji_cmd(src, out, probed, pop)
            self.run_ffmpeg(
                cmd,
                self._em_console,
                on_done=lambda rc: self.show_result(rc, out),
                btn=self._em_btn,
            )

        tasks.submit(lambda: probe_wh(src), on_done=_start, name="render_emoji")

    def _build_ov_lowerthird(self, nb: ttk.Notebook) -> None:
        inner, self._lt_src, self._lt_out = self._effect_page(
            nb,
            t("effects.lower_third"),
            t("effects.lower_third_banner"),
            t("effects.a_professional_name_title_bar_that_slides"),
            "_lt",
        )

        opts = lf(inner, t("effects.banner_options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))

        self._lt_title = tk.StringVar(value=t_or("effects.sample.john_smith", "John Smith"))
        self._lt_subtitle = tk.StringVar(
            value=t_or("effects.sample.content_creator", "Content Creator")
        )
        self._lt_colour = tk.StringVar(value="#1565C0")
        self._lt_start = tk.StringVar(value="2.0")
        self._lt_hold = tk.StringVar(value="4.0")
        self._lt_crf = tk.StringVar(value="18")

        for lbl, var, w in [
            (t_or("effects.title", "Title:"), self._lt_title, 28),
            (t_or("effects.subtitle", "Subtitle:"), self._lt_subtitle, 28),
            (t_or("effects.bar_colour_hex", "Bar colour (hex):"), self._lt_colour, 10),
        ]:
            r = tk.Frame(opts, bg=CLR["bg"])
            r.pack(anchor="w", pady=px(3))
            tk.Label(r, text=lbl, bg=CLR["bg"], fg=CLR["fg"], width=18, anchor="e").pack(
                side="left"
            )
            tk.Entry(
                r,
                textvariable=var,
                width=w,
                bg=CLR["panel"],
                fg=CLR["fg"],
                insertbackground=CLR["fg"],
            ).pack(side="left", padx=px(6))

        spin(
            opts,
            t("effects.appear_at_s"),
            self._lt_start,
            0,
            3600,
            0.5,
            source=lambda: self._lt_src.get().strip(),
        ).pack(anchor="w", pady=px(3))
        spin(opts, t("effects.hold_for_s"), self._lt_hold, 0.5, 60, 0.5).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, "CRF:", self._lt_crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self._lt_btn = self.make_render_btn(
            inner, t("effects.burn_lower_third"), self._render_lowerthird, width=30
        )
        self._lt_btn.pack(pady=px(10))
        self._lt_console = self.make_console_block(inner, height=7, bg=CLR["bg"])

    def _render_lowerthird(self) -> None:
        begun = self._fx_begin(self._lt_src, self._lt_out, "lowerthird")
        if not begun:
            return
        src, out, info = begun
        try:
            start = self._fx_num(self._lt_start, t("btn.start"), 0)
            hold = self._fx_num(self._lt_hold, t("effects.hold"), 0.1)
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        w, h, fps, _dur = fx.geometry(info)
        bar_h = max(40, int(h * 0.14)) // 2 * 2
        y0 = h - bar_h - int(h * 0.08)
        colour = self._lt_colour.get().strip().lstrip("#") or "1565C0"
        slide = f"if(lt(t-{start:.3f},0.3),{y0}+{bar_h}*(1-(t-{start:.3f})/0.3),{y0})"
        enable = f"between(t,{start:.3f},{start + hold:.3f})"
        from core.paths import temp_dir

        tmp = temp_dir("lowerthird_")
        title = fl.DrawText(
            textfile=fl.drawtext_text_file(self._lt_title.get(), tmp),
            font="sans bold",
            fontsize=int(bar_h * 0.42),
            fontcolor="white",
            x=str(int(w * 0.03)),
            y=f"{slide}+{int(bar_h * 0.1)}",
            enable=enable,
        ).filter()
        sub = fl.DrawText(
            textfile=fl.drawtext_text_file(self._lt_subtitle.get(), tmp),
            font="sans",
            fontsize=int(bar_h * 0.26),
            fontcolor="white@0.85",
            x=str(int(w * 0.03)),
            y=f"{slide}+{int(bar_h * 0.6)}",
            enable=enable,
        ).filter()
        graph = fx.lowerthird_graph(bar_h, colour, enable, fps, slide, sub, title, w)
        self._fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", graph=graph),
            self._lt_crf,
            self._lt_btn,
            self._lt_console,
        )

    def _build_ov_subscribe(self, nb: ttk.Notebook) -> None:
        inner, self._sub_src, self._sub_out = self._effect_page(
            nb,
            t("effects.subscribe_bump"),
            t("effects.subscribe_like_reminder"),
            t("effects.burns_a_customisable_call_to_action_reminder"),
            "_subscribe",
        )

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))

        self._sub_text = tk.StringVar(
            value=t_or("effects.sample.like_subscribe", "👍 Like & Subscribe! 🔔")
        )
        self._sub_size = tk.StringVar(value="52")
        self._sub_pos = tk.StringVar(value="Bottom Centre")
        self._sub_start = tk.StringVar(value="5.0")
        self._sub_hold = tk.StringVar(value="4.0")
        self._sub_crf = tk.StringVar(value="18")

        r0 = tk.Frame(opts, bg=CLR["bg"])
        r0.pack(anchor="w", pady=px(3))
        tk.Label(r0, text=t("effects.message"), bg=CLR["bg"], fg=CLR["fg"]).pack(side="left")
        tk.Entry(
            r0,
            textvariable=self._sub_text,
            width=36,
            font=(UI_FONT, 12),
            bg=CLR["panel"],
            fg=CLR["fg"],
            insertbackground=CLR["fg"],
        ).pack(side="left", padx=px(6))

        spin(opts, t("intro_maker.font_size_label"), self._sub_size, 24, 120, 4).pack(
            anchor="w", pady=px(3)
        )
        combo(
            opts,
            t("side_by_side.label_position_label"),
            self._sub_pos,
            list(fx.BANNER_PLACES),
            width=16,
        ).pack(anchor="w", pady=px(3))
        spin(
            opts,
            t("effects.appear_at_s"),
            self._sub_start,
            0,
            3600,
            0.5,
            source=lambda: self._sub_src.get().strip(),
        ).pack(anchor="w", pady=px(3))
        spin(opts, t("effects.hold_for_s"), self._sub_hold, 0.5, 60, 0.5).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, "CRF:", self._sub_crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self._sub_btn = self.make_render_btn(
            inner, t("effects.burn_subscribe_reminder"), self._render_subscribe, width=30
        )
        self._sub_btn.pack(pady=px(10))
        self._sub_console = self.make_console_block(inner, height=7, bg=CLR["bg"])

    def _render_subscribe(self) -> None:
        src = self._sub_src.get().strip()
        out = self._sub_out.get().strip()
        if not src or not os.path.exists(src):
            messagebox.showwarning(t("common.warning"), t("common.no_input"))
            return
        if not out:
            messagebox.showwarning(t("common.warning"), t("effects.please_set_an_output_path"))
            return

        # read the settings here, on the UI thread; only the probe runs in the background
        try:
            size = int(self._sub_size.get())
            start = float(self._sub_start.get())
            hold = float(self._sub_hold.get())
        except ValueError:
            size, start, hold = 52, 5.0, 4.0

        end = start + hold
        crf = self._sub_crf.get()
        text = self._sub_text.get()
        pos = self._sub_pos.get()

        banner = fx.Banner(text=text, size=size, start=start, end=end, position=pos, crf=crf)

        def _start(_probed: tuple[int, int]) -> None:
            cmd = fx.subscribe_cmd(src, out, banner)
            self.run_ffmpeg(
                cmd,
                self._sub_console,
                on_done=lambda rc: self.show_result(rc, out),
                btn=self._sub_btn,
            )

        tasks.submit(lambda: probe_wh(src), on_done=_start, name="render_subscribe")

    def _build_ov_countdown(self, nb: ttk.Notebook) -> None:
        inner, self._cd_src, self._cd_out = self._effect_page(
            nb,
            t("effects.countdown"),
            t("effects.countdown_timer_overlay"),
            t("effects.burns_a_live_countdown_clock_onto_the"),
            "_countdown",
        )

        opts = lf(inner, t("effects.countdown_options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))

        self._cd_from = tk.StringVar(value="10")
        self._cd_start = tk.StringVar(value="2.0")
        self._cd_size = tk.StringVar(value="80")
        self._cd_crf = tk.StringVar(value="18")

        spin(opts, t("effects.count_from_s"), self._cd_from, 3, 3600, 1).pack(
            anchor="w", pady=px(3)
        )
        spin(
            opts,
            t("effects.start_at_s"),
            self._cd_start,
            0,
            3600,
            0.5,
            source=lambda: self._cd_src.get().strip(),
        ).pack(anchor="w", pady=px(3))
        spin(opts, t("intro_maker.font_size_label"), self._cd_size, 24, 200, 8).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, "CRF:", self._cd_crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self._cd_btn = self.make_render_btn(
            inner, t("effects.burn_countdown"), self._render_countdown, width=30
        )
        self._cd_btn.pack(pady=px(10))
        self._cd_console = self.make_console_block(inner, height=7, bg=CLR["bg"])

    def _render_countdown(self) -> None:
        src = self._cd_src.get().strip()
        out = self._cd_out.get().strip()
        if not src or not os.path.exists(src):
            messagebox.showwarning(t("common.warning"), t("common.no_input"))
            return
        if not out:
            messagebox.showwarning(t("common.warning"), t("effects.please_set_an_output_path"))
            return

        try:
            count_from = int(self._cd_from.get())
            start = float(self._cd_start.get())
            size = int(self._cd_size.get())
        except ValueError:
            count_from, start, size = 10, 2.0, 80

        crf = self._cd_crf.get()
        end = start + count_from

        # drawtext with a time-based expression that counts down
        cmd = fx.countdown_cmd(count_from, crf, end, out, size, src, start)
        self.run_ffmpeg(
            cmd,
            self._cd_console,
            on_done=lambda rc: self.show_result(rc, out),
            btn=self._cd_btn,
        )

    def _build_ov_progressbar(self, nb: ttk.Notebook) -> None:
        inner, self._pb_src, self._pb_out = self._effect_page(
            nb,
            t("effects.progress_bar"),
            t("effects.video_progress_bar"),
            t("effects.adds_a_youtube_style_thin_progress_bar"),
            "_progress",
        )

        opts = lf(inner, t("effects.bar_options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))

        self._pb_colour = tk.StringVar(value="FF0000")
        self._pb_height = tk.StringVar(value="8")
        self._pb_pos = tk.StringVar(value="Bottom")
        self._pb_crf = tk.StringVar(value="18")

        r0 = tk.Frame(opts, bg=CLR["bg"])
        r0.pack(anchor="w", pady=px(3))
        tk.Label(r0, text=t("effects.bar_colour_hex_no"), bg=CLR["bg"], fg=CLR["fg"]).pack(
            side="left"
        )
        tk.Entry(
            r0,
            textvariable=self._pb_colour,
            width=10,
            bg=CLR["panel"],
            fg=CLR["fg"],
            insertbackground=CLR["fg"],
        ).pack(side="left", padx=px(6))

        spin(opts, t("effects.bar_height_px"), self._pb_height, 2, 40, 2).pack(
            anchor="w", pady=px(3)
        )
        combo(
            opts, t("side_by_side.label_position_label"), self._pb_pos, ["Bottom", "Top"], width=10
        ).pack(anchor="w", pady=px(3))
        spin(opts, "CRF:", self._pb_crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self._pb_btn = self.make_render_btn(
            inner, t("effects.burn_progress_bar"), self._render_progressbar, width=30
        )
        self._pb_btn.pack(pady=px(10))
        self._pb_console = self.make_console_block(inner, height=7, bg=CLR["bg"])

    def _render_progressbar(self) -> None:
        begun = self._fx_begin(self._pb_src, self._pb_out, "progress")
        if not begun:
            return
        src, out, info = begun
        try:
            bar_h = int(self._fx_num(self._pb_height, t("region_blur.height_col"), 1, 200))
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        w, h, fps, dur = fx.geometry(info)
        colour = self._pb_colour.get().strip().lstrip("#") or "FF0000"
        y = 0 if self._pb_pos.get() == "Top" else h - bar_h
        graph = fx.progressbar_graph(bar_h, colour, dur, fps, w, y)
        self._fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", graph=graph),
            self._pb_crf,
            self._pb_btn,
            self._pb_console,
        )

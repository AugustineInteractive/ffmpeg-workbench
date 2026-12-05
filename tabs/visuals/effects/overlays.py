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
from tabs.visuals.effects.page import EffectPage, EffectsHost
from tabs.visuals.effects.shared import combo, lf, probe_wh, spin


class EmojiBurst(EffectPage):
    """Emoji burst: its settings and its render."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        super().__init__(
            tab,
            nb,
            t("effects.emoji_burst"),
            t("effects.emoji_text_burst"),
            t("effects.slam_a_large_emoji_or_short_text"),
            "_emoji",
        )
        inner = self.inner

        opts = lf(inner, t("effects.emoji_text_options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))

        self.text = tk.StringVar(value="😂")
        self.size = tk.StringVar(value="96")
        self.x = tk.StringVar(value="50")
        self.y = tk.StringVar(value="30")
        self.start = tk.StringVar(value="3.0")
        self.hold = tk.StringVar(value="2.0")
        self.crf = tk.StringVar(value="18")
        self._build_emoji_text_row(opts)
        self._build_emoji_timing(inner, opts)

    def _build_emoji_text_row(self, opts: tk.LabelFrame) -> None:
        """The emoji or text, its size, and where it goes on the frame."""
        r0 = tk.Frame(opts, bg=CLR["bg"])
        r0.pack(anchor="w", pady=px(3))
        tk.Label(r0, text=t("effects.text_emoji"), bg=CLR["bg"], fg=CLR["fg"]).pack(side="left")
        tk.Entry(
            r0,
            textvariable=self.text,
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

        spin(opts, t("effects.font_size_px"), self.size, 24, 256, 8).pack(anchor="w", pady=px(3))

        r1 = tk.Frame(opts, bg=CLR["bg"])
        r1.pack(anchor="w", pady=px(3))
        tk.Label(r1, text=t("effects.position_x_from_left"), bg=CLR["bg"], fg=CLR["fg"]).pack(
            side="left"
        )
        tk.Spinbox(
            r1,
            from_=0,
            to=100,
            textvariable=self.x,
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
            textvariable=self.y,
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
            self.start,
            0,
            3600,
            0.5,
            source=lambda: self.src.get().strip(),
        ).pack(anchor="w", pady=px(3))
        spin(opts, t("effects.hold_for_s"), self.hold, 0.2, 30, 0.5).pack(anchor="w", pady=px(3))
        spin(opts, "CRF:", self.crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self.btn = self.tab.make_render_btn(
            inner, t("effects.burn_emoji_onto_video"), self.render, width=30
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
            size = int(self.size.get())
            xpct = float(self.x.get()) / 100.0
            ypct = float(self.y.get()) / 100.0
            start = float(self.start.get())
            hold = float(self.hold.get())
        except ValueError:
            size, xpct, ypct, start, hold = 96, 0.5, 0.3, 3.0, 2.0

        text = self.text.get()
        crf = self.crf.get()

        pop = fx.Pop(text=text, size=size, xpct=xpct, ypct=ypct, start=start, hold=hold, crf=crf)

        def _start(probed: tuple[int, int]) -> None:
            cmd = fx.emoji_cmd(src, out, probed, pop)
            self.tab.run_ffmpeg(
                cmd,
                self.console,
                on_done=lambda rc: self.tab.show_result(rc, out),
                btn=self.btn,
            )

        tasks.submit(lambda: probe_wh(src), on_done=_start, name="render_emoji")


class LowerThird(EffectPage):
    """Lower third: its settings and its render."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        super().__init__(
            tab,
            nb,
            t("effects.lower_third"),
            t("effects.lower_third_banner"),
            t("effects.a_professional_name_title_bar_that_slides"),
            "_lt",
        )
        inner = self.inner

        opts = lf(inner, t("effects.banner_options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))

        self.title = tk.StringVar(value=t_or("effects.sample.john_smith", "John Smith"))
        self.subtitle = tk.StringVar(
            value=t_or("effects.sample.content_creator", "Content Creator")
        )
        self.colour = tk.StringVar(value="#1565C0")
        self.start = tk.StringVar(value="2.0")
        self.hold = tk.StringVar(value="4.0")
        self.crf = tk.StringVar(value="18")

        for lbl, var, w in [
            (t_or("effects.title", "Title:"), self.title, 28),
            (t_or("effects.subtitle", "Subtitle:"), self.subtitle, 28),
            (t_or("effects.bar_colour_hex", "Bar colour (hex):"), self.colour, 10),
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
            self.start,
            0,
            3600,
            0.5,
            source=lambda: self.src.get().strip(),
        ).pack(anchor="w", pady=px(3))
        spin(opts, t("effects.hold_for_s"), self.hold, 0.5, 60, 0.5).pack(anchor="w", pady=px(3))
        spin(opts, "CRF:", self.crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self.btn = self.tab.make_render_btn(
            inner, t("effects.burn_lower_third"), self.render, width=30
        )
        self.btn.pack(pady=px(10))
        self.console = self.tab.make_console_block(inner, height=7, bg=CLR["bg"])

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "lowerthird")
        if not begun:
            return
        src, out, info = begun
        try:
            start = self.tab.fx_num(self.start, t("btn.start"), 0)
            hold = self.tab.fx_num(self.hold, t("effects.hold"), 0.1)
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self.tab)
            return
        w, h, fps, _dur = fx.geometry(info)
        bar_h = max(40, int(h * 0.14)) // 2 * 2
        y0 = h - bar_h - int(h * 0.08)
        colour = self.colour.get().strip().lstrip("#") or "1565C0"
        slide = f"if(lt(t-{start:.3f},0.3),{y0}+{bar_h}*(1-(t-{start:.3f})/0.3),{y0})"
        enable = f"between(t,{start:.3f},{start + hold:.3f})"
        from core.paths import temp_dir

        tmp = temp_dir("lowerthird_")
        title = fl.DrawText(
            textfile=fl.drawtext_text_file(self.title.get(), tmp),
            font="sans bold",
            fontsize=int(bar_h * 0.42),
            fontcolor="white",
            x=str(int(w * 0.03)),
            y=f"{slide}+{int(bar_h * 0.1)}",
            enable=enable,
        ).filter()
        sub = fl.DrawText(
            textfile=fl.drawtext_text_file(self.subtitle.get(), tmp),
            font="sans",
            fontsize=int(bar_h * 0.26),
            fontcolor="white@0.85",
            x=str(int(w * 0.03)),
            y=f"{slide}+{int(bar_h * 0.6)}",
            enable=enable,
        ).filter()
        graph = fx.lowerthird_graph(bar_h, colour, enable, fps, slide, sub, title, w)
        self.tab.fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", graph=graph),
            self.crf,
            self.btn,
            self.console,
        )


class Subscribe(EffectPage):
    """Subscribe: its settings and its render."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        super().__init__(
            tab,
            nb,
            t("effects.subscribe_bump"),
            t("effects.subscribe_like_reminder"),
            t("effects.burns_a_customisable_call_to_action_reminder"),
            "_subscribe",
        )
        inner = self.inner

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))

        self.text = tk.StringVar(
            value=t_or("effects.sample.like_subscribe", "👍 Like & Subscribe! 🔔")
        )
        self.size = tk.StringVar(value="52")
        self.pos = tk.StringVar(value="Bottom Centre")
        self.start = tk.StringVar(value="5.0")
        self.hold = tk.StringVar(value="4.0")
        self.crf = tk.StringVar(value="18")

        r0 = tk.Frame(opts, bg=CLR["bg"])
        r0.pack(anchor="w", pady=px(3))
        tk.Label(r0, text=t("effects.message"), bg=CLR["bg"], fg=CLR["fg"]).pack(side="left")
        tk.Entry(
            r0,
            textvariable=self.text,
            width=36,
            font=(UI_FONT, 12),
            bg=CLR["panel"],
            fg=CLR["fg"],
            insertbackground=CLR["fg"],
        ).pack(side="left", padx=px(6))

        spin(opts, t("intro_maker.font_size_label"), self.size, 24, 120, 4).pack(
            anchor="w", pady=px(3)
        )
        combo(
            opts,
            t("side_by_side.label_position_label"),
            self.pos,
            list(fx.BANNER_PLACES),
            width=16,
        ).pack(anchor="w", pady=px(3))
        spin(
            opts,
            t("effects.appear_at_s"),
            self.start,
            0,
            3600,
            0.5,
            source=lambda: self.src.get().strip(),
        ).pack(anchor="w", pady=px(3))
        spin(opts, t("effects.hold_for_s"), self.hold, 0.5, 60, 0.5).pack(anchor="w", pady=px(3))
        spin(opts, "CRF:", self.crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self.btn = self.tab.make_render_btn(
            inner, t("effects.burn_subscribe_reminder"), self.render, width=30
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
            size = int(self.size.get())
            start = float(self.start.get())
            hold = float(self.hold.get())
        except ValueError:
            size, start, hold = 52, 5.0, 4.0

        end = start + hold
        crf = self.crf.get()
        text = self.text.get()
        pos = self.pos.get()

        banner = fx.Banner(text=text, size=size, start=start, end=end, position=pos, crf=crf)

        def _start(_probed: tuple[int, int]) -> None:
            cmd = fx.subscribe_cmd(src, out, banner)
            self.tab.run_ffmpeg(
                cmd,
                self.console,
                on_done=lambda rc: self.tab.show_result(rc, out),
                btn=self.btn,
            )

        tasks.submit(lambda: probe_wh(src), on_done=_start, name="render_subscribe")


class Countdown(EffectPage):
    """Countdown: its settings and its render."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        super().__init__(
            tab,
            nb,
            t("effects.countdown"),
            t("effects.countdown_timer_overlay"),
            t("effects.burns_a_live_countdown_clock_onto_the"),
            "_countdown",
        )
        inner = self.inner

        opts = lf(inner, t("effects.countdown_options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))

        self.count_from = tk.StringVar(value="10")
        self.start = tk.StringVar(value="2.0")
        self.size = tk.StringVar(value="80")
        self.crf = tk.StringVar(value="18")

        spin(opts, t("effects.count_from_s"), self.count_from, 3, 3600, 1).pack(
            anchor="w", pady=px(3)
        )
        spin(
            opts,
            t("effects.start_at_s"),
            self.start,
            0,
            3600,
            0.5,
            source=lambda: self.src.get().strip(),
        ).pack(anchor="w", pady=px(3))
        spin(opts, t("intro_maker.font_size_label"), self.size, 24, 200, 8).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, "CRF:", self.crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self.btn = self.tab.make_render_btn(
            inner, t("effects.burn_countdown"), self.render, width=30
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
            count_from = int(self.count_from.get())
            start = float(self.start.get())
            size = int(self.size.get())
        except ValueError:
            count_from, start, size = 10, 2.0, 80

        crf = self.crf.get()
        end = start + count_from

        # drawtext with a time-based expression that counts down
        cmd = fx.countdown_cmd(count_from, crf, end, out, size, src, start)
        self.tab.run_ffmpeg(
            cmd,
            self.console,
            on_done=lambda rc: self.tab.show_result(rc, out),
            btn=self.btn,
        )


class ProgressBar(EffectPage):
    """Progress bar: its settings and its render."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        super().__init__(
            tab,
            nb,
            t("effects.progress_bar"),
            t("effects.video_progress_bar"),
            t("effects.adds_a_youtube_style_thin_progress_bar"),
            "_progress",
        )
        inner = self.inner

        opts = lf(inner, t("effects.bar_options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))

        self.colour = tk.StringVar(value="FF0000")
        self.height = tk.StringVar(value="8")
        self.pos = tk.StringVar(value="Bottom")
        self.crf = tk.StringVar(value="18")

        r0 = tk.Frame(opts, bg=CLR["bg"])
        r0.pack(anchor="w", pady=px(3))
        tk.Label(r0, text=t("effects.bar_colour_hex_no"), bg=CLR["bg"], fg=CLR["fg"]).pack(
            side="left"
        )
        tk.Entry(
            r0,
            textvariable=self.colour,
            width=10,
            bg=CLR["panel"],
            fg=CLR["fg"],
            insertbackground=CLR["fg"],
        ).pack(side="left", padx=px(6))

        spin(opts, t("effects.bar_height_px"), self.height, 2, 40, 2).pack(anchor="w", pady=px(3))
        combo(
            opts, t("side_by_side.label_position_label"), self.pos, ["Bottom", "Top"], width=10
        ).pack(anchor="w", pady=px(3))
        spin(opts, "CRF:", self.crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self.btn = self.tab.make_render_btn(
            inner, t("effects.burn_progress_bar"), self.render, width=30
        )
        self.btn.pack(pady=px(10))
        self.console = self.tab.make_console_block(inner, height=7, bg=CLR["bg"])

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "progress")
        if not begun:
            return
        src, out, info = begun
        try:
            bar_h = int(self.tab.fx_num(self.height, t("region_blur.height_col"), 1, 200))
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self.tab)
            return
        w, h, fps, dur = fx.geometry(info)
        colour = self.colour.get().strip().lstrip("#") or "FF0000"
        y = 0 if self.pos.get() == "Top" else h - bar_h
        graph = fx.progressbar_graph(bar_h, colour, dur, fps, w, y)
        self.tab.fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", graph=graph),
            self.crf,
            self.btn,
            self.console,
        )


class Overlays:
    """The Overlays pages - emoji, lower third, subscribe, countdown, progress bar: one tab, with an inner tab each."""

    def __init__(self, tab: EffectsHost, nb: ttk.Notebook) -> None:
        outer = ttk.Frame(nb)
        nb.add(outer, text=t("effects.overlays"))
        ov_nb = ttk.Notebook(outer)
        ov_nb.pack(fill="both", expand=True, padx=px(8), pady=px(8))
        self.emoji = EmojiBurst(tab, ov_nb)
        self.lower_third = LowerThird(tab, ov_nb)
        self.subscribe = Subscribe(tab, ov_nb)
        self.countdown = Countdown(tab, ov_nb)
        self.progress_bar = ProgressBar(tab, ov_nb)

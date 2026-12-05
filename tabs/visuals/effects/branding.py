"""Special Effects: the Branding pages - meme caption, cinema bars, watermark."""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import messagebox, ttk

from core import filters as fl
from core.i18n import t, t_or
from core.ops import effects as fx
from core.ops.shared import RenderJob
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT
from tabs.kit.time_fields import frame_button, seconds_text
from tabs.visuals.effects.motion import MotionPart
from tabs.visuals.effects.shared import combo, lf, probe_duration, spin


class BrandingPart(MotionPart):
    """Special Effects: the Branding pages - meme caption, cinema bars, watermark."""

    def _build_branding_tab(self, nb: ttk.Notebook) -> None:
        outer = ttk.Frame(nb)
        nb.add(outer, text=t("effects.branding"))
        br_nb = ttk.Notebook(outer)
        br_nb.pack(fill="both", expand=True, padx=px(8), pady=px(8))
        self._build_br_meme(br_nb)
        self._build_br_cinebars(br_nb)
        self._build_br_watermark(br_nb)

    def _build_br_meme(self, nb: ttk.Notebook) -> None:
        inner, self._mc_src, self._mc_out = self._effect_page(
            nb,
            t("effects.meme_caption"),
            t("effects.impact_meme_caption"),
            t("effects.burns_large_white_impact_style_text_with"),
            "_meme",
        )

        opts = lf(inner, t("effects.caption_options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))

        self._mc_top = tk.StringVar(
            value=t_or("effects.sample.when_you_realise", "WHEN YOU REALISE")
        )
        self._mc_bot = tk.StringVar(
            value=t_or("effects.sample.it_was_that_easy", "IT WAS THAT EASY")
        )
        self._mc_size = tk.StringVar(value="72")
        self._mc_start = tk.StringVar(value="0")
        self._mc_hold = tk.StringVar(value="whole video")
        self._mc_crf = tk.StringVar(value="18")

        for lbl, var in [
            (t_or("effects.top_text", "Top text:"), self._mc_top),
            (t_or("effects.bottom_text", "Bottom text:"), self._mc_bot),
        ]:
            r = tk.Frame(opts, bg=CLR["bg"])
            r.pack(anchor="w", pady=px(3))
            tk.Label(r, text=lbl, bg=CLR["bg"], fg=CLR["fg"], width=16, anchor="e").pack(
                side="left"
            )
            tk.Entry(
                r,
                textvariable=var,
                width=40,
                bg=CLR["panel"],
                fg=CLR["fg"],
                insertbackground=CLR["fg"],
                font=(UI_FONT, 11),
            ).pack(side="left", padx=px(6))

        spin(opts, t("intro_maker.font_size_label"), self._mc_size, 24, 180, 4).pack(
            anchor="w", pady=px(3)
        )
        r2 = tk.Frame(opts, bg=CLR["bg"])
        r2.pack(anchor="w", pady=px(3))
        tk.Label(r2, text=t("pip.show_from_label"), bg=CLR["bg"], fg=CLR["fg"]).pack(side="left")
        tk.Entry(
            r2,
            textvariable=self._mc_start,
            width=8,
            bg=CLR["panel"],
            fg=CLR["fg"],
            insertbackground=CLR["fg"],
        ).pack(side="left", padx=px(4))
        frame_button(r2, self._mc_start, lambda: self._mc_src.get().strip(), seconds_text).pack(
            side="left"
        )
        tk.Label(r2, text=t("effects.duration_s_whole_video"), bg=CLR["bg"], fg=CLR["fg"]).pack(
            side="left"
        )
        tk.Entry(
            r2,
            textvariable=self._mc_hold,
            width=14,
            bg=CLR["panel"],
            fg=CLR["fg"],
            insertbackground=CLR["fg"],
        ).pack(side="left", padx=px(4))
        spin(opts, "CRF:", self._mc_crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self._mc_btn = self.make_render_btn(
            inner, t("effects.burn_meme_captions"), self._render_meme, width=30
        )
        self._mc_btn.pack(pady=px(10))
        self._mc_console = self.make_console_block(inner, height=7, bg=CLR["bg"])

    def _render_meme(self) -> None:
        src = self._mc_src.get().strip()
        out = self._mc_out.get().strip()
        if not src or not os.path.exists(src):
            messagebox.showwarning(t("common.warning"), t("common.no_input"))
            return
        if not out:
            messagebox.showwarning(t("common.warning"), t("effects.please_set_an_output_path"))
            return

        try:
            size = int(self._mc_size.get())
            start = float(self._mc_start.get())
        except ValueError:
            size, start = 72, 0.0

        crf = self._mc_crf.get()
        top = self._mc_top.get()
        bot = self._mc_bot.get()
        dur_s = self._mc_hold.get().strip()
        total = probe_duration(src)
        whole = dur_s.lower() == "whole video"
        end = total if whole else (start + float(dur_s))
        enable = f"between(t,{start},{end})"

        filters: list[str] = []
        for caption, y in ((top, "20"), (bot, "h-text_h-20")):
            if caption.strip():
                filters.append(
                    fl.DrawText(
                        textfile=fl.drawtext_text_file(caption),
                        font="impact",
                        fontsize=size,
                        fontcolor="white",
                        x="(w-text_w)/2",
                        y=y,
                        borderw=4,
                        bordercolor="black",
                        enable=enable,
                    ).filter()
                )

        if not filters:
            messagebox.showwarning(t("common.warning"), t("effects.enter_at_least_one_caption"))
            return

        cmd = fx.meme_cmd(crf, filters, out, src)
        self.run_ffmpeg(
            cmd,
            self._mc_console,
            on_done=lambda rc: self.show_result(rc, out),
            btn=self._mc_btn,
        )

    def _build_br_cinebars(self, nb: ttk.Notebook) -> None:
        inner, self._cb_src, self._cb_out = self._effect_page(
            nb,
            t("effects.cinematic_bars"),
            t("effects.cinematic_black_bars"),
            t("effects.adds_letterbox_bars_to_simulate_a_2"),
            "_cinebars",
        )

        opts = lf(inner, t("section.options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))
        self._cb_ratio = tk.StringVar(value="2.39:1 (Scope)")
        self._cb_anim = tk.BooleanVar(value=True)
        self._cb_adur = tk.StringVar(value="1.0")
        self._cb_crf = tk.StringVar(value="18")

        combo(
            opts,
            t("effects.aspect_ratio"),
            self._cb_ratio,
            ["2.39:1 (Scope)", "2.35:1 (Scope)", "2.20:1", "1.85:1 (Flat)"],
            width=18,
        ).pack(anchor="w", pady=px(3))
        r = tk.Frame(opts, bg=CLR["bg"])
        r.pack(anchor="w", pady=px(3))
        tk.Checkbutton(
            r,
            text=t("effects.animate_bars_sliding_in"),
            variable=self._cb_anim,
            bg=CLR["bg"],
            fg=CLR["fg"],
            selectcolor=CLR["panel"],
            activebackground=CLR["bg"],
        ).pack(side="left")
        spin(opts, t("pip.animation_duration_label"), self._cb_adur, 0.2, 3, 0.2).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, "CRF:", self._cb_crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self._cb_btn = self.make_render_btn(
            inner, t("effects.apply_cinematic_bars"), self._render_cinebars, width=30
        )
        self._cb_btn.pack(pady=px(10))
        self._cb_console = self.make_console_block(inner, height=7, bg=CLR["bg"])

    def _render_cinebars(self) -> None:
        begun = self._fx_begin(self._cb_src, self._cb_out, "cinebars")
        if not begun:
            return
        src, out, info = begun
        w, h, fps, _dur = fx.geometry(info)
        try:
            ratio = float(self._cb_ratio.get().split(":")[0])
            ad = self._fx_num(self._cb_adur, t("titles.animation"), 0.05, 30)
        except (ValueError, IndexError) as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        bar = max(0, int((h - w / ratio) / 2))
        if bar < 2:
            messagebox.showinfo(
                t("common.warning"),
                t("effects.this_video_is_already_as_wide_as"),
                parent=self,
            )
            return
        if self._cb_anim.get():
            ytop = f"if(lt(t,{ad:.3f}),-h+h*t/{ad:.3f},0)"
            ybot = f"if(lt(t,{ad:.3f}),H-h*t/{ad:.3f},H-h)"
        else:
            ytop, ybot = "0", "H-h"
        graph = fx.cinebars_graph(bar, fps, h, w, ybot, ytop)
        self._fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", graph=graph),
            self._cb_crf,
            self._cb_btn,
            self._cb_console,
        )

    def _build_br_watermark(self, nb: ttk.Notebook) -> None:
        inner, self._wm_src, self._wm_out = self._effect_page(
            nb,
            t("effects.social_watermark"),
            t("effects.social_media_watermark"),
            t("effects.burns_a_persistent_channel_handle_watermark_onto"),
            "_watermark",
        )

        opts = lf(inner, t("effects.watermark_options"))
        opts.pack(fill="x", padx=px(18), pady=px(8))

        self._wm_text = tk.StringVar(value="@YourChannel")
        self._wm_size = tk.StringVar(value="38")
        self._wm_pos = tk.StringVar(value="Bottom Right")
        self._wm_alpha = tk.StringVar(value="0.70")
        self._wm_crf = tk.StringVar(value="18")

        r0 = tk.Frame(opts, bg=CLR["bg"])
        r0.pack(anchor="w", pady=px(3))
        tk.Label(r0, text=t("effects.watermark_text"), bg=CLR["bg"], fg=CLR["fg"]).pack(side="left")
        tk.Entry(
            r0,
            textvariable=self._wm_text,
            width=28,
            font=(UI_FONT, 12),
            bg=CLR["panel"],
            fg=CLR["fg"],
            insertbackground=CLR["fg"],
        ).pack(side="left", padx=px(6))

        spin(opts, t("intro_maker.font_size_label"), self._wm_size, 12, 100, 2).pack(
            anchor="w", pady=px(3)
        )
        combo(
            opts,
            t("side_by_side.label_position_label"),
            self._wm_pos,
            ["Bottom Right", "Bottom Left", "Top Right", "Top Left", "Centre"],
            width=14,
        ).pack(anchor="w", pady=px(3))
        spin(opts, t("effects.opacity_0_1_1_0"), self._wm_alpha, 0.1, 1.0, 0.05, width=6).pack(
            anchor="w", pady=px(3)
        )
        spin(opts, "CRF:", self._wm_crf, 12, 30, 1).pack(anchor="w", pady=px(3))

        self._wm_btn = self.make_render_btn(
            inner, t("watermark.burn_watermark"), self._render_watermark, width=30
        )
        self._wm_btn.pack(pady=px(10))
        self._wm_console = self.make_console_block(inner, height=7, bg=CLR["bg"])

    def _render_watermark(self) -> None:
        src = self._wm_src.get().strip()
        out = self._wm_out.get().strip()
        if not src or not os.path.exists(src):
            messagebox.showwarning(t("common.warning"), t("common.no_input"))
            return
        if not out:
            messagebox.showwarning(t("common.warning"), t("effects.please_set_an_output_path"))
            return

        try:
            size = int(self._wm_size.get())
            alpha = float(self._wm_alpha.get())
        except ValueError:
            size, alpha = 38, 0.70

        crf = self._wm_crf.get()
        text = self._wm_text.get()
        pos = self._wm_pos.get()
        margin = 24

        pos_map = {
            "Bottom Right": (f"w-text_w-{margin}", f"h-text_h-{margin}"),
            "Bottom Left": (str(margin), f"h-text_h-{margin}"),
            "Top Right": (f"w-text_w-{margin}", str(margin)),
            "Top Left": (str(margin), str(margin)),
            "Centre": ("(w-text_w)/2", "(h-text_h)/2"),
        }
        x_e, y_e = pos_map.get(pos, pos_map["Bottom Right"])

        filter_str = fl.DrawText(
            textfile=fl.drawtext_text_file(text),
            font="sans bold",
            fontsize=size,
            fontcolor=f"white@{alpha}",
            x=x_e,
            y=y_e,
            shadowx=2,
            shadowy=2,
            shadowcolor=f"black@{min(alpha + 0.2, 1.0)}",
        ).filter()

        cmd = fx.watermark_cmd(crf, filter_str, out, src)
        self.run_ffmpeg(
            cmd,
            self._wm_console,
            on_done=lambda rc: self.show_result(rc, out),
            btn=self._wm_btn,
        )

"""Special Effects: what every effect's page uses - the page's services (an
overwrite-checked render, typed numbers read, the x264 encode) and the base of
each effect (its own inner tab with a source and an output)."""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable, Sequence
from dataclasses import replace
from functools import partial
from tkinter import messagebox, ttk

from core import ffmpeg as ff
from core.encoders import VideoEncode
from core.i18n import t
from core.ops import effects as fx
from core.ops.shared import RenderJob
from core.scaling import px
from tabs import common
from tabs.base_tab import CLR, UI_FONT, BaseTab
from tabs.visuals.effects.shared import add_hint
from tabs.widgets import FileRow, SaveRow, scroll_body


class EffectsHost(BaseTab):
    """The Special Effects page as its effects see it."""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.sources: list[tk.StringVar] = []  # every effect page's source video

    def run_ffmpeg(
        self,
        cmd: Sequence[object],
        console: tk.Text | None = None,
        on_done: Callable[[int], object] | None = None,
        btn: tk.Button | None = None,
        *,
        duration: float | None = None,
        output: str | None = None,
        inputs: Sequence[str] = (),
        name: str | None = None,
    ) -> str | None:
        """Effects that build their own command still get overwrite protection,
        playable 4:2:0 output, progress and the source as an input guard."""
        cmd = [str(c) for c in cmd]
        src = fx.first_input(cmd)
        if not inputs and src is not None:
            final = self.confirm_output(cmd[-1], [src])
            if not final:
                if btn is not None:
                    btn.config(state="normal")
                return None
            cmd[-1] = final
            fx.ensure_420(cmd)
            inputs = [src]
            if duration is None:
                duration = ff.duration_of(src) or None
        return super().run_ffmpeg(
            cmd, console, on_done, btn, duration=duration, output=output, inputs=inputs, name=name
        )

    @staticmethod
    def fx_num(
        var: tk.StringVar, label: str, lo: float | None = None, hi: int | None = None
    ) -> float:
        """Parse a numeric field ('1,5', '00:12.5' accepted); raises ValueError
        with a message naming the field."""
        return fx.typed_number(str(var.get()), label, lo, hi)

    def fx_begin(
        self, src_var: tk.StringVar, out_var: tk.StringVar, suffix: str = "fx"
    ) -> tuple[str, str, ff.MediaInfo] | None:
        """Validate source/output; returns (src, out, info) or None."""
        src = src_var.get().strip()
        if not src or not os.path.exists(src):
            messagebox.showwarning(t("common.warning"), t("common.no_input"), parent=self)
            return None
        info = ff.try_probe(src)
        if info is None or not info.has_video:
            messagebox.showerror(
                t("common.error"), t("effects.not_a_readable_video_src", src=src), parent=self
            )
            return None
        out = out_var.get().strip() or self.suggest_output(src, suffix, ".mp4")
        out = self.confirm_output(out, [src])
        if not out:
            return None
        out_var.set(out)
        return src, out, info

    def fx_run(
        self, job: RenderJob, crf_var: tk.StringVar, btn: tk.Button, console: tk.Text
    ) -> None:
        """Queue *job* encoded with x264 at the CRF in *crf_var* (the audio is
        copied when it can be)."""
        if job.audio is None:
            job = replace(job, audio=fx.effect_audio(job.info))
        if job.duration is None:
            job = replace(job, duration=fx.geometry(job.info)[3])
        venc = VideoEncode("libx264", "h264", args=fx.x264_args(str(crf_var.get())))
        common.render(self, job, encoder=venc, console=console, btn=btn)

    def effect_page(
        self, nb: ttk.Notebook, tab: str, title: str, hint: str, suffix: str
    ) -> tuple[tk.Frame, tk.StringVar, tk.StringVar]:
        """One effect's tab: its title and what it does, the source video and
        where the result goes (suggested from the source with *suffix*).
        Returns (the frame to add options to, source var, output var)."""
        f = ttk.Frame(nb)
        nb.add(f, text=tab)
        inner = scroll_body(f)
        tk.Label(
            inner, text=title, font=(UI_FONT, 12, "bold"), bg=CLR["bg"], fg=CLR["accent"]
        ).pack(anchor="w", padx=px(18), pady=px(14, 2))
        add_hint(inner, hint)
        src, out = tk.StringVar(), tk.StringVar()
        self.sources.append(src)
        FileRow(
            inner, t("common.source_video"), src, on_change=partial(_suggest_out, out, suffix)
        ).pack(fill="x", padx=px(18), pady=px(12, 4))
        SaveRow(inner, t("common.output_file"), out).pack(fill="x", padx=px(18), pady=px(4))
        return inner, src, out


def _suggest_out(out_var: tk.StringVar, suffix: str, src: str) -> None:
    """Name the output after a new source, unless one is already chosen."""
    if not out_var.get():
        out_var.set(os.path.splitext(src)[0] + suffix + ".mp4")


class EffectPage:
    """One effect: its inner tab (*tab_title*), with *title*, *hint*, the source
    and the output (named with *suffix*); the effect adds its settings below and
    renders them."""

    def __init__(
        self, tab: EffectsHost, nb: ttk.Notebook, tab_title: str, title: str, hint: str, suffix: str
    ) -> None:
        self.tab = tab
        self.inner, self.src, self.out = tab.effect_page(nb, tab_title, title, hint, suffix)

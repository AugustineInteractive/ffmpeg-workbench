"""Special Effects: what every effect uses - reading its settings, starting the render,
the effect pages and the Surprise me button."""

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
from tabs.base_tab import CLR, UI_FONT
from tabs.kit.effect_lab import EffectLab
from tabs.kit.tktyped import show_tab, shown_name, shown_tab, tab_names
from tabs.visuals.effects.shared import add_hint, inner_notebook
from tabs.visuals.effects.state import EffectsState
from tabs.widgets import FileRow, SaveRow, pick_other, scroll_body


class EnginePart(EffectsState):
    """Special Effects: what every effect uses - reading its settings, starting the render,"""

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

    def _fx_num(
        self, var: tk.StringVar, label: str, lo: float | None = None, hi: int | None = None
    ) -> float:
        """Parse a numeric field ('1,5', '00:12.5' accepted); raises ValueError
        with a message naming the field."""
        try:
            val = ff.parse_time(str(var.get()).strip())
        except ValueError:
            try:
                val = float(str(var.get()).replace(",", "."))
            except ValueError:
                raise ValueError(f"'{label}' must be a number.") from None
        if (lo is not None and val < lo) or (hi is not None and val > hi):
            raise ValueError(f"'{label}' must be between {lo} and {hi}.")
        return val

    def _fx_begin(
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

    def _fx_run(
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

    def _effect_pages(self) -> list[tuple[tk.Misc, ttk.Notebook | None, str]]:
        """Every effect on the page: (its tab, the tab's own notebook, the page
        in it) - or (an effect lab, None, an effect id)."""
        out: list[tuple[tk.Misc, ttk.Notebook | None, str]] = []
        for name in tab_names(self.notebook):
            page = self.nametowidget(name)
            if isinstance(page, EffectLab):
                out += [(page, None, e.id) for e in page.effects]
                continue
            inner = inner_notebook(page)
            if inner is not None:
                out += [(page, inner, sub) for sub in tab_names(inner)]
        return out

    def surprise(self) -> None:
        """🎲 Surprise me: a random effect from anywhere on the page, shown."""
        here = shown_tab(self.notebook)
        current: tuple[tk.Misc, ttk.Notebook | None, str] | None = None
        if isinstance(here, EffectLab):
            current = (here, None, here.effect.id)
        elif here is not None:
            inner = inner_notebook(here)
            if inner is not None and shown_name(inner):
                current = (here, inner, shown_name(inner))
        page, inner, which = pick_other(self._effect_pages(), current)
        show_tab(self.notebook, str(page))
        if isinstance(page, EffectLab):
            page.choose(which)
        elif inner is not None:
            show_tab(inner, which)

    def _lab_do(self, what: Callable[[EffectLab], object]) -> None:
        """Run *what* on the effects page on show (not on the older tabs)."""
        page = shown_tab(self.notebook)
        if isinstance(page, EffectLab):
            what(page)

    def _effect_page(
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
        self._sources.append(src)
        FileRow(
            inner, t("common.source_video"), src, on_change=partial(self._suggest_out, out, suffix)
        ).pack(fill="x", padx=px(18), pady=px(12, 4))
        SaveRow(inner, t("common.output_file"), out).pack(fill="x", padx=px(18), pady=px(4))
        return inner, src, out

    @staticmethod
    def _suggest_out(out_var: tk.StringVar, suffix: str, src: str) -> None:
        """Name the output after a new source, unless one is already chosen."""
        if not out_var.get():
            out_var.set(os.path.splitext(src)[0] + suffix + ".mp4")

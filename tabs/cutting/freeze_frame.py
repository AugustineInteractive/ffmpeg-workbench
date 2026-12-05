"""
tabs/cutting/freeze_frame.py  -  Freeze Frame

Hold a frame: insert a freeze in the middle of a clip (picture pauses,
sound pauses with it or keeps playing), extend the end with the last frame,
or export just the frozen moment as a clip.  Optional flash, black-and-
white and caption while frozen - the classic "record scratch" moment.
"""

from __future__ import annotations

import os
import shutil
import tkinter as tk
from dataclasses import replace
from tkinter import messagebox, ttk

from core import ffmpeg as ff
from core.i18n import Labels, t, t_or
from core.ops import freeze_frame as fz
from core.ops.shared import RenderJob, encoded_audio
from core.scaling import px
from tabs import common, framestep
from tabs.base_tab import CLR, UI_FONT, BaseTab
from tabs.kit.time_fields import MomentPicker
from tabs.kit.tktyped import on_write
from tabs.widgets import FileRow, FramePreview, output_section, scroll_body

MODE_NAMES = Labels(
    "freeze_frame.modes",
    {
        "insert": "Insert a freeze",
        "end": "Freeze the ending",
        "only": "Freeze only",
    },
)
MODE_BLURBS = Labels(
    "freeze_frame.mode_blurbs",
    {
        "insert": "Pause the picture at the chosen moment, then carry on.",
        "end": "Hold the last frame at the end of the clip.",
        "only": "Export just the frozen moment as a still clip.",
    },
)


def modes() -> list[tuple[str, str, str]]:
    """(code, name, what it does) for each mode, in the language in force."""
    return [(k, MODE_NAMES[k], MODE_BLURBS[k]) for k in MODE_NAMES]


AUDIO = Labels(
    "freeze_frame.audio",
    {
        "pause": "Sound pauses during the freeze",
        "continue": "Sound keeps playing",
        "mute": "No sound",
    },
)


class FreezeFrameTab(BaseTab):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.src_var = tk.StringVar()
        self._info: ff.MediaInfo | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        body, opt = self._build_header()
        self._build_output(body, opt)
        self._build_render(body)

    def _build_header(self) -> tuple[tk.Frame, tk.LabelFrame]:
        self.make_header(
            self,
            t("tab.freeze_frame"),
            t("freeze_frame.pause_the_picture_on_a_moment_with"),
            icon="⏸",
        )
        body = scroll_body(self)
        self.src_row = FileRow(
            body, t("common.source_video"), self.src_var, on_change=self._source_changed
        )
        self.src_row.pack(fill="x", padx=px(20), pady=px(10, 4))
        pv = tk.Frame(body)
        pv.pack(pady=px(4))
        self.preview = FramePreview(pv, 480, 270)
        self.preview.pack()
        self.pos_var = tk.DoubleVar(value=0)
        self.slider = ttk.Scale(
            pv,
            from_=0,
            to=1,
            variable=self.pos_var,
            length=px(480),
            command=lambda _v: self._moved(),
        )
        self.slider.pack(fill="x")
        framestep.slider(self.slider, self.preview)  # , and . step a frame

        opt = tk.LabelFrame(body, text=t("freeze_frame.freeze"), padx=px(12), pady=px(6))
        opt.pack(fill="x", padx=px(20), pady=px(4))
        self.mode_var = tk.StringVar(value="insert")
        for key, label, desc in modes():
            row = tk.Frame(opt)
            row.pack(fill="x")
            tk.Radiobutton(
                row, text=label, value=key, variable=self.mode_var, width=18, anchor="w"
            ).pack(side="left")
            tk.Label(row, text=desc, fg=CLR["fgdim"], font=(UI_FONT, 9)).pack(side="left")
        return body, opt

    def _build_output(self, body: tk.Frame, opt: tk.LabelFrame) -> None:
        r = tk.Frame(opt)
        r.pack(fill="x", pady=px(6, 2))
        tk.Label(r, text=t("freeze_frame.at")).pack(side="left")
        self.at = MomentPicker(r, value="0", width=12)
        self.at.pack(side="left", padx=px(4))
        tk.Label(r, text=t("freeze_frame.follows_the_slider_hold_for_s")).pack(side="left")
        self.hold_var = tk.StringVar(value="2")
        tk.Entry(r, textvariable=self.hold_var, width=6).pack(side="left", padx=px(4))
        self._build_more(opt)
        r2 = tk.Frame(opt)
        r2.pack(fill="x", pady=px(2))
        self.audio_var = tk.StringVar(value=AUDIO["pause"])
        ttk.Combobox(
            r2, textvariable=self.audio_var, values=list(AUDIO.values()), state="readonly", width=32
        ).pack(side="left")
        self.flash_var = tk.BooleanVar(value=False)
        self.mono_var = tk.BooleanVar(value=False)
        tk.Checkbutton(r2, text=t("freeze_frame.white_flash"), variable=self.flash_var).pack(
            side="left", padx=px(8)
        )
        tk.Checkbutton(
            r2, text=t("freeze_frame.black_white_while_frozen"), variable=self.mono_var
        ).pack(side="left")
        r3 = tk.Frame(opt)
        r3.pack(fill="x", pady=px(2))
        tk.Label(r3, text=t("freeze_frame.caption_while_frozen")).pack(side="left")
        self.caption_var = tk.StringVar()
        tk.Entry(r3, textvariable=self.caption_var, width=40).pack(side="left", padx=px(4))
        r4 = tk.Frame(opt)
        r4.pack(fill="x", pady=px(2))
        tk.Label(
            r4,
            text=t_or("freeze_frame.slow_zoom_in_while_frozen", "Slow zoom in while frozen (%):"),
        ).pack(side="left")
        self.zoom_var = tk.DoubleVar(value=0.0)
        tk.Scale(
            r4,
            variable=self.zoom_var,
            from_=0,
            to=50,
            resolution=1,
            orient="horizontal",
            length=px(200),
        ).pack(side="left", padx=px(6))

        self.encoder, self.out_row = output_section(
            body,
            t("common.output_file"),
            ("h264", "hevc", "av1", "vp9"),
            suggest=lambda: self.suggest_output(self.src_row.path, "freeze"),
        )

    def _build_more(self, opt: tk.LabelFrame) -> None:
        """More moments to freeze at (Insert a freeze): add the one in "At", or clear them."""
        row = tk.Frame(opt)
        row.pack(fill="x", pady=px(2))
        tk.Label(row, text=t("freeze_frame.also_freeze_at")).pack(side="left")
        self.more_var = tk.StringVar(value="")
        self.more_lbl = tk.Label(row, text=t("freeze_frame.no_more_moments"), fg=CLR["fgdim"])
        self.more_lbl.pack(side="left", padx=px(4))
        tk.Button(
            row, text=t("freeze_frame.add_this_moment"), relief="flat", command=self._add_moment
        ).pack(side="left", padx=px(4))
        tk.Button(
            row,
            text=t("freeze_frame.clear_moments"),
            relief="flat",
            command=lambda: self.more_var.set(""),
        ).pack(side="left")
        on_write(self.more_var, self._show_moments)

    def _add_moment(self) -> None:
        """The moment in "At" joins the list (each moment once)."""
        try:
            at = self.at.seconds(0.0, "At") or 0.0
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        self.mode_var.set("insert")  # more than one freeze is inserted freezes
        self.more_var.set(fz.join_moments([*fz.parse_moments(self.more_var.get()), at]))

    def _show_moments(self) -> None:
        moments = fz.parse_moments(self.more_var.get())
        text = ", ".join(ff.format_time(m) for m in moments)
        self.more_lbl.config(text=text or t("freeze_frame.no_more_moments"))

    def _build_render(self, body: tk.Frame) -> None:
        self.btn_render = self.make_render_btn(
            body, t("freeze_frame.create"), self._render, width=22
        )
        self.btn_render.pack(pady=px(8))
        self.console = self.make_console_block(body, height=5)

    def _source_changed(self, path: str) -> None:
        self._info = ff.try_probe(path)
        dur = self._info.duration if self._info else 0.0
        self.slider.configure(to=max(dur, 0.01))
        self.pos_var.set(dur / 2)
        self.preview.load(path, dur, dur / 2)
        self._moved()
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "freeze"))

    def _moved(self) -> None:
        pos = float(self.pos_var.get())
        self.at.set(pos)
        self.preview.show(pos)

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        dur = info.duration
        try:
            at = self.at.seconds(0.0, "At") or 0.0
            hold = common.number(self.hold_var.get(), t("freeze_frame.hold_for"), 0.04, 600)
            if not 0 <= at < dur:
                raise ValueError(
                    f"The freeze time must be inside the clip (0 - {ff.format_time(dur)})."
                )
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        out = common.output_for(self, self.out_row, src, "freeze")
        if not out:
            return
        audio_mode = next((k for k, v in AUDIO.items() if v == self.audio_var.get()), "pause")
        freeze = fz.Freeze(
            mode=self.mode_var.get(),
            at=at,
            hold=hold,
            audio_mode=audio_mode,
            flash=self.flash_var.get(),
            mono=self.mono_var.get(),
            zoom=float(self.zoom_var.get()) / 100,
            more=tuple(m for m in fz.parse_moments(self.more_var.get()) if 0 <= m < dur),
        )
        work_dir = None
        if self.caption_var.get().strip():
            from core.paths import temp_dir

            work_dir = temp_dir("freeze_")
            starts = [a for a, _b in freeze.windows(dur)]
            sc = fz.caption_script(self.caption_var.get(), common.even_size(info), starts, hold)
            freeze = replace(freeze, caption_ass=sc.write(os.path.join(work_dir, "caption.ass")))
        graph, total, audio_out = fz.freeze_graph(
            freeze, dur, has_audio=info.has_audio, size=common.even_size(info)
        )
        container = common.container_of(out)
        audio = encoded_audio(container, audio_out)

        def done(rc: int) -> None:
            if work_dir:
                shutil.rmtree(work_dir, ignore_errors=True)
            self.show_result(rc, out)

        common.render(
            self,
            RenderJob(
                src=src,
                info=info,
                out=out,
                graph=graph,
                name="Freeze Frame",
                audio=audio,
                duration=total,
            ),
            encoder=self.encoder,
            console=self.console,
            btn=self.btn_render,
            on_done=done,
        )

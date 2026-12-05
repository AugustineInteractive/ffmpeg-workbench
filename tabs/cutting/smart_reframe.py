"""
tabs/cutting/smart_reframe.py  -  Smart Reframe

Turn landscape video into vertical / square (or any aspect) while the crop
window follows the action.

1. Analysis: FFmpeg reduces every frame to a small motion-energy map
   (frame differences at 8 fps); the centre of motion is tracked with a
   dead zone, smoothing and a gentle pull back to the centre, and snaps at
   scene cuts.
2. Render: the crop position is updated on every output frame (sendcmd),
   so the camera glides instead of jumping.

"Fit with blurred background" keeps the whole picture instead.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import NamedTuple

from core import ffmpeg as ff
from core.i18n import Labels, t
from core.ops import reframe as rf
from core.ops.shared import RenderJob, frame_rate, keep_audio_args
from core.scaling import px
from tabs import common
from tabs.base_tab import CLR, UI_FONT, BaseTab
from tabs.kit.tktyped import on_write
from tabs.widgets import FileRow, output_section, scroll_body


class Ratio(NamedTuple):
    """One row of RATIOS: how it's named, width:height, output size."""

    label: str
    ratio: tuple[int, int]
    size: tuple[int, int]


RATIOS = {
    "9:16": Ratio("9:16 - Shorts, Reels, TikTok", (9, 16), (1080, 1920)),
    "1:1": Ratio("1:1 - square", (1, 1), (1080, 1080)),
    "4:5": Ratio("4:5 - Instagram portrait", (4, 5), (1080, 1350)),
    "16:9": Ratio("16:9 - widescreen", (16, 9), (1920, 1080)),
    "4:3": Ratio("4:3 - classic", (4, 3), (1440, 1080)),
}
MODES = Labels(
    "smart_reframe.modes",
    {
        "follow": "Follow the action (responsive)",
        "smooth": "Smooth drift (calm, centred)",
        "centre": "Fixed centre (no tracking)",
        "fixed": "Fixed - you choose where",
        "fit": "Fit whole picture with blurred background",
    },
)


#: how RATIOS is shown (in the current language)
RATIO_LABELS = Labels("smart_reframe.ratios", {k: v.label for k, v in RATIOS.items()})


class SmartReframeTab(BaseTab):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.src_var = tk.StringVar()
        self._info: ff.MediaInfo | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        self.make_header(
            self,
            t("tab.smart_reframe"),
            t("toolinfo.smart_reframe"),
            icon="🎯",
        )
        body = scroll_body(self)
        self.src_row = FileRow(
            body, t("common.source_video"), self.src_var, on_change=self._source_changed
        )
        self.src_row.pack(fill="x", padx=px(20), pady=px(10, 2))
        self.info_lbl = tk.Label(body, text="", fg=CLR["fgdim"])
        self.info_lbl.pack(anchor="w", padx=px(24))

        opt = tk.LabelFrame(body, text=t("smart_reframe.reframe"), padx=px(12), pady=px(8))
        opt.pack(fill="x", padx=px(20), pady=px(6))
        self.ratio_var = tk.StringVar(value=RATIO_LABELS["9:16"])
        self.mode_var = tk.StringVar(value=MODES["follow"])
        r0 = tk.Frame(opt)
        r0.pack(fill="x", pady=px(2))
        tk.Label(r0, text=t("smart_reframe.shape"), width=12, anchor="w").pack(side="left")
        rb = ttk.Combobox(
            r0,
            textvariable=self.ratio_var,
            values=list(RATIO_LABELS.values()),
            state="readonly",
            width=30,
        )
        rb.pack(side="left")
        rb.bind("<<ComboboxSelected>>", lambda _e: self._ratio_changed())
        tk.Label(r0, text=t("smart_reframe.output_size")).pack(side="left", padx=px(12, 2))
        self.ow_var, self.oh_var = tk.StringVar(value="1080"), tk.StringVar(value="1920")
        tk.Entry(r0, textvariable=self.ow_var, width=6).pack(side="left")
        tk.Label(r0, text="×").pack(side="left")
        tk.Entry(r0, textvariable=self.oh_var, width=6).pack(side="left")
        r1 = tk.Frame(opt)
        r1.pack(fill="x", pady=px(2))
        tk.Label(r1, text=t("smart_reframe.camera"), width=12, anchor="w").pack(side="left")
        ttk.Combobox(
            r1, textvariable=self.mode_var, values=list(MODES.values()), state="readonly", width=40
        ).pack(side="left")
        self.place_row = self._build_place(opt)
        on_write(self.mode_var, self._mode_changed)
        self.place_anchor = tk.Label(
            opt,
            text=t("smart_reframe.tracking_analyses_the_whole_clip_first_about"),
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
        )
        self.place_anchor.pack(anchor="w")

        self.encoder, self.out_row = output_section(
            body,
            t("common.output_file"),
            ("h264", "hevc", "av1", "vp9"),
            suggest=lambda: self.suggest_output(self.src_row.path, "reframed"),
        )
        self.btn_render = self.make_render_btn(
            body, t("smart_reframe.reframe_2"), self._render, width=22
        )
        self.btn_render.pack(pady=px(8))
        self.console = self.make_console_block(body, height=6)

    def _build_place(self, opt: tk.LabelFrame) -> tk.Frame:
        """Where a still window sits ("Fixed - you choose where"): across and down."""
        row = tk.Frame(opt)
        tk.Label(row, text=t("smart_reframe.place"), width=12, anchor="w").pack(side="left")
        self.across_var, self.down_var = tk.IntVar(value=50), tk.IntVar(value=50)
        for label, var in (
            (t("smart_reframe.left_to_right"), self.across_var),
            (t("smart_reframe.top_to_bottom"), self.down_var),
        ):
            tk.Label(row, text=label).pack(side="left", padx=px(6, 2))
            tk.Scale(row, variable=var, from_=0, to=100, orient="horizontal", length=px(130)).pack(
                side="left"
            )
        return row

    def _mode(self) -> str:
        return MODES.code_of(self.mode_var.get(), "follow")

    def _mode_changed(self) -> None:
        if self._mode() == "fixed":
            self.place_row.pack(fill="x", pady=px(2), before=self.place_anchor)
        else:
            self.place_row.pack_forget()

    def _ratio_key(self) -> str:
        return RATIO_LABELS.code_of(self.ratio_var.get(), "9:16")

    def _ratio_changed(self) -> None:
        ow, oh = RATIOS[self._ratio_key()].size
        self.ow_var.set(str(ow))
        self.oh_var.set(str(oh))

    def _fixed_centre(self, size: tuple[int, int], window: tuple[int, int]) -> rf.Point:
        across, down = float(self.across_var.get()) / 100, float(self.down_var.get()) / 100
        return rf.fixed_centre(across, down, size, window)

    def _source_changed(self, path: str) -> None:
        self._info = ff.try_probe(path)
        if self._info is not None and self._info.has_video:
            w, h = self._info.require_video().display_size
            self.info_lbl.config(text=f"{w}×{h}, {ff.format_time(self._info.duration)}")
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "reframed"))

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        try:
            ow = (
                int(common.number(self.ow_var.get(), t("region_blur.width_col"), 16, 8192)) // 2 * 2
            )
            oh = (
                int(common.number(self.oh_var.get(), t("region_blur.height_col"), 16, 8192))
                // 2
                * 2
            )
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        out = common.output_for(self, self.out_row, src, "reframed")
        if not out:
            return
        mode = self._mode()
        rw, rh = RATIOS[self._ratio_key()].ratio
        w, h = common.even_size(info)
        cw, ch = rf.crop_box(w, h, rw, rh)
        dur = info.duration
        container = common.container_of(out)
        venc = self.encoder.video_encode(container)
        if mode == "fit":
            common.render(
                self,
                RenderJob(
                    src=src, info=info, out=out, chain=rf.fit_chain(ow, oh), name="Smart Reframe"
                ),
                encoder=venc,
                console=self.console,
                btn=self.btn_render,
            )
            return
        job = rf.ReframeJob(
            src=src,
            source=(w, h),
            window=(cw, ch),
            out_size=(ow, oh),
            fps=info.require_video().fps or 30.0,
            rate=frame_rate(info),
            duration=info.duration,
            tuning=None
            if mode in ("centre", "fixed")
            else rf.TUNING.get(mode, rf.TUNING["follow"]),
            venc=venc,
            audio=keep_audio_args(info, container),
            fixed=self._fixed_centre((w, h), (cw, ch)) if mode == "fixed" else None,
        )

        self.log(
            self.console,
            t("smart_reframe.reframing_w_h_cw_ch_window_ow", w=w, h=h, cw=cw, ch=ch, ow=ow, oh=oh),
        )
        common.queue_job(
            self,
            common.Job(name="Smart Reframe", out=out, work=job.run, duration=dur, inputs=[src]),
            btn=self.btn_render,
            console=self.console,
        )

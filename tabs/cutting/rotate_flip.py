"""
tabs/cutting/rotate_flip.py  -  Rotate & Flip

Turn sideways phone videos the right way up, mirror selfies, and so on.

* Lossless (default for MP4/MOV/MKV): only the orientation flag (display
  matrix) changes - instant, no quality loss, audio and every track kept.
  Players, browsers, phones and editors all honour it.
* Re-encode: the pixels are actually rotated, for software that ignores
  orientation flags.  Uses the chosen encoder; audio is copied.
"""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Sequence

from core import ffmpeg as ff
from core import outputs
from core.i18n import t, t_or
from core.ops.rotate_flip import (
    LOSSLESS_CONTAINERS,
    RotateBatch,
    batch_extension,
    lossless_cmd,
    reencode_chain,
)
from core.ops.shared import RenderJob
from core.scaling import px
from tabs import common
from tabs.base_tab import CLR, UI_FONT, BaseTab, add_tooltip
from tabs.kit import dialogs
from tabs.widgets import CompareView, EncoderPanel, FileRow, save_section, scroll_body

ROTATIONS = [
    (0, "rotate_flip.no_rotation"),
    (90, "rotate_flip.clockwise"),
    (180, "rotate_flip.half_turn"),
    (270, "rotate_flip.anticlockwise"),
]


class RotateFlipTab(BaseTab):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.src_var = tk.StringVar()
        self._info: ff.MediaInfo | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        self.make_header(self, t("tab.rotate_flip"), t("rotate_flip.subtitle"), icon="🔄")
        body = scroll_body(self)
        self._build_source(body)
        self.info_lbl = tk.Label(body, text="", fg=CLR["fgdim"], font=(UI_FONT, 9))
        self.info_lbl.pack(anchor="w", padx=px(24))

        self.compare = CompareView(body, 360, 240)
        self.compare.pack(pady=px(6))

        opts = tk.LabelFrame(
            body, text=f"  {t('rotate_flip.rotation_section')}  ", padx=px(12), pady=px(8)
        )
        opts.pack(fill="x", padx=px(20), pady=px(4))
        self.rot_var = tk.IntVar(value=90)
        r0 = tk.Frame(opts)
        r0.pack(fill="x")
        for deg, label in ROTATIONS:
            tk.Radiobutton(
                r0,
                text=t(label),
                value=deg,
                variable=self.rot_var,
                indicatoron=False,
                width=18,
                pady=px(6),
                selectcolor=CLR["accent"],
                cursor="hand2",
                command=self._changed,
            ).pack(side="left", padx=px(3))
        r1 = tk.Frame(opts)
        r1.pack(fill="x", pady=px(8, 0))
        self.hflip_var = tk.BooleanVar(value=False)
        self.vflip_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            r1,
            text=t("rotate_flip.mirror_left_right"),
            variable=self.hflip_var,
            command=self._changed,
        ).pack(side="left", padx=px(4))
        tk.Checkbutton(
            r1,
            text=t("rotate_flip.flip_upside_down"),
            variable=self.vflip_var,
            command=self._changed,
        ).pack(side="left", padx=px(12))
        self._build_straighten(opts)

        meth = tk.LabelFrame(body, text=t("voice_isolation.method"), padx=px(12), pady=px(8))
        meth.pack(fill="x", padx=px(20), pady=px(4))
        self.lossless_var = tk.BooleanVar(value=True)
        tk.Radiobutton(
            meth,
            text=t("rotate_flip.lossless_change_the_orientation_flag_only_instan"),
            value=True,
            variable=self.lossless_var,
            command=self._method_changed,
        ).pack(anchor="w")
        tk.Radiobutton(
            meth,
            text=t("rotate_flip.re_encode_rotate_the_pixels_for_software"),
            value=False,
            variable=self.lossless_var,
            command=self._method_changed,
        ).pack(anchor="w")
        self.encoder = EncoderPanel(meth, codecs=("h264", "hevc", "av1", "vp9", "prores"))

        self.out_row = save_section(
            body, t("common.output_file"), suggest=lambda: self._suggest(self.src_row.path)
        )
        self.btn_render = self.make_render_btn(body, t("rotate_flip.apply"), self._render, width=22)
        self.btn_render.pack(pady=px(8))
        self.console = self.make_console_block(body, height=5)

    def _build_source(self, body: tk.Frame) -> None:
        """The video to turn - or several, with the same settings."""
        self.src_row = FileRow(
            body, t("common.source_video"), self.src_var, on_change=self._source_changed
        )
        self.src_row.pack(fill="x", padx=px(20), pady=px(10, 4))
        # part of the source row: a Builder step (which hides that row) turns only its own video
        self.btn_many = tk.Button(
            self.src_row,
            text=t("rotate_flip.several"),
            relief="flat",
            cursor="hand2",
            command=self._render_many,
        )
        self.btn_many.pack(side="right", padx=px(0, 6))
        add_tooltip(self.btn_many, t("rotate_flip.several_tip"))

    def _build_straighten(self, opts: tk.LabelFrame) -> None:
        """A few degrees either way, for a tilted horizon."""
        r2 = tk.Frame(opts)
        r2.pack(fill="x", pady=px(8, 0))
        tk.Label(r2, text=t_or("rotate_flip.straighten", "Straighten (°):")).pack(side="left")
        self.tilt_var = tk.DoubleVar(value=0.0)
        tk.Scale(
            r2,
            variable=self.tilt_var,
            from_=-10,
            to=10,
            resolution=0.1,
            orient="horizontal",
            length=px(260),
            command=lambda _v: self._changed(),
        ).pack(side="left", padx=px(6))
        tk.Label(
            r2,
            text=t_or(
                "rotate_flip.straighten_hint",
                "a tilted horizon: turned a little and zoomed to fill (re-encodes)",
            ),
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
        ).pack(side="left")

    def _suggest(self, src: str) -> str:
        return self.suggest_output(src, "rotated") if src else ""

    def _source_changed(self, path: str) -> None:
        self._info = ff.try_probe(path)
        if self._info is not None and self._info.video is not None:
            v = self._info.require_video()
            w, h = v.display_size
            flag = f", orientation flag: {v.rotation}° clockwise" if v.rotation else ""
            self.info_lbl.config(text=t("rotate_flip.w_h_as_displayed_flag", w=w, h=h, flag=flag))
        self.compare.load(path)
        self._changed()
        if not self.out_row.path:
            self.out_row.set(self._suggest(path))

    def _method_changed(self) -> None:
        if self.lossless_var.get():
            self.encoder.pack_forget()
        else:
            self.encoder.pack(anchor="w", pady=px(6, 0))

    def _straighten(self) -> tuple[float, int, int] | None:
        """The straightening (degrees, width, height as displayed), or None."""
        tilt = float(self.tilt_var.get())
        if abs(tilt) < 0.01 or self._info is None or self._info.video is None:
            return None
        return (tilt, *common.even_size(self._info))

    def _changed(self) -> None:
        self.compare.set_filter(
            reencode_chain(
                self.rot_var.get(), self.hflip_var.get(), self.vflip_var.get(), self._straighten()
            )
        )

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        rot, hf, vf = self.rot_var.get(), self.hflip_var.get(), self.vflip_var.get()
        out = common.output_for(self, self.out_row, src, "rotated")
        if not out:
            return
        tilt = self._straighten()
        if self.lossless_var.get() and tilt is not None:
            self.log_tagged(
                self.console,
                t_or(
                    "rotate_flip.straighten_reencodes",
                    "Straightening turns the pixels themselves - re-encoding.",
                ),
                "warn",
            )
        elif self.lossless_var.get():
            if common.container_of(out) not in LOSSLESS_CONTAINERS:
                self.log_tagged(
                    self.console,
                    t("rotate_flip.lossless_rotation_needs_an_mp4_mov_or"),
                    "warn",
                )
            else:
                cmd = lossless_cmd(src, out, info.require_video().rotation, rot, hf, vf)
                self.run_ffmpeg(
                    cmd,
                    self.console,
                    on_done=lambda rc: self.show_result(rc, out),
                    btn=self.btn_render,
                    duration=info.duration or None,
                    output=out,
                    inputs=[src],
                    name="Rotate & Flip",
                )
                return
        common.render(
            self,
            RenderJob(
                src=src,
                info=info,
                out=out,
                chain=reencode_chain(rot, hf, vf, tilt),
                name="Rotate & Flip",
            ),
            encoder=self.encoder,
            console=self.console,
            btn=self.btn_render,
        )

    def _render_many(self, paths: Sequence[str] = ()) -> None:
        """The same turn for several files, each saved next to its original."""
        paths = paths or dialogs.ask_open_many("video", title=t("rotate_flip.several"), parent=self)
        if not paths:
            return
        lossless = bool(self.lossless_var.get()) and abs(float(self.tilt_var.get())) < 0.01
        jobs: list[tuple[str, str]] = []
        for src in paths:
            out = self.suggest_output(src, "rotated", batch_extension(src, lossless))
            jobs.append((src, outputs.unique_path(out)))
        batch = RotateBatch(
            jobs=jobs,
            rot_cw=self.rot_var.get(),
            hflip=self.hflip_var.get(),
            vflip=self.vflip_var.get(),
            venc=self.encoder.video_encode("mp4"),
            tilt=float(self.tilt_var.get()),
            lossless=lossless,
        )
        self.log(self.console, t("rotate_flip.several_queued", n=len(jobs)))
        common.queue_job(
            self,
            common.Job(
                name="Rotate & Flip",
                out=os.path.dirname(jobs[0][1]),
                work=batch.run,
                inputs=list(paths),
            ),
            btn=self.btn_many,
            console=self.console,
        )

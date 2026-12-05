"""
tabs/visuals/deinterlace.py  -  Deinterlace

Turn interlaced video (TV, camcorder, DVD) into clean progressive frames:

* Smart - finds the frames that are actually interlaced (idet) and fixes
  only those; progressive frames pass through untouched.  Recommended.
* Every frame - deinterlace everything (for files with wrong flags).
* Double rate - one frame per field: 25i -> 50p / 29.97i -> 59.94p, the
  smoothest motion, like the original broadcast.
* Undo telecine - film transferred to 29.97 fps (3:2 pulldown) back to its
  original 23.976 progressive frames.

The field order is read from the file; it can be forced when the file lies.
"""

from __future__ import annotations

import tkinter as tk
from functools import partial
from tkinter import ttk

from core import ffmpeg as ff
from core import tasks
from core.i18n import Labels, t, t_or
from core.ops.deinterlace import SCAN_FRAMES, FieldScan, deinterlace_chain, scan_fields
from core.ops.shared import RenderJob
from core.scaling import px
from tabs import common
from tabs.base_tab import CLR, BaseTab
from tabs.widgets import CompareView, FileRow, output_section, scroll_body

MODES = Labels(
    "deinterlace.modes",
    {
        "smart": "Smart - only frames that are interlaced (recommended)",
        "all": "Every frame",
        "double": "Double frame rate (smoothest motion)",
        "ivtc": "Undo telecine (film at 29.97 → 23.976)",
    },
)
ENGINES = Labels(
    "deinterlace.engines",
    {
        "bwdif": "BWDIF (best)",
        "yadif": "YADIF (classic)",
        "w3fdif": "W3FDIF (BBC)",
        "estdif": "ESTDIF (edge-directed)",
    },
)
ORDERS = Labels(
    "deinterlace.orders",
    {"auto": "From the file", "tff": "Top field first", "bff": "Bottom field first"},
)


class DeinterlaceTab(BaseTab):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.src_var = tk.StringVar()
        self._info: ff.MediaInfo | None = None
        self._job: str | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        self.make_header(
            self,
            t("tab.deinterlace"),
            t("deinterlace.remove_the_comb_lines_from_interlaced_video"),
            icon="〰",
        )
        body = scroll_body(self)
        self.src_row = FileRow(
            body, t("common.source_video"), self.src_var, on_change=self._source_changed
        )
        self.src_row.pack(fill="x", padx=px(20), pady=px(10, 2))
        self.info_lbl = tk.Label(body, text="", fg=CLR["fgdim"], anchor="w")
        self.info_lbl.pack(fill="x", padx=px(20))
        check = tk.Frame(body)  # does it really need deinterlacing? (files often say wrongly)
        check.pack(fill="x", padx=px(20), pady=px(2))
        self.btn_check = tk.Button(
            check, text=t("deinterlace.check"), relief="flat", command=self.check_fields
        )
        self.btn_check.pack(side="left")
        self.check_lbl = tk.Label(
            check, text="", fg=CLR["fgdim"], anchor="w", justify="left", wraplength=px(520)
        )
        self.check_lbl.pack(side="left", fill="x", padx=px(8))
        self.compare = CompareView(
            body, 400, 225, after_label=t_or("deinterlace.deinterlaced", "Deinterlaced")
        )
        self.compare.pack(pady=px(4))
        opt = tk.LabelFrame(body, text=t("deinterlace.deinterlace"), padx=px(12), pady=px(8))
        opt.pack(fill="x", padx=px(20), pady=px(4))

        def choice(var: tk.StringVar, values: list[str], width: int) -> ttk.Combobox:
            cb = ttk.Combobox(opt, textvariable=var, values=values, state="readonly", width=width)
            cb.bind("<<ComboboxSelected>>", lambda _e: self._changed())
            return cb

        self.mode_var = tk.StringVar(value=MODES["smart"])
        self.form_row(
            opt,
            0,
            t("beat_sync.lbl_mode"),
            choice(self.mode_var, list(MODES.values()), 46),
            label_width=12,
        )
        self.engine_var = tk.StringVar(value=ENGINES["bwdif"])
        self.form_row(
            opt,
            1,
            t("sync.method_label"),
            choice(self.engine_var, list(ENGINES.values()), 24),
            label_width=12,
        )
        self.order_var = tk.StringVar(value=ORDERS["auto"])
        self.form_row(
            opt,
            2,
            t("deinterlace.field_order"),
            choice(self.order_var, list(ORDERS.values()), 24),
            label_width=12,
        )
        self.encoder, self.out_row = output_section(
            body,
            t("common.output_file"),
            ("h264", "hevc", "av1", "prores"),
            suggest=lambda: self.suggest_output(self.src_row.path, "progressive"),
        )
        self.btn_render = self.make_render_btn(
            body, t("deinterlace.deinterlace_2"), self._render, width=22
        )
        self.btn_render.pack(pady=px(8))
        self.console = self.make_console_block(body, height=5)

    def _keys(self) -> tuple[str, str, str]:
        mode = next((k for k, v in MODES.items() if v == self.mode_var.get()), "smart")
        engine = next((k for k, v in ENGINES.items() if v == self.engine_var.get()), "bwdif")
        order = next((k for k, v in ORDERS.items() if v == self.order_var.get()), "auto")
        return mode, engine, order

    def _chain(self) -> str:
        return deinterlace_chain(*self._keys())

    def _source_changed(self, path: str) -> None:
        self._info = info = ff.try_probe(path)
        if info is not None and info.has_video:
            fo = info.require_video().field_order or "unknown"
            label = {
                "progressive": "progressive",
                "tt": "interlaced, top field first",
                "bb": "interlaced, bottom field first",
                "tb": "interlaced (top coded first)",
                "bt": "interlaced (bottom coded first)",
            }.get(fo, fo)
            self.info_lbl.config(
                text=t(
                    "deinterlace.width_height_fps_3f_fps_the_file",
                    width=info.require_video().width,
                    height=info.require_video().height,
                    fps=info.require_video().fps,
                    label=label,
                )
            )
        self.check_lbl.config(text="")
        self.compare.load(path)
        self._changed()
        if not self.out_row.path:
            self.out_row.set(self.suggest_output(path, "progressive"))

    # ── Checking the video ────────────────────────────────────────────
    def check_fields(self) -> None:
        """Watch a stretch of the video for interlaced frames, then set the
        mode and field order to suit what was seen."""
        info, path = self._info, self.src_row.path
        if info is None or not info.has_video:
            self.check_lbl.config(text=t("deinterlace.check_first"))
            return
        self.btn_check.config(state="disabled")
        self.check_lbl.config(text=t("deinterlace.checking", n=SCAN_FRAMES))
        tasks.submit(
            partial(scan_fields, path, info.duration),
            on_done=partial(self._checked, path),
            on_error=self._check_failed,
            name="FieldScan",
        )

    def _checked(self, path: str, scan: FieldScan) -> None:
        self.btn_check.config(state="normal")
        if path != self.src_row.path:
            return  # another video was chosen meanwhile
        advice = scan.advice()
        if advice is not None:
            mode, order = advice
            self.mode_var.set(MODES[mode])
            self.order_var.set(ORDERS[order])
            self._changed()
        key = scan.verdict + (f"_{scan.order}" if scan.verdict == "interlaced" else "")
        self.check_lbl.config(text=t(f"deinterlace.scan.{key}", n=scan.looked_at))

    def _check_failed(self, exc: BaseException) -> None:
        self.btn_check.config(state="normal")
        self.check_lbl.config(text=t("deinterlace.check_failed", error=str(exc)))

    def _show_filter(self) -> None:
        self._job = None
        self.compare.set_filter(self._chain())

    def _changed(self) -> None:
        if self._job is not None:
            self.after_cancel(self._job)
        self._job = self.after(250, self._show_filter)

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src)
        if info is None:
            return
        out = common.output_for(self, self.out_row, src, "progressive")
        if not out:
            return
        self.log(self.console, self._chain())
        common.render(
            self,
            RenderJob(src=src, info=info, out=out, chain=self._chain(), name="Deinterlace"),
            encoder=self.encoder,
            console=self.console,
            btn=self.btn_render,
        )

"""
tabs/social/subtitle_converter.py  -  Subtitle Converter

Turn a subtitle file - or a text subtitle track inside a video - into SRT,
WebVTT, ASS or LRC (song lyrics), whatever it was written in.  Optionally
move every line earlier or later, or fix subtitles made for another frame
rate (23.976 ↔ 25 and friends).  The work is in core/ops/subconvert.py.
"""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import messagebox, ttk

from core import ffmpeg as ff
from core.i18n import Labels, t
from core.ops import subconvert as sc
from core.queue_manager import TaskContext
from core.scaling import px
from tabs import common
from tabs.base_tab import CLR, BaseTab
from tabs.widgets import FileRow, SaveRow, scroll_body

FORMAT_LABELS = Labels(
    "subtitle_converter.formats",
    {
        "srt": "SRT (works almost everywhere)",
        "vtt": "WebVTT (web players, YouTube)",
        "ass": "ASS (styled subtitles)",
        "lrc": "LRC (song lyrics)",
    },
)
RATE_FIXES = Labels(
    "subtitle_converter.rate_fixes",
    {
        "none": "No change",
        "23.976_to_25": "Made for 23.976 fps, video is 25",
        "25_to_23.976": "Made for 25 fps, video is 23.976",
        "24_to_25": "Made for 24 fps, video is 25",
        "25_to_24": "Made for 25 fps, video is 24",
        "23.976_to_24": "Made for 23.976 fps, video is 24",
        "24_to_23.976": "Made for 24 fps, video is 23.976",
    },
)


class SubtitleConverterTab(BaseTab):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.src_var = tk.StringVar()
        self.tracks: list[tuple[str, int]] = []  # (label, stream index) of a video's text tracks
        self._build_ui()

    def _build_ui(self) -> None:
        self.make_header(
            self, t("tab.subtitle_converter"), t("subtitle_converter.subtitle"), icon="🔁"
        )
        body = scroll_body(self)
        self.src_row = FileRow(
            body,
            t("subtitle_converter.source"),
            self.src_var,
            kind="subtitle_source",
            on_change=self._source_changed,
        )
        self.src_row.pack(fill="x", padx=px(20), pady=px(10, 2))
        self._track_anchor = tk.Frame(body)  # holds the track choice when there is one
        self._track_anchor.pack(fill="x")
        self.track_row = tk.Frame(self._track_anchor)
        tk.Label(self.track_row, text=t("subtitle_converter.track")).pack(side="left")
        self.track_var = tk.StringVar()
        self.track_cb = ttk.Combobox(
            self.track_row, textvariable=self.track_var, state="readonly", width=48
        )
        self.track_cb.pack(side="left", padx=px(6))
        self.note = tk.Label(body, text="", fg=CLR["fgdim"], justify="left")
        self.note.pack(anchor="w", padx=px(20))
        self._build_format(body)
        self._build_timing(body)
        self.clean_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            body, text=t("subtitle_converter.remove_hearing_impaired"), variable=self.clean_var
        ).pack(anchor="w", padx=px(20), pady=px(4, 0))
        tk.Label(
            body, text=t("subtitle_converter.remove_hearing_impaired_hint"), fg=CLR["fgdim"]
        ).pack(anchor="w", padx=px(40))
        self.out_row = SaveRow(
            body, t("common.output_file"), kind="subtitle", ext=self._ext, suggest=self._suggest
        )
        self.out_row.pack(fill="x", padx=px(20), pady=px(8, 4))
        self.btn = self.make_render_btn(body, t("subtitle_converter.convert"), self._convert)
        self.btn.pack(pady=px(8))
        self.console = self.make_console_block(body, height=5, expand=False)

    def _build_format(self, body: tk.Frame) -> None:
        box = tk.LabelFrame(body, text=t("subtitle_converter.convert_to"), padx=px(12), pady=px(6))
        box.pack(fill="x", padx=px(20), pady=px(6))
        self.fmt_var = tk.StringVar(value="srt")
        for code, label in FORMAT_LABELS.items():
            tk.Radiobutton(
                box, text=label, variable=self.fmt_var, value=code, command=self._fmt_changed
            ).pack(anchor="w")

    def _build_timing(self, body: tk.Frame) -> None:
        box = tk.LabelFrame(
            body, text=t("subtitle_converter.timing_optional"), padx=px(12), pady=px(6)
        )
        box.pack(fill="x", padx=px(20), pady=px(4))
        row = tk.Frame(box)
        row.pack(fill="x", pady=px(2))
        tk.Label(row, text=t("subtitle_converter.move_by_s")).pack(side="left")
        self.shift_var = tk.StringVar(value="0")
        tk.Entry(row, textvariable=self.shift_var, width=8).pack(side="left", padx=px(6))
        tk.Label(row, text=t("subtitle_converter.negative_earlier"), fg=CLR["fgdim"]).pack(
            side="left"
        )
        row = tk.Frame(box)
        row.pack(fill="x", pady=px(2))
        tk.Label(row, text=t("subtitle_converter.frame_rate_fix")).pack(side="left")
        self.rate_var = tk.StringVar(value=RATE_FIXES["none"])
        ttk.Combobox(
            row,
            textvariable=self.rate_var,
            values=list(RATE_FIXES.values()),
            state="readonly",
            width=36,
        ).pack(side="left", padx=px(6))

    # ── Source ────────────────────────────────────────────────────────
    def load_file(self, path: str) -> bool:
        self.src_row.set(path)
        self.src_row.flush()  # look at it now, not after the typing pause
        return True

    def _source_changed(self, path: str) -> None:
        self.tracks = []
        self.track_row.pack_forget()
        self.note.config(text="")
        if not path or os.path.splitext(path)[1].lower() in sc.SUBTITLE_FILE_EXTS:
            self._fmt_changed()
            return
        info = ff.try_probe(path)
        streams: tuple[ff.Stream, ...] = info.streams if info else ()
        subs = [s for s in streams if s.type == "subtitle"]
        pictures = [s for s in subs if sc.is_picture(s.codec)]
        for n, s in enumerate(x for x in subs if not sc.is_picture(x.codec)):
            lang = (s.tags or {}).get("language", "")
            title = (s.tags or {}).get("title", "")
            label = f"{n + 1}: {s.codec}" + (f" · {lang}" if lang else "")
            self.tracks.append((label + (f" · {title}" if title else ""), s.index))
        if self.tracks:
            self.track_cb.config(values=[x[0] for x in self.tracks])
            self.track_var.set(self.tracks[0][0])
            self.track_row.pack(anchor="w", padx=px(20), pady=px(2))
        if pictures:
            self.note.config(text=t("subtitle_converter.picture_tracks_skipped", n=len(pictures)))
        elif not self.tracks:
            self.note.config(text=t("subtitle_converter.no_text_subtitles"))
        self._fmt_changed()

    def _track(self) -> int | None:
        """The chosen track of a video (None for a subtitle file)."""
        if not self.tracks:
            return None
        return next((i for label, i in self.tracks if label == self.track_var.get()), None)

    # ── Output ────────────────────────────────────────────────────────
    def _ext(self) -> str:
        return sc.FORMATS[self.fmt_var.get()][0]

    def _suggest(self) -> str:
        src = self.src_row.path
        return self.suggest_output(src, "converted", self._ext()) if src else ""

    def _fmt_changed(self) -> None:
        """Keep the output's name, with the new format's extension."""
        out = self.out_row.var.get().strip()
        if out:
            self.out_row.var.set(os.path.splitext(out)[0] + self._ext())
        elif self.src_row.path:
            self.out_row.var.set(self._suggest())

    def retime(self) -> sc.Retime:
        """The timing change asked for (raises ValueError for a bad number)."""
        shift = common.number(
            self.shift_var.get().strip() or "0", t("subtitle_converter.move_by_s"), -36000, 36000
        )
        fix = RATE_FIXES.code_of(self.rate_var.get(), "none")
        return sc.Retime(shift, sc.FRAME_RATE_FIXES.get(fix, 1.0))

    def _convert(self) -> None:
        src = self.src_row.path
        if not src or not os.path.isfile(src):
            messagebox.showwarning(t("common.warning"), t("common.no_input"), parent=self)
            return
        is_file = os.path.splitext(src)[1].lower() in sc.SUBTITLE_FILE_EXTS
        track = None if is_file else self._track()
        if not is_file and track is None:
            messagebox.showwarning(
                t("common.warning"), t("subtitle_converter.no_text_subtitles"), parent=self
            )
            return
        try:
            retime = self.retime()
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        out = self.confirm_output(
            self.out_row.var.get().strip() or self._suggest(), [src], default_ext=self._ext()
        )
        if not out:
            return
        self.out_row.var.set(out)
        job = sc.Conversion(
            src=src,
            fmt=self.fmt_var.get(),
            track=track,
            retime=retime,
            clean=self.clean_var.get(),
        )

        def work(_p: object, _c: object, ctx: TaskContext) -> int:
            job.run(ctx.tempdir(), ctx.run, ctx.output(out), ctx.log)
            return 0

        common.queue_job(
            self,
            common.Job(name="Subtitle Converter", out=out, work=work, inputs=[src]),
            btn=self.btn,
            console=self.console,
        )

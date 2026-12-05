"""Quick Trimmer: the page - the source, the timeline and marks (timeline.py,
marks.py), the export options (options.py), previews and the export itself."""

from __future__ import annotations

import contextlib
import logging
import os
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox
from typing import ClassVar

from core import ffmpeg as ff
from core import proc as _proc
from core import ui as _ui
from core.hardware import launch_preview
from core.i18n import t, t_or
from core.ops import trim
from core.scaling import px
from tabs import framestep
from tabs.base_tab import CLR, MONO_FONT, UI_FONT, BaseTab, add_tooltip, make_header
from tabs.cutting.trimmer.keyframes import Keyframes
from tabs.cutting.trimmer.marks import MarksBox
from tabs.cutting.trimmer.options import ExportOptions
from tabs.cutting.trimmer.timeline import Marks, TrimTimeline, fmt_time
from tabs.kit import dialogs
from tabs.kit.contracts import ScrubTransport, Transport
from tabs.kit.tktyped import on_write
from tabs.widgets import SaveRow

logger = logging.getLogger("crossfader.cutting.trimmer")


def parse_time(time_str: str) -> float:
    """HH:MM:SS.ms, MM:SS.ms, seconds (',' accepted as decimal point).
    Raises ValueError on anything else - never silently returns 0."""
    return ff.parse_time(time_str)


class TrimmerTab(BaseTab):
    #: the names Builder recipes saved these settings under before they moved into parts
    RECIPE_KEYS: ClassVar[dict[str, str]] = {
        "marks.start": "_start_var",
        "marks.end": "_end_var",
        "marks.scrub": "_scrub",
        "export.copy": "_copy_mode",
        "export.crf": "_crf_var",
        "export.cut_out": "_cut_out",
        "export.fade": "_fade_var",
    }

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.file_path = ""
        self.preview_proc = None
        self.marks = Marks()
        self._last: tuple[float, float] | None = None  # the last good (start, end)
        self._build_ui()

    @property
    def duration(self) -> float:
        return self.marks.duration

    # ── Contracts (tabs/kit/contracts.py) ─────────────────────────────────
    def transport(self) -> Transport | None:
        return ScrubTransport(self.marks.scrub, lambda: self.duration)

    def mark_in(self) -> None:
        self.box.mark_here(self.marks.start)

    def mark_out(self) -> None:
        self.box.mark_here(self.marks.end)

    def hotkey_actions(self) -> dict[str, Callable[[], object]]:
        """This tool's own hotkeys (core/hotkeys.py; tabs/kit/contracts.py HasHotkeys)."""
        return {
            "preview_selection": self._preview_selection,
            "cut_mode": self.export.flip_cut_out,
        }

    def _build_ui(self) -> None:
        make_header(self, t("tab.quick_trimmer"), t("trimmer.subtitle"), icon="✂")
        row = tk.Frame(self)
        row.pack(fill="x", padx=px(20), pady=px(14, 4))
        tk.Label(row, text=t("common.source_video"), font=(UI_FONT, 10, "bold")).pack(side="left")
        self._src_var = tk.StringVar()
        src_entry = tk.Entry(row, textvariable=self._src_var, width=62, relief="flat")
        src_entry.pack(side="left", padx=px(8))
        src_entry.bind("<Return>", lambda _e: self._load_typed_source())
        src_entry.bind("<FocusOut>", lambda _e: self._load_typed_source())
        tk.Button(
            row, text=t("btn.browse"), command=self._browse, cursor="hand2", relief="flat"
        ).pack(side="left")
        box = tk.LabelFrame(self, text=t("trimmer.timeline_section"), padx=px(8), pady=px(6))
        box.pack(fill="x", padx=px(20), pady=px(4))
        self.timeline = TrimTimeline(box, self.marks, self._dragged)
        info = tk.Frame(self)
        info.pack(fill="x", padx=px(20), pady=px(2))
        self._info_lbl = tk.Label(
            info, text=t("common.no_file_loaded"), fg=CLR["fgdim"], font=(MONO_FONT, 9)
        )
        self._info_lbl.pack(side="left")
        self._dur_lbl = tk.Label(info, text="", fg=CLR["accent"], font=(MONO_FONT, 9, "bold"))
        self._dur_lbl.pack(side="right")
        self.box = MarksBox(
            self,
            self.marks,
            typed=self._apply_typed_times,
            scrubbed=self._on_scrub,
            show_frame=self._preview_at_scrub,
            fps=lambda: framestep.fps_of(self.file_path),
        )
        self.preview = self.box.preview
        self._preview_t = 0.0
        self._preview_soon = _ui.debounce(self, 90, lambda: self.preview.show(self._preview_t))
        self.export = ExportOptions(self, snap=self._snap_start)
        self.keyframes = Keyframes(found=self._show_keyframes)
        on_write(self.export.copy, self._show_keyframes)
        self._out_var = tk.StringVar()
        SaveRow(self, t("common.output_file"), self._out_var).pack(
            fill="x", padx=px(20), pady=px(6)
        )
        self._build_buttons()

    def _build_buttons(self) -> None:
        row = tk.Frame(self)
        row.pack(pady=px(8))
        preview = tk.Button(
            row,
            text=t("trimmer.preview_selected_button"),
            bg=CLR["accent"],
            fg="white",
            width=28,
            command=self._preview_selection,
        )
        preview.pack(side="left", padx=px(8))
        add_tooltip(preview, t("trimmer.preview_the_selected_region_in_ffplay_space"))
        self.btn_render = self.make_render_btn(
            row, t("trimmer.export_button"), self._run_trim, width=28
        )
        self.btn_render.pack(side="left", padx=px(8))
        add_tooltip(self.btn_render, t("trimmer.export_the_trimmed_clip_ctrl_s"))
        self.console = self.make_console_block(self, height=5, padx=px(20), pady=px(4))

    # ── The source ───────────────────────────────────────────────────
    def _browse(self) -> None:
        p = dialogs.askopenfilename(
            filetypes=[
                (
                    "Video",
                    "*.mp4 *.mov *.mkv *.avi *.webm *.m4v *.mts *.m2ts *.ts *.flv *.wmv *.3gp",
                ),
                ("All", "*"),
            ]
        )
        if p:
            self.load_file(p)

    def _load_typed_source(self) -> None:
        p = self._src_var.get().strip().strip('"')
        if p and p != self.file_path and os.path.isfile(p):
            self.load_file(p)

    def _default_out(self, src: str) -> str:
        ext = os.path.splitext(src)[1] if self.export.copy.get() else ".mp4"
        return self.suggest_output(src, "trimmed", ext or ".mp4")

    def load_file(self, path: str) -> bool:
        info = ff.try_probe(path)
        if info is None or not info.duration:
            messagebox.showerror(t("common.error"), t("common.no_input") + f"\n{path}", parent=self)
            return False
        self.file_path = path
        self._src_var.set(path)
        video = info.require_video() if info.video else None
        self.marks.duration = video.duration if video and video.duration else info.duration
        self._out_var.set(self._default_out(path))
        self.marks.start.set(fmt_time(0))
        self.marks.end.set(fmt_time(self.duration))
        self.marks.scrub.set(0.0)
        self.box.slider.config(to=max(self.duration, 1))
        self._info_lbl.config(text=f"{os.path.basename(path)}  ·  {info.summary()}")
        self._update_dur()
        self.timeline.draw()
        self.preview.load(path, duration=self.duration, at=0.0)
        self.keyframes.load(path)
        self._show_keyframes()
        return True

    def _show_keyframes(self) -> None:
        """The keyframes on the timeline while the cut is lossless (they matter only then)."""
        self.timeline.keyframes = self.keyframes.times if self.export.copy.get() else ()
        self.timeline.draw()

    def _snap_start(self) -> None:
        """Move the start mark to the nearest keyframe: the lossless cut starts exactly there."""
        start, _end = self.marks.span()
        k = self.keyframes.nearest(start)
        if k is None:
            self.log_tagged(self.console, t("trimmer.no_keyframes_yet"), "warn")
            return
        self.marks.start.set(fmt_time(k))
        self._apply_typed_times()

    # ── The marks ────────────────────────────────────────────────────
    def _apply_typed_times(self, *_: object) -> None:
        """A mark typed (Enter or leaving the box): kept inside the video, or put back."""
        try:
            s_sec = parse_time(self.marks.start.get())
            e_sec = parse_time(self.marks.end.get())
        except ValueError:
            self.log_tagged(self.console, t("trimmer.invalid_range_message"), "warn")
            last_start, last_end = self._last or (0.0, self.duration)
            self.marks.start.set(fmt_time(last_start))
            self.marks.end.set(fmt_time(last_end))
            return
        s_sec = max(0.0, min(s_sec, max(0.0, self.duration - 0.04)))
        e_sec = max(s_sec + 0.04, min(e_sec, self.duration)) if self.duration else e_sec
        self._last = (s_sec, e_sec)
        self.marks.start.set(fmt_time(s_sec))
        self.marks.end.set(fmt_time(e_sec))
        self.marks.scrub.set(s_sec)
        self.box.show_scrub(s_sec)
        self._show_frame(s_sec)
        self._update_dur()
        self.timeline.draw()

    def _show_frame(self, at: float) -> None:
        self._preview_t = float(at)
        if self.file_path:
            self._preview_soon()

    def _dragged(self, at: float, what: str) -> None:
        if what == "scrub":
            self.box.show_scrub(at)
        self._show_frame(at)
        self._update_dur()

    def _update_dur(self) -> None:
        s_sec, e_sec = self.marks.span()
        with contextlib.suppress(tk.TclError):
            self._dur_lbl.config(
                text=t("trimmer.clip_length_sel", sel=fmt_time(max(0.0, e_sec - s_sec)))
            )

    def _on_scrub(self, val: str) -> None:
        self._show_frame(float(val))
        self.box.show_scrub(float(val))
        self.timeline.draw()

    # ── Previews ─────────────────────────────────────────────────────
    def _stop_preview(self) -> None:
        if self.preview_proc:
            try:
                self.preview_proc.terminate()
            except OSError:
                logger.debug("_stop_preview: best-effort step failed", exc_info=True)

    def _preview_at_scrub(self) -> None:
        if not self.file_path:
            messagebox.showwarning(t("common.warning"), t("common.no_input"))
            return
        self._stop_preview()
        self.preview_proc = launch_preview(self.file_path, start_time=self.marks.scrub.get())

    def _preview_selection(self) -> None:
        if not self.file_path:
            messagebox.showwarning(t("common.warning"), t("common.no_input"))
            return
        self._stop_preview()
        ss, ee = self.marks.span()
        cmd = trim.preview_cmd(
            self.file_path, ss, ee, f"Trim Preview  {fmt_time(ss)} – {fmt_time(ee)}"
        )
        self.preview_proc = _proc.spawn(cmd)

    # ── The export ───────────────────────────────────────────────────
    def _keep(self) -> tuple[float, float] | None:
        """(start, end) of the part to keep; None after saying the marks are wrong."""
        try:
            ss, end = parse_time(self.marks.start.get()), parse_time(self.marks.end.get())
        except ValueError:
            ss, end = 0.0, 0.0
        if end - ss <= 0:
            messagebox.showerror(
                t("trimmer.invalid_range_error"), t("trimmer.invalid_range_message"), parent=self
            )
            return None
        return ss, end

    def _copy_cmd(self, ss: float, end: float, out: str, container: str) -> tuple[list[str], float]:
        """Lossless (stream copy) from the keyframe at or before *ss*."""
        k = trim.keyframe_at_or_before(self.file_path, ss)
        k = ss if k is None else k
        if ss - k > 0.01:
            self.log_tagged(
                self.console,
                t_or(
                    "trimmer.snapped_note",
                    "ℹ Lossless cuts must start on a keyframe: starting at {at} "
                    "({before:.2f} s before your mark). Untick 'stream copy' for a frame-exact cut.",
                ).format(at=fmt_time(k), before=ss - k),
                "info",
            )
        self.log(
            self.console,
            t(
                "trimmer.lossless_trim_k_end_end2",
                k=fmt_time(k),
                end=fmt_time(end),
                end2=fmt_time(end - k),
            ),
        )
        return trim.copy_cmd(self.file_path, k, end, out, container), end - k

    def _encode_cmd(
        self, ss: float, end: float, out: str, container: str
    ) -> tuple[list[str], float]:
        """Frame-exact: re-encoded with H.264 at the chosen CRF."""
        crf = self.export.crf_value()
        info = ff.try_probe(self.file_path)
        cmd = trim.encode_cmd(
            self.file_path,
            ss,
            end,
            out,
            container,
            crf,
            has_audio=bool(info and info.has_audio),
            fade=self.export.fade_value(),
        )
        self.log(
            self.console,
            t(
                "trimmer.frame_accurate_trim_ss_end_crf_crf",
                ss=fmt_time(ss),
                end=fmt_time(end),
                crf=crf,
            ),
        )
        return cmd, end - ss

    def _cut_out_cmd(
        self, ss: float, end: float, out: str, container: str
    ) -> tuple[list[str], float] | None:
        """Everything but the selection, joined (frame-exact, re-encoded)."""
        info = ff.try_probe(self.file_path)
        total = info.duration if info else self.duration
        try:
            cmd, dur = trim.cut_out_cmd(
                self.file_path,
                (ss, end),
                total,
                out,
                container,
                self.export.crf_value(),
                has_audio=bool(info and info.has_audio),
                fade=self.export.fade_value(),
            )
        except ValueError:
            messagebox.showwarning(
                t("common.warning"),
                t_or("trimmer.nothing_left", "Cutting that out would leave nothing."),
                parent=self,
            )
            return None
        self.log(
            self.console,
            t_or("trimmer.cutting_out", "Cutting out {ss} – {end}: {left} left").format(
                ss=fmt_time(ss), end=fmt_time(end), left=fmt_time(dur)
            ),
        )
        return cmd, dur

    def _run_trim(self) -> None:
        if not self.file_path:
            messagebox.showwarning(t("common.warning"), t("common.no_input"), parent=self)
            return
        try:
            self.focus_set()
            self._apply_typed_times()
        except (tk.TclError, ValueError):
            logger.debug("_run_trim: best-effort step failed", exc_info=True)
        marks = self._keep()
        if marks is None:
            return
        ss, end = marks
        out = self._out_var.get().strip() or self._default_out(self.file_path)
        copy = self.export.copy.get()
        default_ext = os.path.splitext(self.file_path)[1] if copy else ".mp4"
        out = self.confirm_output(out, [self.file_path], default_ext=default_ext or ".mp4")
        if not out:
            return
        self._out_var.set(out)
        with contextlib.suppress(tk.TclError):
            self.console.delete("1.0", tk.END)
        container = os.path.splitext(out)[1].lstrip(".").lower()
        if self.export.cut_out.get():
            built = self._cut_out_cmd(ss, end, out, container)
            if built is None:
                return
            cmd, dur = built
        else:
            build = self._copy_cmd if copy else self._encode_cmd
            cmd, dur = build(ss, end, out, container)
        self.run_ffmpeg(
            cmd,
            self.console,
            on_done=lambda rc: self.show_result(rc, out),
            btn=self.btn_render,
            duration=dur,
            output=out,
            inputs=[self.file_path],
            name="Quick Trimmer",
        )

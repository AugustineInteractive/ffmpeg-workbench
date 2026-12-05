"""Laugh Track Remover: the page - the source, the engine choice showing one of the
two engine panels (tabs/audio/laugh_track/panels.py), the output and the render."""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import messagebox
from typing import ClassVar

from core import proc as _proc
from core.i18n import t
from core.ops import laugh_track as lt
from core.queue_manager import Hooks, TaskContext
from core.scaling import px
from core.timecode import Timecode
from tabs.audio.laugh_track.panels import AiEngine, ClassicCleanup, find_separator
from tabs.base_tab import CLR, MONO_FONT, UI_FONT, BaseTab
from tabs.kit import dialogs
from tabs.widgets import SaveRow, output_box


class LaughTrackRemoverTab(BaseTab):
    """Canned laughter out of a programme: FFmpeg's filters stacked, or AI stem
    separation when the separator is installed."""

    #: the names Builder recipes saved these settings under before they moved into panels
    RECIPE_KEYS: ClassVar[dict[str, str]] = {
        "_ai.model": "_ai_model",
        "_classic.profile.use": "_use_profile",
        "_classic.sample_start": "_sample_start",
        "_classic.sample_end": "_sample_end",
        "_classic.reduction": "_nr_strength",
        "_classic.noise_floor": "_noise_floor",
        "_classic.centre.use": "_use_center",
        "_classic.centre_mix": "_center_mix",
        "_classic.centre_only": "_stereo_cancel",
        "_classic.eq.use": "_use_eq",
        "_classic.eq_low": "_eq_low",
        "_classic.eq_high": "_eq_high",
        "_classic.eq_depth": "_eq_depth",
        "_classic.gate.use": "_use_gate",
        "_classic.gate_threshold": "_gate_thresh",
        "_classic.gate_ratio": "_gate_ratio",
    }

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.file_path = ""
        self.duration = 0.0
        self.preview_proc = None
        self._channels = 2
        self._rate = 48000
        self._build_ui()
        self._ai.check()

    def _out_ext(self) -> str:
        return ".mp4" if self._export_mode.get() == "video" else ".wav"

    # ── Building ─────────────────────────────────────────────────────
    def _build_ui(self) -> None:
        self.make_header(self, t("tab.laugh_track_remover"), t("laugh_track.subtitle"))
        self._build_source()
        self._build_engine_choice()
        engines = tk.Frame(self)  # holds whichever engine is chosen, in its place
        engines.pack(fill="x", pady=0)
        self._ai = AiEngine(engines)
        self._classic = ClassicCleanup(engines)
        self._build_output()
        self._build_buttons()
        self.console = self.make_console_block(self, height=6, padx=px(20), pady=px(4, 10))
        self._classic.show_steps()
        self._show_engine()

    def _build_source(self) -> None:
        row = tk.Frame(self)
        row.pack(fill="x", padx=px(20), pady=px(10, 4))
        tk.Label(row, text=t("common.source_file"), font=(UI_FONT, 10, "bold")).pack(side="left")
        self._src_var = tk.StringVar()
        tk.Entry(row, textvariable=self._src_var, width=55, relief="flat", font=(UI_FONT, 10)).pack(
            side="left", padx=px(8)
        )
        tk.Button(
            row,
            text=t("btn.browse"),
            command=self._browse,
            cursor="hand2",
            relief="flat",
            font=(UI_FONT, 9),
        ).pack(side="left")
        self._info_lbl = tk.Label(row, text="", fg=CLR.get("fgdim", "#888888"), font=(MONO_FONT, 9))
        self._info_lbl.pack(side="left", padx=px(10))

    def _build_engine_choice(self) -> None:
        row = tk.Frame(self)
        row.pack(fill="x", padx=px(20), pady=px(4, 8))
        tk.Label(row, text=t("laugh_track.engine_section"), font=(UI_FONT, 10, "bold")).pack(
            side="left"
        )
        self._engine_var = tk.StringVar(value="ffmpeg")
        tk.Radiobutton(
            row,
            text=t("laugh_track.ffmpeg_option"),
            variable=self._engine_var,
            value="ffmpeg",
            font=(UI_FONT, 10),
            command=self._show_engine,
        ).pack(side="left", padx=px(10))
        tk.Radiobutton(
            row,
            text=t("laugh_track.ai_stem_option"),
            variable=self._engine_var,
            value="ai",
            font=(UI_FONT, 10, "bold"),
            fg=CLR.get("accent", "#0078D7"),
            command=self._show_engine,
        ).pack(side="left")

    def _build_output(self) -> None:
        box = output_box(self)
        self._out_var = tk.StringVar()
        SaveRow(box, t("common.output_file"), self._out_var, kind="media", ext=self._out_ext).pack(
            fill="x", pady=px(2)
        )
        row = tk.Frame(box)
        row.pack(fill="x", pady=px(4))
        self._export_mode = tk.StringVar(value="video")
        tk.Radiobutton(
            row, text=t("laugh_track.video_option"), variable=self._export_mode, value="video"
        ).pack(side="left", padx=px(0, 20))
        tk.Radiobutton(
            row, text=t("laugh_track.audio_option"), variable=self._export_mode, value="audio"
        ).pack(side="left")

    def _build_buttons(self) -> None:
        row = tk.Frame(self)
        row.pack(pady=px(10))
        self._btn_preview = tk.Button(
            row,
            text=t("laugh_track.preview_button"),
            bg=CLR.get("panel", "#222222"),
            fg=CLR.get("fg", "#FFFFFF"),
            width=18,
            cursor="hand2",
            command=self._preview_result,
        )
        self._btn_preview.pack(side="left", padx=px(8))
        self.btn_render = self.make_render_btn(
            row, t("laugh_track.remove_button"), self._render, width=28
        )
        self.btn_render.pack(side="left", padx=px(8))

    def _show_engine(self) -> None:
        """The chosen engine's box, in the same place (the preview is FFmpeg's only)."""
        if self._engine_var.get() == "ai":
            self._classic.box.pack_forget()
            self._ai.box.pack(fill="x", padx=px(20), pady=px(4))
            self._btn_preview.config(state="disabled")
        else:
            self._ai.box.pack_forget()
            self._classic.box.pack(fill="x", padx=px(20), pady=px(4))
            self._btn_preview.config(state="normal")

    # ── The source ───────────────────────────────────────────────────
    def _browse(self) -> None:
        p = dialogs.askopenfilename(
            filetypes=[("Media", "*.mp4 *.mkv *.mp3 *.wav *.aac"), ("All", t("ducker.item_2"))]
        )
        if p:
            self._load(p)

    def on_source_loaded(self, path: str) -> None:
        """Drag and drop / File > Open land here (the shared loader set the path)."""
        self._load(path)

    def _load(self, p: str) -> None:
        from core import ffmpeg as ff

        info = ff.try_probe(p)
        self.file_path = p
        if self._src_var.get() != p:
            self._src_var.set(p)
        self.duration = info.duration if info else 0.0
        self._channels = info.require_audio().channels if info is not None and info.audio else 2
        self._rate = (
            info.require_audio().sample_rate if info is not None and info.audio else 0
        ) or 48000
        layout = info.require_audio().channel_layout if info is not None and info.audio else ""
        self._info_lbl.config(
            text=f"{Timecode.of(self.duration):.2}   {layout or str(self._channels) + ' ch'}"
        )

    # ── Rendering ────────────────────────────────────────────────────
    def _build_af(self) -> str | None:
        """The combined audio filter for the FFmpeg engine (None: nothing ticked, or a
        setting that isn't a number - said in a message)."""
        try:
            return lt.filter_chain(self._classic.cleanup(self._channels, self._rate, self.duration))
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return None

    def _preview_result(self) -> None:
        if not self.file_path or self._engine_var.get() == "ai":
            return
        af = self._build_af()
        if not af:
            return
        cmd = lt.preview_cmd(self.file_path, af, t("laugh_track.ffmpeg_preview"))
        self.preview_proc = _proc.spawn(cmd)

    def _render(self) -> None:
        typed = self._src_var.get().strip()
        if typed and os.path.isfile(typed) and typed != self.file_path:
            self._load(typed)
        if not self.file_path or not os.path.isfile(self.file_path):
            messagebox.showwarning(t("waveform.no_file_title"), t("common.no_input"), parent=self)
            return
        ext = self._out_ext()
        out = self._out_var.get().strip() or self.suggest_output(self.file_path, "no_laughs", ext)
        out = self.confirm_output(out, [self.file_path], default_ext=ext)
        if not out:
            return
        self._out_var.set(out)
        self.btn_render.config(state="disabled")
        if self._engine_var.get() == "ffmpeg":
            self._render_ffmpeg(out)
            return

        def ai_job(progress_cb: object, cancel_fn: object, ctx: TaskContext) -> int:
            del progress_cb, cancel_fn
            return self._render_ai(out, ctx)

        def done(_tid: str, rc: int) -> None:
            self.btn_render.config(state="normal")
            self.last_task = self.task(_tid)
            self.show_result(rc, out)

        self.enqueue_render(
            "Laugh Track (AI)",
            output_path=out,
            work=ai_job,
            inputs=[self.file_path],
            hooks=Hooks(
                on_progress=lambda _t, line: self.log(self.console, line), on_complete=done
            ),
        )

    def _render_ffmpeg(self, out: str) -> None:
        af = self._build_af()
        if not af:
            self.btn_render.config(state="normal")
            return
        cmd = lt.render_cmd(self.file_path, af, out, video=self._export_mode.get() == "video")
        self.log(self.console, t("laugh_track.running_ffmpeg_engine_with_filters_af", af=af))
        self.run_ffmpeg(
            cmd,
            self.console,
            on_done=lambda rc: self.show_result(rc, out),
            btn=self.btn_render,
            duration=self.duration or None,
            output=out,
            inputs=[self.file_path],
            name="Laugh Track",
        )

    def _render_ai(self, out: str, ctx: TaskContext) -> int:
        """AI stem separation (audio-separator) inside a private job folder."""
        ai_cli = find_separator()
        if not ai_cli:
            raise RuntimeError(
                "The audio-separator program was not found - see the install notes above."
            )
        job = lt.AiSeparation(
            src=self.file_path,
            cli=ai_cli,
            model=self._ai.model.get().strip(),
            video=self._export_mode.get() == "video",
            duration=self.duration or None,
        )
        return job.run(ctx, out)

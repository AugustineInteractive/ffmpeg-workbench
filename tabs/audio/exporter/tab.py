"""Audio Converter: the page - the source and what it is, the sections
(quality.py, effects.py) in order, the output, and the export read from them
into one core.ops.audio_export.Export."""

from __future__ import annotations

import os
import tkinter as tk
from functools import partial
from tkinter import messagebox
from typing import ClassVar

from core import ffmpeg as ff
from core import tasks
from core.i18n import t
from core.ops import audio_export as ae
from core.queue_manager import Hooks
from core.scaling import px
from tabs import common
from tabs.audio.exporter.effects import EffectsPanel, MetadataPanel, SizePanel, TrimPanel
from tabs.audio.exporter.quality import FormatPanel, QualityPanel, SamplePanel
from tabs.base_tab import CLR, MONO_FONT, BaseTab
from tabs.kit import dialogs
from tabs.kit.tktyped import set_enabled
from tabs.widgets import open_folder_button, scroll_body

#: the metadata boxes' tags
_TAGS = ("title", "artist", "album", "genre", "date", "track", "comment")


class AudioExporterTab(BaseTab):
    #: the names Builder recipes saved these settings under before they moved into sections
    RECIPE_KEYS: ClassVar[dict[str, str]] = {
        "fmt.box._text": "fmt_box._text",
        "quality.mode": "br_mode_var",
        "quality.bitrate": "bitrate_var",
        "quality.vbr": "vbr_var",
        "quality.depth": "depth_var",
        "quality.comp": "comp_var",
        "sample.rate": "sr_var",
        "sample.channels": "ch_var",
        "trim.start": "trim_start",
        "trim.end": "trim_end",
        "effects.fade_in": "fade_in",
        "effects.fade_out": "fade_out",
        "effects.volume": "volume_var",
        "effects.norm._text": "norm_box._text",
        "effects.lufs": "lufs_var",
        "effects.tp": "tp_var",
        "effects.strip_silence": "strip_silence_var",
        "effects.replay_gain": "replay_gain_var",
        "limit.on": "limit_enabled",
        "limit.size": "max_size_var",
        "limit.unit._text": "size_unit._text",
        "meta.strip_meta": "strip_meta_var",
        "meta.strip_art": "strip_art_var",
        "meta.copy_meta": "copy_meta_var",
        **{f"meta.tags[{k}]": f"meta_vars[{k}]" for k in _TAGS},
    }

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.file_path = ""
        self._build_ui()

    def _build_ui(self) -> None:
        self.make_header(
            self, t("tab.audio_converter"), subtitle=t("exporter.subtitle"), icon="\U0001f4be"
        )  # floppy disk
        inner = scroll_body(self)
        sec = self.make_section(inner, title=t("exporter.section.source"))
        self.src_var = tk.StringVar()
        row = self.make_file_row(sec, t("exporter.input_file"), self.src_var, self._browse_src)
        row.pack(fill="x", pady=px(4))
        sec = self.make_section(inner, title=t("exporter.section.source_info"))
        self._info = tk.Label(
            sec,
            text=t("exporter.no_file_loaded_browse_to_open_a"),
            font=(MONO_FONT, 9),
            anchor="w",
            justify="left",
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        )
        self._info.pack(fill="x", padx=px(4), pady=px(2))
        self.fmt = FormatPanel(inner, self._format_changed)
        self.quality = QualityPanel(inner, self.fmt, self._sync_size_limit)
        self.sample = SamplePanel(inner)
        self.trim = TrimPanel(inner)
        self.effects = EffectsPanel(inner)
        self.limit = SizePanel(inner, self._sync_size_limit)
        self.meta = MetadataPanel(inner)
        self._build_output(inner)
        self.console = self.make_console_block(
            inner, height=8, bg=CLR["bg"], padx=px(20), pady=px(4, 14)
        )

    def _build_output(self, inner: tk.Misc) -> None:
        sec = self.make_section(inner, title=t("exporter.section.output"))
        self.out_var = tk.StringVar()
        row = self.make_file_row(sec, t("exporter.save_as"), self.out_var, self._browse_out)
        row.pack(fill="x", pady=px(4))
        open_folder_button(row, self.out_var.get).pack(side="left", padx=px(6, 0))
        # (an existing file: Settings' overwrite policy decides, as for every tool)
        opts = tk.Frame(sec, bg=CLR["bg"])
        opts.pack(fill="x", pady=px(2))
        self.open_folder_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            opts,
            text=t("exporter.open_folder"),
            variable=self.open_folder_var,
            bg=CLR["bg"],
            fg=CLR["fg"],
            selectcolor=CLR["input_bg"],
            activebackground=CLR["bg"],
        ).pack(side="left", padx=px(8))
        btn_row = tk.Frame(inner, bg=CLR["bg"])
        btn_row.pack(fill="x", pady=px(12, 6))
        self.btn_render = self.make_render_btn(
            btn_row, t("exporter.export_btn"), self._export, width=30
        )
        self.btn_render.pack(pady=px(4))

    def _format_changed(self) -> None:
        self.fmt.show_note()
        self.quality.toggle()

    def _sync_size_limit(self) -> None:
        """A size limit is only for lossy formats, and it decides the bitrate
        itself: what doesn't apply is greyed out."""
        limit = getattr(self, "limit", None)
        if limit is None:  # the Size section isn't built yet
            return
        fd = self.fmt.spec()
        set_enabled(fd.lossy, limit.row)
        by_size = fd.lossy and limit.on.get()
        q = self.quality
        set_enabled(not by_size, q.rb_cbr, q.cbr_row, q.vbr_row)
        set_enabled(not by_size and fd.vbr_flag is not None, q.rb_vbr)

    # ── The source ───────────────────────────────────────────────────
    def _browse_src(self) -> None:
        p = dialogs.askopenfilename(
            title=t("exporter.open_audio_video_file"),
            filetypes=[
                (
                    "Audio files",
                    "*.mp3 *.wav *.flac *.aac *.m4a *.ogg *.opus "
                    "*.wma *.aiff *.ac3 *.alac *.ape *.wv",
                ),
                ("Video files", "*.mp4 *.mkv *.mov *.avi *.webm *.wmv *.flv *.ts"),
                ("All files", "*.*"),
            ],
        )
        if p:
            self.file_path = p
            self.src_var.set(p)
            self._probe_source(p)

    def _browse_out(self) -> None:
        ext = self.fmt.spec().ext
        p = dialogs.asksaveasfilename(
            title=t("exporter.save_audio_as"),
            defaultextension=ext,
            filetypes=[(ae.FORMATS[self.fmt.value], f"*{ext}"), ("All files", "*.*")],
        )
        if p:
            self.out_var.set(p)

    def _probe_source(self, path: str) -> None:
        """Read the source in the background and show what it is."""
        tasks.submit(partial(self._probe_work, path))

    def _show_info(self, text: str, colour: str) -> None:
        self.after(0, lambda: self._info.config(text=text, fg=colour))

    def _probe_work(self, path: str) -> None:
        info = ff.try_probe(path)
        if info is None:
            self._show_info(t("exporter.could_not_read_file_info"), CLR["red"])
            return
        if not info.audio_streams:
            self._show_info(t("exporter.no_audio_stream_found_in_file"), CLR["red"])
            return
        a = info.audio_streams[0]
        bits = a.bits_per_raw_sample or a.raw.get("bits_per_sample", 0)
        ch = f"{a.channels}ch" + (f" ({a.channel_layout})" if a.channel_layout else "")
        text = (
            f"  Codec: {a.codec_long or a.codec or '?'}  |  {a.sample_rate or '?'} Hz  |  {ch}"
            + (f"  |  Depth: {bits}-bit" if bits else "")
            + f"\n  Duration: {ff.format_time(info.duration)}  |  "
            f"Bitrate: {info.bit_rate // 1000}k  |  Size: {info.size / (1024 * 1024):.2f} MB"
        )
        # fill empty metadata fields from the source's tags
        self.meta.fill_blanks({**info.tags, **a.tags}, lambda fn: self.after(0, fn))
        self._show_info(text, CLR["accent"])
        name = os.path.basename(path)
        self.after(
            0, lambda: self.log_tagged(self.console, t("exporter.loaded_path", path=name), "info")
        )

    # ── The export ───────────────────────────────────────────────────
    def _settings(self) -> ae.Export:
        """Every section read and checked (UI thread).  ValueError with a readable message."""
        fd = self.fmt.spec()
        start, end = self.trim.span()
        size_bytes = vbr = bitrate = None
        if fd.lossy:
            if self.limit.on.get():
                size_bytes = self.limit.size_bytes()
            else:
                vbr, bitrate = self.quality.rate()
        fx = self.effects
        volume = ae.number(fx.volume.get(), t("exporter.volume"), -60, 40)
        fade_in = ae.number(fx.fade_in.get(), t("pip.fade_in"), 0, 600)
        fade_out = ae.number(fx.fade_out.get(), t("exporter.fade_out_2"), 0, 600)
        speed = ae.number(fx.speed.get().strip() or "1", t("exporter.speed"), 0.25, 4)
        lufs, tp = fx.levels()
        return ae.Export(
            fmt=self.fmt.value,
            start=start,
            end=end,
            volume=volume,
            fade_in=fade_in,
            fade_out=fade_out,
            norm=fx.norm.value,
            lufs=lufs,
            tp=tp,
            strip_silence=fx.strip_silence.get(),
            replay_gain=fx.replay_gain.get(),
            strip_meta=self.meta.strip_meta.get() or not self.meta.copy_meta.get(),
            strip_art=self.meta.strip_art.get(),
            tags=self.meta.written(),
            sample_rate=self.sample.sample_rate(),
            channels=self.sample.layout(),
            size_bytes=size_bytes,
            vbr=vbr,
            bitrate=bitrate,
            depth=self.quality.depth_value(),
            compression=self.quality.compression(),
            speed=speed,
        )

    def _export(self) -> None:
        typed = self.src_var.get().strip()
        if typed and os.path.isfile(typed):
            self.file_path = typed
        src = self.file_path
        info = ff.try_probe(src) if src else None
        if info is None or not info.has_audio:
            messagebox.showwarning(
                t("exporter.no_input"),
                t("exporter.no_input") if not src else f"No audio found in:\n{src}",
                parent=self,
            )
            return
        try:
            cfg = self._settings()
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        ext = ae.FORMAT_DEFS[cfg.fmt].ext
        out = self.out_var.get().strip() or self.suggest_output(src, "export", ext)
        if os.path.splitext(out)[1].lower() != ext:
            out = os.path.splitext(out)[0] + ext
        out = self.confirm_output(out, [src], default_ext=ext)
        if not out:
            return
        self.out_var.set(out)
        self._queue(src, info, cfg, out)

    def _queue(self, src: str, info: ff.MediaInfo, cfg: ae.Export, out: str) -> None:
        ext = ae.FORMAT_DEFS[cfg.fmt].ext
        end = min(cfg.end, info.duration) if cfg.end is not None and info.duration else cfg.end
        length = max(0.01, (end if end is not None else info.duration) - cfg.start)
        cover = None
        if not cfg.strip_art and ext in ae.COVER_ART_EXTS:
            cover = next(
                (s.index for s in info.streams if s.type == "video" and s.attached_pic), None
            )
        try:
            ae.codec_args(cfg, cfg.played(length))
        except ValueError as exc:
            messagebox.showwarning(t("common.warning"), str(exc), parent=self)
            return
        rate = int(cfg.sample_rate or info.require_audio().sample_rate or 48000)
        job = ae.ExportJob(src=src, export=cfg, end=end, length=length, cover=cover, rate=rate)

        def opened(_tid: str, rc: int) -> None:
            if rc == 0 and self.open_folder_var.get():
                self.reveal(out)

        self.log_tagged(
            self.console,
            t("exporter.exporting_src_fmt", src=os.path.basename(src), fmt=cfg.fmt),
            "info",
        )
        common.queue_job(
            self,
            common.Job(
                name="Audio Converter",
                out=out,
                work=partial(job.run, out=out),
                duration=cfg.played(length),
                inputs=[src],
            ),
            btn=self.btn_render,
            console=self.console,
            hooks=Hooks(on_complete=opened),
        )

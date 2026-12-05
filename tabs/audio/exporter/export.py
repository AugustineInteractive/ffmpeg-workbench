"""Audio Converter: reading the source, showing the controls that fit the format,
gathering the settings and exporting."""

from __future__ import annotations

import os
import tkinter as tk
from functools import partial
from tkinter import messagebox

from core import ffmpeg as ff
from core import tasks
from core.i18n import t
from core.ops import audio_export as ae
from core.queue_manager import Hooks
from core.scaling import px
from tabs import common
from tabs.audio.exporter.shared import CHANNEL_LAYOUTS, SAMPLE_RATES, SizeUnit
from tabs.audio.exporter.state import ExporterState
from tabs.base_tab import CLR
from tabs.kit import dialogs
from tabs.kit.tktyped import set_enabled


class ExportPart(ExporterState):
    """Audio Converter: reading the source, showing the controls that fit the format,"""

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
        fmt_def = ae.FORMAT_DEFS[self.fmt_box.value]
        ext = fmt_def.ext
        p = dialogs.asksaveasfilename(
            title=t("exporter.save_audio_as"),
            defaultextension=ext,
            filetypes=[(ae.FORMATS[self.fmt_box.value], f"*{ext}"), ("All files", "*.*")],
        )
        if p:
            self.out_var.set(p)

    def _probe_source(self, path: str) -> None:
        """Read the source in the background and show what it is."""

        def _do() -> None:
            info = ff.try_probe(path)
            if info is None:
                self.after(
                    0,
                    lambda: self._info_lbl.config(
                        text=t("exporter.could_not_read_file_info"), fg=CLR["red"]
                    ),
                )
                return
            if not info.audio_streams:
                self.after(
                    0,
                    lambda: self._info_lbl.config(
                        text=t("exporter.no_audio_stream_found_in_file"), fg=CLR["red"]
                    ),
                )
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
            tags = {**info.tags, **a.tags}
            for key, var in self.meta_vars.items():
                val = tags.get(key, tags.get(key.upper(), ""))
                if val and not var.get():
                    self.after(0, partial(var.set, str(val)))
            self.after(0, lambda: self._info_lbl.config(text=text, fg=CLR["accent"]))
            self.after(
                0,
                lambda: self.log_tagged(
                    self.console, t("exporter.loaded_path", path=os.path.basename(path)), "info"
                ),
            )

        tasks.submit(_do)

    def _on_format_change(self, *_: object) -> None:
        """Reconfigure quality section when format changes."""
        fmt = self.fmt_box.value
        fd = ae.FORMAT_DEFS[fmt]

        # Update format note
        if fd.lossy:
            self._fmt_note.config(text=t("exporter.lossy_note"))
        else:
            self._fmt_note.config(
                text=t("exporter.lossless_uncompressed")
                if fmt in (ae.AudioFormat.WAV, ae.AudioFormat.AIFF)
                else t("exporter.lossless_compressed")
            )

        self._toggle_br_mode()

    def _toggle_br_mode(self) -> None:
        """Show/hide quality controls based on format + mode."""
        fmt = self.fmt_box.value
        fd = ae.FORMAT_DEFS[fmt]

        # Hide everything first
        self._cbr_row.pack_forget()
        self._vbr_row.pack_forget()
        self._depth_row.pack_forget()
        self._comp_row.pack_forget()

        if fd.lossy:
            self._show_lossy_controls(fd)
        else:
            self._show_lossless_controls(fmt, fd)
        self._sync_size_limit()

    def _sync_size_limit(self) -> None:
        """A size limit is only for lossy formats, and it decides the bitrate
        itself: what doesn't apply is greyed out."""
        if not hasattr(self, "_size_row"):  # the Size section isn't built yet
            return
        fd = ae.FORMAT_DEFS[self.fmt_box.value]
        set_enabled(fd.lossy, self._size_row)
        by_size = fd.lossy and self.limit_enabled.get()
        set_enabled(not by_size, self._rb_cbr, self._cbr_row, self._vbr_row)
        set_enabled(not by_size and fd.vbr_flag is not None, self._rb_vbr)

    def _show_lossy_controls(self, fd: ae.FormatDef) -> None:
        """CBR/VBR choice, and the bitrate list or the VBR quality scale."""
        self._rb_cbr.pack(side="left", padx=px(12, 4))
        self._rb_vbr.pack(side="left", padx=px(4))

        # Update bitrate list
        self._br_cb.config(values=fd.bitrates)
        self.bitrate_var.set(fd.default_br)

        has_vbr = fd.vbr_flag is not None

        if not has_vbr:
            self.br_mode_var.set("CBR")
        self._rb_vbr.config(state="normal" if has_vbr else "disabled")

        if self.br_mode_var.get() == "CBR" or not has_vbr:
            self._cbr_row.pack(fill="x", pady=px(4))
        else:
            self._vbr_row.pack(fill="x", pady=px(4))
            vr = fd.vbr_range
            self._vbr_scale.config(from_=vr[0], to=vr[1])
            self.vbr_var.set(fd.vbr_default)
            self._vbr_hint.config(
                text=f"{vr[0]} = {'best' if fd.ext != '.ogg' else 'worst'}, "
                f"{vr[1]} = {'smallest' if fd.ext != '.ogg' else 'best'}"
            )

    def _show_lossless_controls(self, fmt: ae.AudioFormat, fd: ae.FormatDef) -> None:
        """Bit depth, and FLAC's compression level."""
        self._rb_cbr.pack_forget()
        self._rb_vbr.pack_forget()

        depths = fd.bit_depths
        if depths:
            self._depth_row.pack(fill="x", pady=px(4))
            self._depth_cb.config(values=list(depths.keys()))
            self.depth_var.set(fd.default_depth)

        # FLAC compression
        if fmt is ae.AudioFormat.FLAC:
            self._comp_row.pack(fill="x", pady=px(4))
            cr = fd.compression_range
            self._comp_scale.config(from_=cr[0], to=cr[1])
            self.comp_var.set(fd.compression_default)

    def _settings(self) -> ae.Export:
        """Validate the form (UI thread).  Raises ValueError with a readable message."""
        fmt = self.fmt_box.value
        fd = ae.FORMAT_DEFS[fmt]
        ss, to = self.trim_start.get().strip(), self.trim_end.get().strip()
        start = ff.parse_time(ss) if ss else 0.0
        end = ff.parse_time(to) if to else None
        if end is not None and end <= start:
            raise ValueError("The end time must be after the start time.")

        def num(var: tk.StringVar, label: str, lo: float, hi: float) -> float:
            v = var.get().strip() or "0"
            try:
                x = float(v.replace("dB", "").replace("db", ""))
            except ValueError:
                raise ValueError(f"{label} must be a number.") from None
            if not lo <= x <= hi:
                raise ValueError(f"{label} must be between {lo:g} and {hi:g}.")
            return x

        size_bytes: float | None = None
        vbr: str | None = None
        bitrate: str | None = None
        if fd.lossy:
            if self.limit_enabled.get():
                unit = 1024 * 1024 if self.size_unit.value is SizeUnit.MB else 1024
                size_bytes = num(self.max_size_var, t("exporter.maximum_size"), 0.001, 1e6) * unit
            elif self.br_mode_var.get() == "VBR" and fd.vbr_flag:
                vbr = str(self.vbr_var.get())
            else:
                bitrate = self.bitrate_var.get()
        norm = self.norm_box.value
        return ae.Export(
            fmt=fmt,
            start=start,
            end=end,
            volume=num(self.volume_var, t("exporter.volume"), -60, 40),
            fade_in=num(self.fade_in, t("pip.fade_in"), 0, 600),
            fade_out=num(self.fade_out, t("exporter.fade_out_2"), 0, 600),
            norm=norm,
            lufs=num(self.lufs_var, t("exporter.target_loudness"), -70, -5)
            if norm is ae.Normalise.LOUDNESS
            else -16.0,
            tp=(
                num(self.tp_var, t("exporter.true_peak_2"), -9, 0)
                if norm is ae.Normalise.LOUDNESS
                else num(self.tp_var, t("exporter.peak_level"), -20, 0)
                if norm is ae.Normalise.PEAK
                else -1.0
            ),
            strip_silence=self.strip_silence_var.get(),
            replay_gain=self.replay_gain_var.get(),
            strip_meta=self.strip_meta_var.get() or not self.copy_meta_var.get(),
            strip_art=self.strip_art_var.get(),
            tags={k: v.get().strip() for k, v in self.meta_vars.items() if v.get().strip()},
            sample_rate=SAMPLE_RATES.get(self.sr_var.get(), ""),
            channels=CHANNEL_LAYOUTS.get(self.ch_var.get()) or "",
            size_bytes=size_bytes,
            vbr=vbr,
            bitrate=bitrate,
            depth="" if fd.lossy else fd.bit_depths.get(self.depth_var.get(), ""),
            compression=str(self.comp_var.get()) if fmt is ae.AudioFormat.FLAC else "5",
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
        end = min(cfg.end, info.duration) if cfg.end is not None and info.duration else cfg.end
        length = max(0.01, (end if end is not None else info.duration) - cfg.start)
        cover = None
        if not cfg.strip_art and ext in ae.COVER_ART_EXTS:
            cover = next(
                (s.index for s in info.streams if s.type == "video" and s.attached_pic), None
            )
        try:
            ae.codec_args(cfg, length)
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
                duration=length,
                inputs=[src],
            ),
            btn=self.btn_render,
            console=self.console,
            hooks=Hooks(on_complete=opened),
        )

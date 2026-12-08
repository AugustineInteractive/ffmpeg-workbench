"""gui/pages/audio/exporter/page.py - Audio Converter

Open any audio (or video with sound) and save it again with full control: the
format (MP3, AAC/M4A, WAV, FLAC, Ogg Vorbis, Opus, WMA, AIFF, ALAC, AC-3), the
bitrate or quality (CBR, VBR, lossless), sample rate, bit depth and channels,
loudness or peak normalising, trim, fades, speed, metadata, a size to aim at
and ReplayGain tags.
"""

from __future__ import annotations

import os
from functools import partial
from typing import ClassVar, cast

from core import ffmpeg as ff
from core import tasks
from core.i18n import t
from core.ops import audio_export as ae
from core.queue_manager import Hooks
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.note import Note
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.var import BooleanVar, StringVar
from gui.pages.audio.exporter.panels import (
    EffectsPanel,
    FormatPanel,
    MetadataPanel,
    QualityPanel,
    SamplePanel,
    SizePanel,
    TrimPanel,
)
from gui.pages.audio.exporter.view import ExportView

#: the metadata boxes' tags
_TAGS = ("title", "artist", "album", "genre", "date", "track", "comment")


class AudioExporterPage(Page):
    TOOL = ToolId.AUDIO_CONVERTER
    #: the names 1.4 saved these settings under (the sections keep them now)
    RECIPE_KEYS: ClassVar[dict[str, str]] = {
        "src_row.var": "src_var",
        "out_row.var": "out_var",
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

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.file_path = ""
        self.src_var = StringVar()
        self.src_row = FileBox(self.src_var, kind="media", on_change=self._source_chosen)
        self.info_note = Note(t("exporter.no_file_loaded_browse_to_open_a"))
        self.fmt = FormatPanel()
        self.quality = QualityPanel(self.fmt)
        self.sample = SamplePanel()
        self.trim = TrimPanel()
        self.effects = EffectsPanel()
        self.limit = SizePanel()
        self.meta = MetadataPanel()
        self.view = ExportView(
            self.fmt, self.quality, (self.sample, self.trim, self.effects, self.limit, self.meta)
        )
        cast("StringVar", self.fmt.box.text).trace_add("write", lambda *_: self._format_changed())
        self.quality.mode.trace_add("write", lambda *_: self._format_changed())
        self.out_var = StringVar()
        self.out_row = SaveBox(self.out_var, kind="audio", ext=".mp3")
        self.open_folder_var = BooleanVar(False)
        self.main_action = self._export

    def _format_changed(self) -> None:
        self.quality.toggle()
        self.view.changed.emit()

    # ── the source ──────────────────────────────────────────────────────────
    def _source_chosen(self, path: str) -> None:
        if path == self.file_path and self.info_note.tone:
            return  # (told twice: dropped, then the pause after typing)
        self.file_path = path
        tasks.submit(partial(self._probe_work, path), name="ConverterProbe")

    def _probe_work(self, path: str) -> None:
        """Read the source and show what it is (worker thread)."""
        info = ff.try_probe(path)
        if info is None:
            self.info_note.set(t("exporter.could_not_read_file_info"), "bad")
            return
        if not info.audio_streams:
            self.info_note.set(t("exporter.no_audio_stream_found_in_file"), "bad")
            return
        a = info.audio_streams[0]
        bits = a.bits_per_raw_sample or a.raw.get("bits_per_sample", 0)
        ch = f"{a.channels}ch" + (f" ({a.channel_layout})" if a.channel_layout else "")
        text = (
            f"Codec: {a.codec_long or a.codec or '?'}  |  {a.sample_rate or '?'} Hz  |  {ch}"
            + (f"  |  Depth: {bits}-bit" if bits else "")
            + f"\nDuration: {ff.format_time(info.duration)}  |  "
            f"Bitrate: {info.bit_rate // 1000}k  |  Size: {info.size / (1024 * 1024):.2f} MB"
        )
        self.meta.fill_blanks({**info.tags, **a.tags})  # empty tag boxes from the source's
        self.info_note.set(text, "ok")
        self.log_line(t("exporter.loaded_path", path=os.path.basename(path)), "info")

    # ── the export ──────────────────────────────────────────────────────────
    def _settings(self) -> ae.Export:
        """Every section read and checked.  ValueError with a readable message."""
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
            dialogs.showwarning(
                t("exporter.no_input"),
                t("exporter.no_input") if not src else f"No audio found in:\n{src}",
            )
            return
        try:
            cfg = self._settings()
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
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
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        rate = int(cfg.sample_rate or info.require_audio().sample_rate or 48000)
        job = ae.ExportJob(src=src, export=cfg, end=end, length=length, cover=cover, rate=rate)

        def opened(_tid: str, rc: int) -> None:
            if rc == 0 and self.open_folder_var.get():
                self.reveal(out)

        self.log_line(
            t("exporter.exporting_src_fmt", src=os.path.basename(src), fmt=cfg.fmt), "info"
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
            hooks=Hooks(on_complete=opened),
        )

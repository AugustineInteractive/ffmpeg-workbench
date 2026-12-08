"""gui/pages/audio/extractor.py - Audio Extractor

Pull the soundtrack out of a video: as-is (no re-encoding - the original codec
in a matching file type), or converted to MP3, AAC, FLAC, WAV, Opus or Ogg
Vorbis.  Choose the track - or every track at once, one file each - optionally
trim and normalise loudness (two-pass EBU R128).  5.1 / 7.1 sound that is
converted is kept, or mixed down to stereo (dialogue kept clear, or Pro Logic
II); MP3 always gets the clear-dialogue stereo mix.
"""

from __future__ import annotations

import os

from PySide6.QtCore import Property

from core import ffmpeg as ff
from core.i18n import Labels, t
from core.ops import extractor as xo
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.note import ChoiceList
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.sound_options import SoundOptions
from gui.kit.time_fields import Span
from gui.kit.var import BooleanVar, StringVar

#: how xo.FORMATS is shown (in the current language)
FORMAT_LABELS = Labels("extractor.formats", {k: v.label for k, v in xo.FORMATS.items()})


class AudioExtractorPage(Page):
    TOOL = ToolId.AUDIO_EXTRACTOR

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.src_var = StringVar()
        self._info: ff.MediaInfo | None = None
        self.src_row = FileBox(self.src_var, kind="media", on_change=self._source_changed)
        self.fmt_var = StringVar(FORMAT_LABELS["copy"])
        self.fmt_var.trace_add("write", lambda *_: self._suggest_name(force=True))
        self.track_var = StringVar()
        self.tracks = ChoiceList()
        self.part = Span(start="", source=lambda: self.src_row.path)
        self.norm_var = BooleanVar(False)
        self.sound = SoundOptions(passthrough=False)  # "Original" passes it through
        self.out_row = SaveBox(kind="audio", ext=".m4a")
        self.main_action = self._render

    def _g_formats(self) -> list[str]:
        return list(FORMAT_LABELS.values())

    formatChoices = Property("QVariantList", _g_formats, constant=True)  # type: ignore[assignment]

    def _key(self) -> str:
        return FORMAT_LABELS.code_of(self.fmt_var.get(), "copy")

    def _all_tracks(self) -> bool:
        """True when "every track" is chosen."""
        return self.track_var.get() == t("extractor.every_track")

    def _stream(self) -> int:
        chosen = self.track_var.get()
        return max(0, self.tracks.index(chosen)) if not self._all_tracks() else 0

    def _ext(self, stream: int | None = None) -> str:
        streams = self._info.audio_streams if self._info else ()
        n = self._stream() if stream is None else stream
        codec = streams[n].codec if n < len(streams) else ""
        return xo.extension(self._key(), self.norm_var.get(), codec)

    def _suggest_name(self, force: bool = False) -> None:
        src = self.src_row.path
        if src and (force or not self.out_row.path):
            self.out_row.set(self.suggest_output(src, "audio", self._ext()))

    def _source_changed(self, path: str) -> None:
        self._info = ff.try_probe(path)
        tracks = (
            [
                f"Track {i + 1}: {a.codec}, {a.channels} ch"
                + (f" [{a.language}]" if a.language else "")
                + (f" {a.title}" if a.title else "")
                for i, a in enumerate(self._info.audio_streams)
            ]
            if self._info
            else []
        )
        every = [t("extractor.every_track")] if len(tracks) > 1 else []
        self.sound.show_source(self._info)
        self.tracks.set([*tracks, *every] or ["(no audio)"])
        self.track_var.set(tracks[0] if tracks else "(no audio)")
        self._suggest_name(force=True)

    def _render(self) -> None:
        src = self.src_row.path
        info = common.check_source(self, src, need_video=False)
        if info is None:
            return
        if not info.has_audio:
            dialogs.showwarning(t("common.warning"), t("extractor.this_file_has_no_audio_track"))
            return
        self._info = info
        try:
            start, end = self.part.span()
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        if self._all_tracks():
            self._render_all(src, info, start, end)
            return
        out = self.out_row.path or self.suggest_output(src, "audio", self._ext())
        if os.path.splitext(out)[1].lower() != self._ext():
            out = os.path.splitext(out)[0] + self._ext()
        out = self.confirm_output(out, [src], default_ext=self._ext())
        if not out:
            return
        self.out_row.set(out)
        job = self._job(src, info, self._stream(), (start, end))
        dur = job.seconds
        if not self.norm_var.get():
            self.run_ffmpeg(
                job.command(out),
                on_done=lambda rc: self.show_result(rc, out),
                duration=dur,
                output=out,
                inputs=[src],
                name="Audio Extractor",
            )
            return
        common.queue_job(
            self,
            common.Job(name="Audio Extractor", out=out, work=job.run, duration=dur, inputs=[src]),
        )

    def _job(
        self, src: str, info: ff.MediaInfo, stream: int, span: tuple[float, float | None]
    ) -> xo.ExtractJob:
        """Extracting track *stream* of *src* (start..end) in the chosen format."""
        key, norm = self._key(), self.norm_var.get()
        start, end = span
        return xo.ExtractJob(
            src=src,
            stream=stream,
            start=start,
            end=end,
            encode=xo.FORMATS[key].args if key != "copy" or not norm else None,
            normalise=norm,
            sample_rate=info.audio_streams[stream].sample_rate or 48000,
            seconds=(end if end is not None else info.duration) - start,
            mix=xo.sound_filter(info.audio_streams[stream], key, self.sound.choice()),
        )

    def _render_all(self, src: str, info: ff.MediaInfo, start: float, end: float | None) -> None:
        """Every track at once, each to its own file named after the output."""
        n = len(info.audio_streams)
        out = self.out_row.path or self.suggest_output(src, "audio", self._ext(0))
        jobs: list[tuple[xo.ExtractJob, str]] = []
        for stream, path in enumerate(xo.track_paths(out, [self._ext(i) for i in range(n)])):
            final = self.confirm_output(path, [src], default_ext=os.path.splitext(path)[1])
            if not final:
                return
            jobs.append((self._job(src, info, stream, (start, end)), final))
        job = common.Job(
            name="Audio Extractor",
            out=jobs[0][1],
            work=xo.ExtractAll(jobs).run,
            duration=sum(j.seconds for j, _p in jobs),
            inputs=[src],
        )
        common.queue_job(self, job)

"""
core/ops/extractor.py - command builders for gui/pages/audio/extractor.py (also used by core/cli/).

Pure functions: values in, FFmpeg arguments out - no widgets, no window.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from dataclasses import dataclass
from typing import NamedTuple

from core import audio_keep
from core import ffmpeg as ff
from core import loudness as ln
from core.audio_keep import Surround
from core.ops.shared import audio_encoder_args
from core.queue_manager import TaskContext


class Format(NamedTuple):
    """One row of FORMATS: how it's named, extension (None: the source's), FFmpeg arguments."""

    label: str
    ext: str | None
    args: list[str]


FORMATS: dict[str, Format] = {  # id: (label, extension or None = from codec, encoder args)
    "copy": Format("Original (no re-encoding)", None, ["-c:a", "copy"]),
    "mp3": Format("MP3 (VBR, very high quality)", ".mp3", ["-c:a", "libmp3lame", "-q:a", "0"]),
    "aac": Format("AAC in .m4a (256 kbps)", ".m4a", ["-c:a", "aac", "-b:a", "256k"]),
    "flac": Format("FLAC (lossless)", ".flac", ["-c:a", "flac", "-compression_level", "8"]),
    "wav": Format("WAV (uncompressed)", ".wav", ["-c:a", "pcm_s24le"]),
    "opus": Format("Opus (160 kbps)", ".opus", ["-c:a", "libopus", "-b:a", "160k"]),
    "ogg": Format("Ogg Vorbis (quality 6)", ".ogg", ["-c:a", "libvorbis", "-q:a", "6"]),
}
COPY_EXT = {
    "aac": ".m4a",
    "mp3": ".mp3",
    "opus": ".opus",
    "vorbis": ".ogg",
    "flac": ".flac",
    "alac": ".m4a",
    "ac3": ".ac3",
    "eac3": ".eac3",
    "dts": ".mka",
    "truehd": ".mka",
    "mp2": ".mp2",
}


#: the codec (encoders' audio key) of each format that is encoded
_CODEC = {
    "mp3": "mp3",
    "aac": "aac",
    "flac": "flac",
    "wav": "pcm24",
    "opus": "opus",
    "ogg": "vorbis",
}


def sound_filter(stream: ff.Stream, key: str, surround: Surround) -> str:
    """What sound track *stream* goes through as format *key*: mixed down to stereo as
    *surround* says, or fitted into what the format holds (MP3: stereo, mixed with
    the dialogue kept clear) - core.audio_keep.  "" for none, and when it is copied."""
    if key not in _CODEC:
        return ""
    container = (FORMATS[key].ext or ".m4a").lstrip(".")
    return audio_keep.plan(stream, _CODEC[key], container, surround=surround).filters


def copy_extension(codec: str) -> str:
    if codec.startswith("pcm_"):
        return ".wav"
    return COPY_EXT.get(codec, ".mka")


def extension(key: str, normalise: bool, codec: str) -> str:
    """The file type for format *key* of a track in *codec*: the codec's own when
    it is copied (not normalised), else the format's."""
    if key == "copy" and not normalise:
        return copy_extension(codec) if codec else ".mka"
    return FORMATS[key].ext or ".m4a"


def track_paths(out: str, extensions: Sequence[str]) -> list[str]:
    """One file per track, named after *out*: ``name_track1.m4a``, ``name_track2.ac3``..."""
    base = os.path.splitext(out)[0]
    return [f"{base}_track{i}{ext}" for i, ext in enumerate(extensions, start=1)]


@dataclass(frozen=True, slots=True, kw_only=True)
class ExtractJob:
    """Sound track *stream* of *src* (start..end) encoded with *encode* (None:
    chosen from the output's type), loudness-normalised (two passes) when asked."""

    src: str
    stream: int
    start: float
    end: float | None
    encode: Sequence[str] | None
    normalise: bool
    sample_rate: int
    seconds: float  # of the result
    mix: str = ""  # a mix-down first (sound_filter)

    def command(self, out: str, af: str | None = None) -> list[str]:
        cmd = [ff.ffmpeg_path(), "-y"]
        cmd += ["-ss", ff.ts(self.start)] if self.start else []
        cmd += ["-to", ff.ts(self.end)] if self.end is not None else []
        cmd += ["-i", self.src, "-map", f"0:a:{self.stream}", "-vn", "-sn", "-dn"]
        chain = ",".join(x for x in (self.mix, af) if x)
        cmd += ["-af", chain] if chain else []
        return [*cmd, *(self.encode if self.encode is not None else audio_encoder_args(out)), out]

    def run(self, _p: object, _c: object, ctx: TaskContext) -> int:
        self.write(ctx, ctx.output())
        return 0

    def write(self, ctx: TaskContext, out: str, start: float = 0.0, end: float = 1.0) -> None:
        """Write *out* inside a queue job, its progress shown as *start*..*end*."""
        if not self.normalise:
            ctx.span(start, end).run(self.command(out), duration=self.seconds)
            return
        mid = start + (end - start) * 0.4
        m = ln.measure(
            self.src, -16, -1.5, 11, stream=self.stream, ctx=ctx.span(start, mid), before=self.mix
        )
        af = ln.normalise_filter(-16, -1.5, 11, m, self.sample_rate)
        ctx.span(mid, end).run(self.command(out, af), duration=self.seconds)


@dataclass(frozen=True, slots=True)
class ExtractAll:
    """Several tracks in one queue job, each (an :class:`ExtractJob`) to its own path."""

    jobs: Sequence[tuple[ExtractJob, str]]

    def run(self, _p: object, _c: object, ctx: TaskContext) -> int:
        n = len(self.jobs)
        for i, (job, path) in enumerate(self.jobs):
            ctx.log(os.path.basename(path))
            job.write(ctx, ctx.output(path), i / n, (i + 1) / n)
        return 0

"""
core/ops/codec.py - the Codec Cruncher (tabs/transcoder/codec.py): re-encode (or
copy) the picture, convert or copy every sound and subtitle track that fits the
container, tone-map HDR for 8-bit outputs; metadata and chapters kept.

A test encode of a few seconds from the middle (:func:`sample_window`,
:func:`run_sample`) tells, before the real one, how big the result will be and
how long it will take.
"""

from __future__ import annotations

import contextlib
import os
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, NamedTuple

from core import encoders as enc
from core import ffmpeg as ff
from core import filters as fl
from core.i18n import t

if TYPE_CHECKING:
    from core.queue_manager import TaskContext

#: how long the test encode is
SAMPLE_SECONDS = 10.0

DEFAULT_CONTAINER = {
    "h264": "mp4",
    "hevc": "mp4",
    "av1": "mp4",
    "vp9": "webm",
    "prores": "mov",
    "dnxhr": "mov",
    "ffv1": "mkv",
}


class AudioChoice(NamedTuple):
    """One row of AUDIO: how it's named, the encoder, its bit rate (None: the encoder's own)."""

    label: str
    codec: str
    bitrate: str | None


AUDIO: dict[str, AudioChoice] = {  # key: (label, codec, bitrate)
    "aac256": AudioChoice("AAC 256 kb/s", "aac", "256k"),
    "aac192": AudioChoice("AAC 192 kb/s", "aac", "192k"),
    "opus": AudioChoice("Opus 160 kb/s", "opus", "160k"),
    "mp3": AudioChoice("MP3 320 kb/s", "mp3", "320k"),
    "flac": AudioChoice("FLAC (lossless)", "flac", None),
    "pcm24": AudioChoice("PCM 24-bit (editing)", "pcm24", None),
    "copy": AudioChoice("Copy (no change)", "copy", None),
    "none": AudioChoice(t("codec.remove_audio"), "", None),
}


def container_for(codec: str, choice: str) -> str:
    if choice != "auto" and enc.video_ok_for(choice, codec):
        return choice
    return DEFAULT_CONTAINER.get(codec, "mkv")


def audio_args(
    info: ff.MediaInfo, key: str, container: str, keep_all: bool
) -> tuple[list[str], list[str]]:
    """(args, notes) for the audio tracks."""
    label, codec, rate = AUDIO[key]
    audios = [s for s in info.streams if s.type == "audio"]
    if not audios or not codec:
        return ["-an"], []
    notes: list[str] = []
    tracks = audios if keep_all else audios[:1]
    args: list[str] = []
    for n, a in enumerate(tracks):
        args += ["-map", f"0:{a.index}"]
        want = codec
        if want == "copy":
            probe_key = enc.audio_key_from_probe(a.codec)
            if probe_key and enc.audio_ok_for(container, probe_key):
                args += [f"-c:a:{n}", "copy"]
                continue
            want = enc.default_audio_for(container)
            notes.append(
                f"Audio track {n + 1} ({a.codec}) can't be copied into {container.upper()} - "
                f"converted to {want}."
            )
        elif not enc.audio_ok_for(container, want):
            notes.append(
                f"{label} doesn't fit {container.upper()} - using {enc.default_audio_for(container)}."
            )
            want = enc.default_audio_for(container)
        spec = enc.audio(want, rate, container=container)
        args += [f"{x}:{n}" if x in ("-c:a", "-b:a", "-q:a") else x for x in spec]
    return args, notes


def video_args(
    info: ff.MediaInfo, venc: enc.VideoEncode | None, container: str
) -> tuple[list[str], list[str], list[str]]:
    """(before the input, video arguments, notes): copied when *venc* is None."""
    v = info.require_video()
    if venc is None:
        tag = ["-tag:v", "hvc1"] if v.codec == "hevc" and container in ("mp4", "mov") else []
        return [], ["-map", "0:v:0", "-c:v", "copy", *tag], []
    chain: list[str] = []
    notes: list[str] = []
    ten_bit = venc.pix_fmt.endswith(("10le", "p010le", "p010")) or venc.encoder in (
        "prores_ks",
        "dnxhd",
        "ffv1",
    )
    if v.is_hdr and not ten_bit:
        chain.append(fl.hdr_to_sdr_chain(out_fmt=venc.pix_fmt or "yuv420p"))
        notes.append(
            "HDR source tone-mapped to SDR for this 8-bit output (tick 10-bit to keep HDR)."
        )
    return (
        list(venc.pre_input),
        ["-map", "0:v:0", *venc.vf_args(",".join(chain) or None), *venc.args],
        notes,
    )


def subtitle_args(info: ff.MediaInfo, container: str) -> list[str]:
    """Every subtitle track the container can hold (text ones converted)."""
    sub_codec = {"mkv": "copy", "mp4": "mov_text", "mov": "mov_text", "webm": "webvtt"}.get(
        container
    )
    args: list[str] = []
    n = 0
    for s in info.streams:
        if s.type == "subtitle" and (
            sub_codec == "copy" or s.codec in ("subrip", "ass", "ssa", "webvtt", "mov_text")
        ):
            args += ["-map", f"0:{s.index}", f"-c:s:{n}", sub_codec or "copy"]
            n += 1
    return args


def crunch_cmd(
    src: str,
    out: str,
    info: ff.MediaInfo,
    venc: enc.VideoEncode | None,
    audio_key: str,
    container: str,
    *,
    keep_all: bool,
    window: tuple[float, float] | None = None,
) -> tuple[list[str], list[str]]:
    """(command, notes for the user); *keep_all* keeps every sound and subtitle track;
    *window* (start, length) encodes only that piece (a test encode)."""
    pre, v_args, notes = video_args(info, venc, container)
    a_args, a_notes = audio_args(info, audio_key, container, keep_all)
    piece = ["-ss", f"{window[0]:.3f}", "-t", f"{window[1]:.3f}"] if window else []
    cmd = [ff.ffmpeg_path(), "-y", *pre, *piece, "-i", src, *v_args, *a_args]
    cmd += subtitle_args(info, container) if keep_all else []
    return [*cmd, "-map_metadata", "0", "-map_chapters", "0", out], [*a_notes, *notes]


def sample_window(duration: float, seconds: float = SAMPLE_SECONDS) -> tuple[float, float]:
    """(start, length) of the test encode: *seconds* from the middle of the video (where
    it's usually busier than the titles), or all of a short one."""
    if duration <= seconds * 1.5:
        return 0.0, max(0.0, duration)
    return (duration - seconds) / 2, seconds


@dataclass(frozen=True, slots=True)
class Estimate:
    """What a test encode says about the whole: its size, the bit rate, how long the
    encode takes, and how long the piece was."""

    size_bytes: int
    kbps: int
    encode_seconds: float
    sample_seconds: float


def estimate(sample_bytes: int, sample_seconds: float, duration: float, took: float) -> Estimate:
    """Scale a test encode of *sample_seconds* (*sample_bytes*, done in *took* seconds)
    up to the whole *duration*."""
    share = duration / max(0.001, sample_seconds)
    return Estimate(
        size_bytes=int(sample_bytes * share),
        kbps=int(sample_bytes * 8 / 1000 / max(0.001, sample_seconds)),
        encode_seconds=took * share,
        sample_seconds=sample_seconds,
    )


def run_sample(ctx: TaskContext, cmd: list[str], length: float, duration: float) -> Estimate:
    """Run the test encode *cmd* (made with a *window* of *length* seconds, its output
    in a scratch folder) and scale what it gave up to the whole video."""
    out = cmd[-1]
    started = time.monotonic()
    ctx.run(cmd, duration=length)
    took = time.monotonic() - started
    size = os.path.getsize(out)
    with contextlib.suppress(OSError):
        os.remove(out)
    return estimate(size, length, duration, took)

"""
core/ops/converter.py - command builders for gui/pages/transcoder/converter.py (also used by core/cli/).

Pure functions: values in, FFmpeg arguments out - no widgets, no window.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from core import audio_keep
from core import encoders as enc
from core import ffmpeg as ff
from core.audio_keep import SoundChoice, Surround
from core.ops.batch_files import run_batch
from core.queue_manager import TaskContext

FORMATS = {  # key: (label, kind)
    "mp4": ("MP4 - plays everywhere", "video"),
    "mkv": ("MKV - holds any codec", "video"),
    "mov": ("MOV - Apple / editing", "video"),
    "webm": ("WebM - web (VP9/AV1 + Opus)", "video"),
    "m4v": ("M4V - Apple devices", "video"),
    "ts": ("TS - broadcast stream", "video"),
    "avi": ("AVI - legacy", "video"),
    "mp3": ("MP3 audio", "audio"),
    "m4a": ("M4A (AAC) audio", "audio"),
    "wav": ("WAV audio", "audio"),
    "flac": ("FLAC audio (lossless)", "audio"),
    "ogg": ("OGG Vorbis audio", "audio"),
    "opus": ("Opus audio", "audio"),
}


VIDEO_KEYS = {
    "h264": "h264",
    "hevc": "hevc",
    "av1": "av1",
    "vp9": "vp9",
    "vp8": "vp8",
    "mpeg4": "mpeg4",
    "prores": "prores",
    "dnxhd": "dnxhr",
    "mjpeg": "mjpeg",
    "ffv1": "ffv1",
}


TEXT_SUBS = {"subrip", "srt", "ass", "ssa", "webvtt", "mov_text", "text"}


SUB_CODEC = {
    "mp4": "mov_text",
    "m4v": "mov_text",
    "mov": "mov_text",
    "webm": "webvtt",
    "mkv": "copy",
}


#: legal in MP4/MOV but unplayable on Apple devices and many TVs/players: convert instead of copying
POOR_IN_MP4 = {"vp9", "vp8", "mpeg4", "opus", "flac", "vorbis"}


AUDIO_FORMAT_ENCODE = {
    "mp3": ["-c:a", "libmp3lame", "-q:a", "2"],
    "m4a": ["-c:a", "aac", "-b:a", "256k"],
    "flac": ["-c:a", "flac", "-compression_level", "8"],
    "ogg": ["-c:a", "libvorbis", "-q:a", "6"],
    "opus": ["-c:a", "libopus", "-b:a", "160k", "-ar", "48000"],
}

#: how good converted sound is: "standard" is AUDIO_FORMAT_ENCODE and each format's usual
#: bit rate; the others change only what they list
AUDIO_QUALITY = ("small", "standard", "best")
_QUALITY_ENCODE: dict[str, dict[str, list[str]]] = {
    "small": {
        "mp3": ["-c:a", "libmp3lame", "-q:a", "5"],
        "m4a": ["-c:a", "aac", "-b:a", "128k"],
        "ogg": ["-c:a", "libvorbis", "-q:a", "3"],
        "opus": ["-c:a", "libopus", "-b:a", "96k", "-ar", "48000"],
    },
    "best": {
        "mp3": ["-c:a", "libmp3lame", "-b:a", "320k"],
        "m4a": ["-c:a", "aac", "-b:a", "320k"],
        "ogg": ["-c:a", "libvorbis", "-q:a", "9"],
        "opus": ["-c:a", "libopus", "-b:a", "256k", "-ar", "48000"],
    },
}
#: the bit rate of sound converted inside a video at each quality (None: the format's usual)
_VIDEO_AUDIO_RATE = {"small": "128k", "standard": None, "best": "320k"}


def audio_encode(fmt: str, quality: str = "standard") -> list[str]:
    """How sound is encoded for the audio format *fmt* at *quality* (lossless formats
    don't change with it)."""
    return _QUALITY_ENCODE.get(quality, {}).get(fmt, AUDIO_FORMAT_ENCODE[fmt])


def quality_matters(fmt: str) -> bool:
    """False for the formats whose sound is lossless (WAV, FLAC): the quality changes nothing."""
    return fmt not in ("wav", "flac")


def _copyable(smart: bool, fmt: str, key: str | None, fits: bool) -> bool:
    """Stream-copy when smart, the container takes the codec, and it isn't one MP4 plays badly."""
    return (
        smart and bool(key) and fits and not (fmt in ("mp4", "m4v", "mov") and key in POOR_IN_MP4)
    )


#: a sound that already fits is copied unless it is to be mixed down (relabelling the
#: layout for the Opus encoder isn't needed when nothing is encoded)
_COPY_AS_IS = ("", audio_keep.OPUS_LAYOUTS)
#: the codec (encoders' audio key) of each audio format
_FORMAT_CODEC = {"mp3": "mp3", "m4a": "aac", "flac": "flac", "ogg": "vorbis", "opus": "opus"}


def _audio_only(
    audios: list[ff.Stream],
    fmt: str,
    smart: bool,
    quality: str = "standard",
    surround: Surround = Surround.KEEP,
) -> tuple[list[str], list[str], list[str], str]:
    if not audios:
        raise ValueError("no audio")
    a = audios[0]
    key = enc.audio_key_from_probe(a.codec)
    args = ["-map", f"0:{a.index}", "-vn"]
    lossless = ("flac", "alac", "pcm_s24le", "pcm_s32le", "pcm_f32le")
    deep = (a.bits_per_raw_sample or 16) > 16 or a.codec in lossless
    codec = "pcm24" if deep else "pcm16"
    p = audio_keep.plan(a, _FORMAT_CODEC.get(fmt, codec), fmt, surround=surround)
    if fmt == "wav":
        args += ["-c:a", "pcm_s24le" if deep else "pcm_s16le"]
        action = "audio → WAV"
    elif smart and key and enc.audio_ok_for(fmt, key) and p.filters in _COPY_AS_IS:
        args += ["-c:a", "copy"]
        action = f"audio {a.codec} copied"
        p = audio_keep.TrackPlan("copy")  # nothing to mix down or relabel
    else:
        encode = audio_encode(fmt, quality)
        args += encode
        action = f"audio {a.codec} → {encode[1]}"
    args += ["-af", p.filters] if p.filters else []
    extra = len(audios) - 1
    notes = [f"{extra} extra audio track(s) left out (audio formats hold one)."] if extra else []
    return [], [*args, "-map_metadata", "0"], [*notes, *p.notes], action


def _video(v: ff.Stream, fmt: str, smart: bool) -> tuple[list[str], list[str], str]:
    """(pre-input args, output args, action) for the first video stream."""
    key = VIDEO_KEYS.get(v.codec, v.codec)
    args = ["-map", f"0:{v.index}"]
    if _copyable(smart, fmt, key, enc.video_ok_for(fmt, key)):
        args += [
            "-c:v",
            "copy",
            *(["-tag:v", "hvc1"] if key == "hevc" and fmt in ("mp4", "mov", "m4v") else []),
        ]
        return [], args, f"video {v.codec} copied"
    codec = enc.CONTAINER_VIDEO.get(fmt, ("h264",))[0]
    ve = enc.video(
        codec, "high", hw="auto", ten_bit=v.bit_depth > 8 and codec != "h264", container=fmt
    )
    return ve.pre_input, [*args, *ve.vf_args(), *ve.args], f"video {v.codec} → {ve.encoder}"


def _audio(
    n: int,
    a: ff.Stream,
    fmt: str,
    smart: bool,
    quality: str = "standard",
    sound: SoundChoice | None = None,
) -> tuple[list[str], str, tuple[str, ...]]:
    """(output args, action, notes) for audio track number *n*: copied when *smart* and it
    fits, otherwise encoded with the format's usual codec; surround kept or mixed down
    and AC-3 / DTS passed through as *sound* says (core.audio_keep)."""
    sound = sound or SoundChoice()
    key = enc.audio_key_from_probe(a.codec)
    copy = _copyable(smart, fmt, key, bool(key) and enc.audio_ok_for(fmt, key or ""))
    want = "copy" if copy else enc.default_audio_for(fmt)
    p = audio_keep.plan(a, want, fmt, surround=sound.surround, passthrough=sound.passthrough)
    args = [
        "-map",
        f"0:{a.index}",
        *audio_keep.track_args(p, n, fmt, _VIDEO_AUDIO_RATE.get(quality)),
    ]
    if p.copied:
        return args, f"audio {a.codec} copied", p.notes
    return args, f"audio {a.codec} → {enc.AUDIO_ENCODERS.get(p.codec, p.codec)}", p.notes


def _subtitles(subs: list[ff.Stream], fmt: str) -> tuple[list[str], list[str], int]:
    """(output args, notes, how many were kept): copied, converted or left out."""
    args: list[str] = []
    notes: list[str] = []
    kept = 0
    sub_codec = SUB_CODEC.get(fmt)
    for s in subs:
        if sub_codec == "copy" or (fmt == "ts" and s.codec == "dvb_subtitle"):
            codec = "copy"
        elif sub_codec and s.codec in TEXT_SUBS:
            codec = sub_codec
        else:
            notes.append(
                f"Subtitle track {s.index} ({s.codec}) can't go into {fmt.upper()} - left out."
            )
            continue
        args += ["-map", f"0:{s.index}", f"-c:s:{kept}", codec]
        kept += 1
    return args, notes, kept


def stream_args(
    info: ff.MediaInfo,
    fmt: str,
    smart: bool = True,
    quality: str = "standard",
    sound: SoundChoice | None = None,
) -> tuple[list[str], list[str], list[str], str]:
    """(pre-input args, output args, notes, summary) for converting *info* to *fmt*; sound
    that is converted is encoded at *quality* (one of AUDIO_QUALITY), surround kept or
    mixed down and AC-3 / DTS passed through as *sound* says."""
    audios = [s for s in info.streams if s.type == "audio"]
    sound = sound or SoundChoice()
    if FORMATS[fmt][1] == "audio":
        return _audio_only(audios, fmt, smart, quality, sound.surround)
    pre: list[str] = []
    args: list[str] = []
    notes: list[str] = []
    actions: list[str] = []
    videos = [s for s in info.streams if s.type == "video" and not s.attached_pic]
    if videos:
        pre, args, action = _video(videos[0], fmt, smart)
        actions.append(action)
        if len(videos) > 1:
            notes.append(f"{len(videos) - 1} extra video stream(s) left out.")
    for n, a in enumerate(audios):
        audio_args, action, audio_notes = _audio(n, a, fmt, smart, quality, sound)
        args += audio_args
        actions.append(action)
        notes += audio_notes
    sub_args, sub_notes, kept_subs = _subtitles(
        [s for s in info.streams if s.type == "subtitle"], fmt
    )
    args += sub_args
    notes += sub_notes
    if kept_subs:
        actions.append(f"{kept_subs} subtitle track(s)")
    if fmt == "mkv":
        args += ["-map", "0:t?", "-c:t", "copy"]  # attached fonts
    args += ["-map_metadata", "0", "-map_chapters", "0"]
    if fmt in ("mp4", "mov", "m4v"):
        args += ["-movflags", "+faststart"]
    return pre, args, notes, ", ".join(actions)


def convert_cmd(src: str, out: str, pre: Sequence[str], args: Sequence[str]) -> list[str]:
    return [ff.ffmpeg_path(), "-hide_banner", "-nostdin", "-y", *pre, "-i", src, *args, out]


@dataclass(frozen=True, slots=True, kw_only=True)
class ConvertBatch:
    jobs: Sequence[tuple[str, str]]
    fmt: str
    smart: bool  # copy streams that already fit
    audio_quality: str = "standard"  # converted sound: one of AUDIO_QUALITY
    sound: SoundChoice = field(default_factory=SoundChoice)  # surround, passthrough

    def _one(self, ctx: TaskContext, src: str, part: str) -> None:
        info = ff.probe(src)
        pre, args, notes, summary = stream_args(
            info, self.fmt, self.smart, self.audio_quality, self.sound
        )
        for note in notes:
            ctx.log("  " + note)
        ctx.log(f"  {summary}")
        ctx.run(convert_cmd(src, part, pre, args), duration=info.duration or None)

    def run(self, _p: object, _c: object, ctx: TaskContext) -> int:
        explain = {"no audio": "it has no audio"}
        return run_batch(
            ctx, self.jobs, self._one, noun="file(s) converted", explain=lambda r: explain.get(r, r)
        )

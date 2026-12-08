"""
core/ops/mixer.py - the Audio Mixer's filter graph (gui/pages/audio/mixer/).

Pure functions: values in, a filter graph out - no widgets, no window.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from core import ffmpeg as ff
from core.filters import exact_length
from core.ops.duck import Ducking
from core.ops.shared import audio_encoder_args

_STEREO = "aformat=sample_rates=48000:channel_layouts=stereo"


@dataclass(frozen=True, slots=True)
class Track:
    """One added audio track: it starts *offset* s into the video, fades in and
    out, sits *pan* -1 (left) .. 1 (right), and repeats when *loop*."""

    path: str
    duration: float  # the track's own length
    offset: float = 0.0
    fade_in: float = 0.0
    fade_out: float = 0.0
    volume: float = 1.0
    pan: float = 0.0
    loop: bool = False
    duck: bool = False  # turned down while the other tracks (the voices) sound


@dataclass(frozen=True, slots=True)
class Master:
    """The video's own sound (None: left out), the final volume and loudness;
    *duck*: the tracks marked to duck are turned down under the others."""

    video_volume: float | None = None
    volume: float = 1.0
    normalise: bool = False
    duck: bool = False


def track_chain(t: Track, input_no: int, total: float) -> str:
    """The track as input *input_no*, placed on a *total* s timeline -> [t<n>]."""
    clip_len = max(0.01, (total - t.offset) if t.loop else min(t.duration, total - t.offset))
    chain = [
        f"[{input_no}:a:0]{_STEREO}",
        "asetpts=PTS-STARTPTS",
        f"atrim=duration={clip_len:.3f}",
        f"volume={t.volume:.3f}",
    ]
    chain += [f"afade=t=in:st=0:d={t.fade_in:.2f}"] if t.fade_in > 0 else []
    chain += (
        [f"afade=t=out:st={max(0.0, clip_len - t.fade_out):.3f}:d={t.fade_out:.2f}"]
        if t.fade_out > 0
        else []
    )
    if abs(t.pan) > 0.02:
        chain.append(
            f"pan=stereo|c0={min(1.0, 1.0 - t.pan):.3f}*c0|c1={min(1.0, 1.0 + t.pan):.3f}*c1"
        )
    chain += [f"adelay=delays={round(t.offset * 1000)}:all=1"] if t.offset > 0 else []
    return ",".join([*chain, exact_length(total)]) + f"[t{input_no}]"


def input_args(tracks: Sequence[Track]) -> list[str]:
    """-i for every track after the video (looping ones repeat)."""
    args: list[str] = []
    for t in tracks:
        args += [*(["-stream_loop", "-1"] if t.loop else []), "-i", t.path]
    return args


def _joined(labels: Sequence[str]) -> str:
    """*labels* mixed into one (without halving), or the one label as it is."""
    if len(labels) == 1:
        return labels[0]
    return "".join(labels) + f"amix=inputs={len(labels)}:duration=longest:normalize=0"


def ducked(voices: Sequence[str], beds: Sequence[str]) -> list[str]:
    """The *beds* (music, ambience) turned down whenever the *voices* sound:
    the voices are mixed and split - one copy heard, one the side-chain key -
    giving [voices] and [ducked]."""
    d = Ducking()
    sep = "," if len(voices) > 1 else ""
    parts = [f"{_joined(voices)}{sep}asplit=2[voices][key]"]
    bed = beds[0]
    if len(beds) > 1:
        parts.append(f"{_joined(beds)}[bed]")
        bed = "[bed]"
    parts.append(
        f"{bed}[key]sidechaincompress=threshold={d.threshold}:ratio={d.ratio}"
        f":attack={d.attack}:release={d.release}[ducked]"
    )
    return parts


def mix_graph(tracks: Sequence[Track], master: Master, total: float) -> str:
    """filter_complex mixing the video's sound (input 0) and *tracks* -> [aout];
    with *master.duck*, the ducking tracks sit under the others."""
    parts: list[str] = []
    mix: list[str] = []
    beds: list[str] = []
    if master.video_volume is not None:
        parts.append(
            f"[0:a:0]{_STEREO},volume={master.video_volume:.3f},{exact_length(total)}[orig]"
        )
        mix.append("[orig]")
    for n, t in enumerate(tracks, start=1):
        parts.append(track_chain(t, n, total))
        if master.duck and t.duck:
            beds.append(f"[t{n}]")
        else:
            mix.append(f"[t{n}]")
    if beds and mix:
        parts += ducked(mix, beds)
        mix = ["[voices]", "[ducked]"]
    else:
        mix += beds
    volume = f"volume={master.volume:.3f}"
    last = (
        f"{mix[0]}{volume}"
        if len(mix) == 1
        else "".join(mix) + f"amix=inputs={len(mix)}:duration=longest:normalize=0,{volume}"
    )
    if master.normalise:
        last += ",loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,asetnsamples=n=4096:p=0"
    return ";".join([*parts, last + ",alimiter=limit=0.97[aout]"])


def mix_cmd(
    video: str,
    tracks: Sequence[Track],
    master: Master,
    duration: float,
    out: str,
    *,
    audio_only: bool,
    bitrate: str = "256k",
) -> list[str]:
    """The mix as sound alone, or under *video*'s picture (copied)."""
    cmd = [
        ff.ffmpeg_path(),
        "-y",
        "-i",
        video,
        *input_args(tracks),
        "-filter_complex",
        mix_graph(tracks, master, duration),
    ]
    if audio_only:
        cmd += ["-map", "[aout]", "-vn", *audio_encoder_args(out)]
    else:
        cmd += ["-map", "0:v:0", "-c:v", "copy", "-map", "[aout]", "-c:a", "aac", "-b:a", bitrate]
        if out.lower().endswith((".mp4", ".mov", ".m4v")):
            cmd += ["-movflags", "+faststart"]
    return [*cmd, "-t", f"{duration:.3f}", out]

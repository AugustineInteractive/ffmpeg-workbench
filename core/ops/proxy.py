"""
core/ops/proxy.py - the Proxy Generator (gui/pages/transcoder/proxy.py): editing
proxies in the codecs editors expect, every audio track and the timecode kept,
each file written to a .part name and renamed only when it's complete.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from dataclasses import dataclass
from typing import NamedTuple

from core import ffmpeg as ff
from core import filters as fl
from core.ops.batch_files import run_batch
from core.outputs import free_name
from core.queue_manager import TaskContext


class Preset(NamedTuple):
    """One row of PRESETS: how it's named, extension, video arguments, audio mode."""

    label: str
    ext: str
    video_args: list[str]
    audio: str


PRESETS: dict[str, Preset] = {  # key: (label, ext, video args, audio mode)
    "prores": Preset(
        "ProRes Proxy (.mov) - Premiere, Resolve, Final Cut",
        ".mov",
        ["-c:v", "prores_ks", "-profile:v", "0", "-vendor", "apl0", "-pix_fmt", "yuv422p10le"],
        "pcm",
    ),
    "dnxhr": Preset(
        "DNxHR LB (.mov) - Avid, Resolve",
        ".mov",
        ["-c:v", "dnxhd", "-profile:v", "dnxhr_lb", "-pix_fmt", "yuv422p"],
        "pcm",
    ),
    "h264": Preset(
        "H.264 short-GOP (.mp4) - small, any editor",
        ".mp4",
        [
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            "-tune",
            "fastdecode",
            "-g",
            "12",
            "-bf",
            "0",
            "-pix_fmt",
            "yuv420p",
        ],
        "aac",
    ),
    "mjpeg": Preset(
        "MJPEG draft (.mov) - very light to decode",
        ".mov",
        ["-c:v", "mjpeg", "-q:v", "6", "-pix_fmt", "yuvj422p"],
        "pcm",
    ),
}
SIZES: dict[str, tuple[str, float | int]] = {
    "half": ("Half size", 0.5),
    "quarter": ("Quarter size", 0.25),
    "720": ("720p", 720),
    "540": ("540p", 540),
    "same": ("Same size", 1.0),
}


def scale_filter(size_key: str) -> str:
    val = SIZES[size_key][1]
    if size_key == "same":
        return "scale=trunc(iw/2)*2:trunc(ih/2)*2,setsar=1"
    if isinstance(val, float):
        return f"scale=trunc(iw*{val}/2)*2:trunc(ih*{val}/2)*2,setsar=1"
    return f"scale=-2:'min({val},ih)',setsar=1"


def source_timecode(info: ff.MediaInfo) -> str | None:
    """The file's starting timecode (a camera's "01:00:00:00"), when it has one."""
    tc = info.tags.get("timecode") or next(
        (s.tags.get("timecode") for s in info.streams if s.tags.get("timecode")), None
    )
    return str(tc) if tc else None


def timecode_rate(info: ff.MediaInfo) -> str:
    """The frame rate the timecode counts in, as FFmpeg's rational ("30000/1001")."""
    v = info.video
    for key in ("r_frame_rate", "avg_frame_rate"):
        rate = str(v.raw.get(key) or "") if v is not None else ""
        num, _sep, den = rate.partition("/")
        den = den or "1"
        if num.isdigit() and den.isdigit() and int(den) > 0 and 1 <= int(num) / int(den) <= 120:
            return f"{num}/{den}"
    return "25/1"


def burn_in_filter(name_file: str, timecode: str | None, rate: str) -> str:
    """The clip's name (read from *name_file*, so any name is safe) bottom left and the
    running timecode bottom right - from *timecode*, or 00:00:00:00 - on a dark box,
    sized to the picture."""
    num, _sep, den = rate.partition("/")
    start = (timecode or "00:00:00:00").strip()
    if round(int(num) / int(den or "1")) % 30:
        start = start.replace(";", ":")  # drop-frame counting is for 29.97 / 59.94 only
    name = fl.DrawText(
        textfile=name_file,
        font="sans",
        fontsize="h/22",
        x="h/40",
        y="h-text_h-h/40",
        box=True,
        boxcolor="black@0.6",
        boxborderw=6,
    )
    clock = fl.DrawText(
        text="",
        font="courier new",  # same-width digits: the timecode doesn't wobble
        fontsize="h/22",
        x="w-text_w-h/40",
        y="h-text_h-h/40",
        box=True,
        boxcolor="black@0.6",
        boxborderw=6,
        extra=[f"timecode={fl.filter_value(start)}", f"rate={rate}"],
    )
    return f"{name.filter()},{clock.filter()}"


def proxy_args(
    info: ff.MediaInfo, preset: str, size_key: str, audio: bool, overlay: str | None = None
) -> list[str]:
    """Output arguments for one proxy; *overlay* (a filter, e.g. :func:`burn_in_filter`) is
    drawn on the proxy-sized picture."""
    _label, _ext, video, amode = PRESETS[preset]
    vf = scale_filter(size_key) + (f",{overlay}" if overlay else "")
    args: list[str] = ["-map", "0:v:0", "-vf", vf, *video]
    if audio:
        for n, a in enumerate(s for s in info.streams if s.type == "audio"):
            args += ["-map", f"0:{a.index}"]
            args += (
                [f"-c:a:{n}", "pcm_s16le"]
                if amode == "pcm"
                else [f"-c:a:{n}", "aac", f"-b:a:{n}", "160k"]
            )
    else:
        args += ["-an"]
    tc = source_timecode(info)
    if tc:
        args += ["-timecode", tc]
    args += ["-map_metadata", "0"]
    if preset == "h264":
        args += ["-movflags", "+faststart"]
    return args


def proxy_cmd(
    src: str,
    out: str,
    info: ff.MediaInfo,
    preset: str,
    size_key: str,
    *,
    audio: bool,
    overlay: str | None = None,
) -> list[str]:
    head = [ff.ffmpeg_path(), "-hide_banner", "-nostdin", "-y", "-i", src]
    return [*head, *proxy_args(info, preset, size_key, audio, overlay), out]


def assign_outputs(
    wanted: Sequence[tuple[str, str]], *, skip_existing: bool
) -> tuple[list[tuple[str, str]], list[str]]:
    """([(source, proxy)], [sources skipped]) for (source, wanted proxy path) pairs: with
    *skip_existing* a source whose proxy is already there is skipped, otherwise the new
    proxy gets a free name; never a source's name, never two proxies with one name."""
    sources = {os.path.normcase(os.path.abspath(src)) for src, _out in wanted}
    taken: set[str] = set()
    jobs: list[tuple[str, str]] = []
    skipped: list[str] = []
    for src, out in wanted:
        mine = os.path.normcase(os.path.abspath(out))
        if skip_existing and os.path.isfile(out) and mine not in sources | taken:
            skipped.append(src)
            continue
        final = free_name(out, taken | sources)
        taken.add(os.path.normcase(final))
        jobs.append((src, final))
    return jobs, skipped


@dataclass(frozen=True, slots=True, kw_only=True)
class ProxyBatch:
    """(source, proxy) pairs made in turn; a file that fails is reported, and the
    batch fails at the end if any did."""

    jobs: Sequence[tuple[str, str]]
    preset: str
    size: str
    audio: bool
    burn_in: bool = False  # the clip's name and timecode drawn on the picture

    def _one(self, ctx: TaskContext, src: str, part: str) -> None:
        info = ff.probe(src)
        if not info.has_video:
            raise ValueError("no video in this file")
        os.makedirs(os.path.dirname(part), exist_ok=True)
        overlay = None
        if self.burn_in:
            name_file = fl.drawtext_text_file(os.path.basename(src), ctx.tempdir())
            overlay = burn_in_filter(name_file, source_timecode(info), timecode_rate(info))
        ctx.run(
            proxy_cmd(src, part, info, self.preset, self.size, audio=self.audio, overlay=overlay),
            duration=info.duration or None,
        )

    def run(self, _p: object, _c: object, ctx: TaskContext) -> int:
        return run_batch(ctx, self.jobs, self._one, noun="proxies made")

"""The command line's shared pieces: the operation registry, the context an
operation runs in (Ctx) and the helpers every operation uses."""

from __future__ import annotations

import argparse
import logging
import os
import shutil
import sys
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, overload

from core import ffmpeg as ff
from core.encoders import VideoEncode
from core.errors import InputError

logger = logging.getLogger("crossfader.cli")

Options = Callable[[argparse.ArgumentParser], None]  # adds an operation's arguments
Result = dict[str, Any]  # what an operation reports (printed as JSON)
Run = Callable[["Ctx"], Result]


@dataclass(frozen=True, slots=True)
class Operation:
    name: str
    summary: str
    category: str
    options: Options | None
    run: Run


OPERATIONS: dict[str, Operation] = {}


class CliError(InputError):
    """A command-line request that can't be done; the message says why."""


def operation(
    name: str, summary: str, category: str, *, options: Options | None = None
) -> Callable[[Run], Run]:
    """Register the decorated function as the operation *name*."""

    def register(fn: Run) -> Run:
        OPERATIONS[name] = Operation(name, summary, category, options, fn)
        return fn

    return register


# ── Shared helpers ────────────────────────────────────────────────────────────


class Ctx:
    """What an operation needs: paths, progress, a scratch folder."""

    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.notes: list[str] = []
        self._tmp: str | None = None
        self._last = -10

    def tmp(self) -> str:
        if self._tmp is None:
            self._tmp = tempfile.mkdtemp(prefix="wme_cli_")
        return self._tmp

    def cleanup(self) -> None:
        if self._tmp:
            shutil.rmtree(self._tmp, ignore_errors=True)

    def log(self, text: str) -> None:
        print(text, file=sys.stderr, flush=True)

    def report(self, fraction: float) -> None:
        """Progress of Python-side work (0..1) on stderr, every 5%."""
        pct = int(fraction * 100)
        if pct >= self._last + 5:
            self._last = pct
            print(f"progress {pct}%", file=sys.stderr, flush=True)

    def run(
        self,
        cmd: list[str],
        duration: float | None = None,
        lo: float = 0.0,
        hi: float = 1.0,
        lines: list[str] | None = None,
    ) -> ff.RunResult:
        """Run one FFmpeg command; progress to stderr.  *lines*, when given,
        receives every log line (for detectors whose output can be long)."""

        def prog(p: ff.Progress) -> None:
            frac = p.fraction
            if frac is None and duration and p.out_time:
                frac = min(1.0, p.out_time / duration)
            if frac is not None:
                pct = int((lo + (hi - lo) * frac) * 100)
                if pct >= self._last + 5:
                    self._last = pct
                    print(f"progress {pct}%", file=sys.stderr, flush=True)

        res = ff.run(
            cmd,
            duration=duration,
            on_progress=prog,
            on_line=lines.append if lines is not None else None,
        )
        if res.returncode != 0:
            raise CliError("FFmpeg failed:\n" + "\n".join(res.log_tail[-8:]))
        return res

    def render_chain(
        self,
        src: str,
        info: ff.MediaInfo,
        out: str,
        chain: str,
        *,
        pre: Sequence[str] | None = None,
        audio: Sequence[str] | None = None,
        extra: Sequence[str] | None = None,
        duration: float | None = None,
    ) -> None:
        """ffmpeg -i src -vf <chain> <encoder> <audio> out (atomically)."""
        container = container_of(out)
        ve = venc(self, container)
        part = part_of(out)
        cmd = [
            ff.ffmpeg_path(),
            "-y",
            *(pre or []),
            *ve.pre_input,
            "-i",
            src,
            "-map",
            "0:v:0",
            *ve.vf_args(chain or None),
        ]
        cmd += list(audio if audio is not None else keep_audio(info, container))
        cmd += [*(extra or []), *ve.args, "-map_metadata", "0", part]
        self.run(cmd, duration or info.duration)
        finish(part, out)

    def render_graph(
        self,
        inputs: Sequence[str],
        info: ff.MediaInfo,
        out: str,
        graph: str,
        *,
        has_audio: bool,
        pre: Sequence[str] | None = None,
        duration: float | None = None,
        input_opts: Mapping[int, Sequence[str]] | None = None,
    ) -> None:
        """ffmpeg <inputs> -filter_complex <graph> (-> [v], and [a] when *has_audio*)
        <encoder> out (atomically); *input_opts* go before input n's ``-i``."""
        from core import encoders as enc

        container = container_of(out)
        ve = venc(self, container)
        part = part_of(out)
        cmd = [ff.ffmpeg_path(), "-y", *(pre or []), *ve.pre_input]
        for i, path in enumerate(inputs):
            cmd += [*list((input_opts or {}).get(i, [])), "-i", path]
        if ve.filter_suffix:
            graph += f";[v]{ve.filter_suffix}[venc]"
        cmd += ["-filter_complex", graph, "-map", "[venc]" if ve.filter_suffix else "[v]"]
        cmd += ["-map", "[a]", *enc.default_audio(container)] if has_audio else ["-an"]
        cmd += [*ve.args]
        if duration:
            cmd += ["-t", f"{duration:.3f}"]
        cmd += [part]
        self.run(cmd, duration or info.duration)
        finish(part, out)


def _same(a: str, b: str) -> bool:
    try:
        return os.path.exists(a) and os.path.exists(b) and os.path.samefile(a, b)
    except OSError:
        return os.path.abspath(a) == os.path.abspath(b)


def output_path(ctx: Ctx, inputs: Sequence[str], suffix: str, ext: str | None = None) -> str:
    """The output file: -o, or '<first input> (suffix).ext' next to it."""
    args = ctx.args
    if args.output:
        out = os.path.abspath(args.output)
        if os.path.isdir(out):
            base = os.path.splitext(os.path.basename(inputs[0]))[0] if inputs else "output"
            out = os.path.join(out, f"{base}_{suffix}{ext or os.path.splitext(inputs[0])[1]}")
    else:
        src = inputs[0]
        base, src_ext = os.path.splitext(os.path.abspath(src))
        out = f"{base}_{suffix}{ext or src_ext}"
        n = 2
        while os.path.exists(out):
            out = f"{base}_{suffix}_{n}{ext or src_ext}"
            n += 1
    if ext and not out.lower().endswith(ext.lower()) and not args.output:
        out = os.path.splitext(out)[0] + ext
    for i in inputs:
        if _same(i, out):
            raise CliError(f"The output would replace the input {i} - choose another -o.")
    if os.path.exists(out) and not args.overwrite:
        raise CliError(f"{out} already exists - add --overwrite to replace it.")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    return out


def part_of(out: str) -> str:
    base, ext = os.path.splitext(out)
    return f"{base}.part{ext}"


def finish(part: str, out: str) -> None:
    if not os.path.isfile(part) or os.path.getsize(part) == 0:
        raise CliError("No output was produced.")
    os.replace(part, out)


def probe(path: str, video: bool = False) -> ff.MediaInfo:
    if not os.path.isfile(path):
        raise CliError(f"File not found: {path}")
    info = ff.try_probe(path)
    if info is None:
        raise CliError(f"Can't read {path} as audio or video.")
    if video and not info.has_video:
        raise CliError(f"{path} has no video.")
    return info


def venc(ctx: Ctx, container: str) -> VideoEncode:
    from core import encoders as enc

    a = ctx.args
    return enc.video(
        getattr(a, "codec", "h264"),
        getattr(a, "quality", "high"),
        speed=getattr(a, "speed", "balanced"),
        hw=getattr(a, "gpu", "auto"),
        container=container,
    )


def container_of(out: str) -> str:
    return os.path.splitext(out)[1].lstrip(".").lower() or "mp4"


def keep_audio(info: ff.MediaInfo, container: str, filters: str = "") -> list[str]:
    from core.ops.shared import keep_audio_args

    return keep_audio_args(info, container, filters=filters)


def result(out: str, **extra: Any) -> Result:
    info = ff.try_probe(out, use_cache=False) if os.path.isfile(out) else None
    d: Result = {"ok": True, "output": out}
    if os.path.isfile(out):
        d["size_bytes"] = os.path.getsize(out)
    if info is not None:
        d["duration"] = round(info.duration, 3)
        if info.has_video:
            d["video"] = (
                f"{info.require_video().codec} {info.require_video().width}x{info.require_video().height} {info.require_video().fps:.3g}fps"
            )
        if info.has_audio:
            d["audio"] = (
                f"{info.require_audio().codec} {info.require_audio().channels}ch {info.require_audio().sample_rate}Hz"
            )
    d.update(extra)
    return d


@overload
def time_value(text: str | None, default: float) -> float: ...
@overload
def time_value(text: str | None, default: None = None) -> float | None: ...


def time_value(text: str | None, default: float | None = None) -> float | None:
    if text in (None, ""):
        return default
    try:
        return ff.parse_time(str(text))
    except ValueError:
        raise CliError(f"Not a time: {text} (use seconds or HH:MM:SS)") from None


def video_opts(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--codec",
        default="h264",
        choices=["h264", "hevc", "av1", "vp9", "prores", "ffv1"],
        help="video codec (default h264 - plays everywhere)",
    )
    p.add_argument(
        "--quality", default="high", choices=["very_high", "high", "good", "low", "lowest"]
    )
    p.add_argument(
        "--speed", default="balanced", choices=["fastest", "fast", "balanced", "slow", "slowest"]
    )
    p.add_argument(
        "--gpu",
        default="auto",
        choices=["auto", "off", "nvenc", "qsv", "vaapi", "amf", "videotoolbox"],
        help="use a GPU encoder when available (auto) or not (off)",
    )


# ── Information ───────────────────────────────────────────────────────────────


def describe_file(path: str) -> Result:
    from core import metaclean as mc

    info = probe(path)
    streams: list[dict[str, Any]] = []
    d: Result = {
        "ok": True,
        "file": os.path.abspath(path),
        "format": info.format_name,
        "duration": round(info.duration, 3),
        "size_bytes": info.size,
        "streams": streams,
    }
    for s in info.streams:
        e: dict[str, Any] = {"index": s.index, "type": s.type, "codec": s.codec}
        if s.type == "video":
            e.update(
                width=s.width,
                height=s.height,
                fps=round(s.fps or 0, 3),
                pix_fmt=s.pix_fmt,
                hdr=s.is_hdr,
                rotation=s.rotation,
                cover_art=bool(s.attached_pic),
            )
        elif s.type == "audio":
            e.update(
                channels=s.channels, sample_rate=s.sample_rate, language=s.tags.get("language", "")
            )
        elif s.type == "subtitle":
            e.update(language=s.tags.get("language", ""), title=s.tags.get("title", ""))
        streams.append(e)
    d["chapters"] = len(info.chapters or [])
    d["personal_metadata"] = [f.line() for f in mc.inspect(info)]
    return d


def tool_paths() -> dict[str, str | None]:
    from core.hardware import find_binary

    return {
        name: find_binary(name)
        for name in ("ffmpeg", "ffprobe", "ffplay", "yt-dlp", "deno", "whisper-cli", "fluidsynth")
    }


# ── Operations ────────────────────────────────────────────────────────────────
# Each takes (ctx) and returns a result dict.  Grouped like the app's sidebar.


def add_inputs(p: argparse.ArgumentParser, n: str | int = "+") -> None:
    p.add_argument("inputs", nargs=n, metavar="INPUT", help="input file(s)")


def need_vision() -> None:
    from core import packs

    if packs.state() == "missing":
        raise CliError("This copy has no Vision pack (the AI models); download the full app.")
    packs.ensure(
        packs.VISION,
        progress=lambda f: print(f"unpacking {int(f * 100)}%", file=sys.stderr, flush=True),
    )

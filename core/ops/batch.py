"""
core/ops/batch.py - what the Batch Processor (gui/pages/transcoder/batch.py) does to each file.

Pure functions: values in, FFmpeg arguments out - no widgets, no window.  Each
operation is one planner; a plan is (output path, steps) or the reason the
file is skipped.  '{OUT}' in a step stands for the temporary output file.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from core import encoders as enc
from core import ffmpeg as ff
from core import loudness
from core.ops.converter import stream_args
from core.outputs import free_name

if TYPE_CHECKING:
    from core.queue_manager import TaskContext

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SelfRun:
    """A step that does its own running: *fn(ctx, part)* makes the output *part*
    (for work of several FFmpeg runs, such as fitting a size limit)."""

    fn: Callable[[TaskContext, str], object]


Step = list[str] | Callable[["TaskContext"], list[str]] | SelfRun
Plan = tuple[str, list[Step]] | str


class AlreadyDone(Exception):
    """The file's result is already in the output folder (and skipping those was asked)."""


@dataclass(frozen=True)
class _File:
    info: ff.MediaInfo
    src: str
    out_dir: str
    taken: set[str]
    opts: Mapping[str, Any]

    @property
    def ext(self) -> str:
        return os.path.splitext(self.src)[1].lower()

    def name(self, suffix: str, ext: str) -> str:
        """The output's name; AlreadyDone when it exists from an earlier run and
        the batch skips those (opts["skip_done"])."""
        base = os.path.splitext(os.path.basename(self.src))[0]
        path = os.path.join(self.out_dir, f"{base}{suffix}{ext}")
        if (
            self.opts.get("skip_done")
            and os.path.isfile(path)
            and os.path.normcase(path) not in self.taken  # not made by this run
        ):
            raise AlreadyDone(path)
        return free_name(path, self.taken)


def _ffmpeg() -> list[str]:
    return [ff.ffmpeg_path(), "-hide_banner", "-nostdin", "-y"]


def _audio(f: _File, mp3: bool) -> Plan:
    if not f.info.has_audio:
        return "no audio"
    out = f.name("", ".mp3" if mp3 else ".m4a")
    codec = ["-c:a", "libmp3lame", "-q:a", "2"] if mp3 else ["-c:a", "aac", "-b:a", "192k"]
    cmd = [*_ffmpeg(), "-i", f.src, "-map", "0:a:0", "-vn", *codec, "-map_metadata", "0", "{OUT}"]
    return out, [cmd]


def _loudness(f: _File) -> Plan:
    info, src = f.info, f.src
    if not info.has_audio:
        return "no audio to normalise"
    kept = (".mp4", ".mkv", ".mov", ".webm", ".m4a", ".mp3", ".flac", ".wav")
    ext = f.ext if f.ext in kept else ".mkv"
    out = f.name("_loud", ext)
    rate = info.require_audio().sample_rate or 48000
    container = ext.lstrip(".")

    def second_pass(ctx: TaskContext) -> list[str]:
        res = ctx.run(
            loudness.measure_cmd(src, -16.0, -1.5, 11.0),
            duration=info.duration or None,
            tail=200000,
        )
        meas = loudness.parse_measurement(res.log_tail)
        own = {"wav": "pcm16", "flac": "flac", "mp3": "mp3"}
        acodec = own.get(container) or enc.default_audio_for(container)
        vargs = ["-map", "0:v?", "-c:v", "copy"]
        if info.has_video and info.require_video().codec == "hevc" and container in ("mp4", "mov"):
            vargs += ["-tag:v", "hvc1"]
        level = loudness.normalise_filter(-16.0, -1.5, 11.0, meas, rate)
        cmd = [*_ffmpeg(), "-i", src, *vargs, "-map", "0:a:0", "-af", level]
        cmd += enc.audio(acodec, "192k", container=container)
        return [*cmd, "-map", "0:s?", "-c:s", "copy", "-map_metadata", "0", "{OUT}"]

    return out, [second_pass]


def _strip_meta(f: _File) -> Plan:
    out = f.name("_clean", f.ext or ".mkv")
    keep: list[str] = []
    for st in f.info.streams:
        lang = st.tags.get("language")
        if lang:
            keep += [f"-metadata:s:{st.index}", f"language={lang}"]
    cmd = [*_ffmpeg(), "-i", f.src, "-map", "0", "-c", "copy"]
    cmd += ["-map_metadata", "-1", "-map_chapters", "-1", *keep, "-fflags", "+bitexact", "{OUT}"]
    return out, [cmd]


def _to_mp4(f: _File) -> Plan:
    out = f.name("", ".mp4") if f.ext != ".mp4" else f.name("_converted", ".mp4")
    pre, args, _notes, _summary = stream_args(f.info, "mp4", True)
    return out, [[*_ffmpeg(), *pre, "-i", f.src, *args, "{OUT}"]]


#: x264 preset names (what the page offers) -> the app's encoder speeds
_SPEEDS = {
    "ultrafast": "fastest",
    "superfast": "fastest",
    "veryfast": "fast",
    "faster": "fast",
    "fast": "fast",
    "medium": "balanced",
    "slow": "slow",
    "slower": "slowest",
    "veryslow": "slowest",
}


def _quality(crf: int) -> str:
    for limit, name in ((18, "very_high"), (22, "high"), (26, "good"), (30, "low")):
        if crf <= limit:
            return name
    return "lowest"


def _h264(f: _File, vf: str | None, suffix: str) -> Plan:
    speed = _SPEEDS.get(f.opts["preset"], "balanced")
    ve = enc.video("h264", _quality(f.opts["crf"]), speed=speed, hw="auto", container="mp4")
    cmd = [*_ffmpeg(), *ve.pre_input, "-i", f.src, "-map", "0:v:0", *ve.vf_args(vf), *ve.args]
    cmd += ["-map", "0:a?", "-c:a", "aac", "-b:a", "192k", "-map_metadata", "0", "{OUT}"]
    return f.name(suffix, ".mp4"), [cmd]


def _resize(f: _File) -> Plan:
    bw, bh = (int(x) for x in f.opts["res"].split("x"))
    w, h = f.info.require_video().display_size
    if h > w:
        bw, bh = bh, bw  # portrait videos get a portrait box
    if w <= bw and h <= bh:
        return "already that size or smaller"
    vf = f"scale={bw}:{bh}:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1"
    return _h264(f, vf, f"_{min(bw, bh)}p")


def _mp3(f: _File) -> Plan:
    return _audio(f, mp3=True)


def _aac(f: _File) -> Plan:
    return _audio(f, mp3=False)


def _reencode(f: _File) -> Plan:
    return _h264(f, None, "_h264")


def _preset(f: _File) -> Plan:
    """A saved Preset Manager recipe, {INPUT} and {OUTPUT} filled in."""
    from core.ops import presets as pr

    chosen = next(
        (p for p in pr.load_presets()[0] if p.get("name") == f.opts.get("preset_name")), None
    )
    if chosen is None:
        return "the chosen preset no longer exists"
    ext = str(chosen.get("ext") or f.ext or ".mp4")
    out = f.name("_" + "".join(c for c in str(chosen["name"]).lower() if c.isalnum())[:20], ext)
    return out, [pr.build_command(str(chosen["cmd"]), f.src, "{OUT}")]


def _downsize(f: _File) -> Plan:
    """Under a size limit, at the best quality that fits (the Universal Downsizer)."""
    from core.ops import downsizer as ds
    from core.ops.shared import Steps

    target = int(float(f.opts.get("mb", 10)) * 1_000_000)
    info = f.info
    current = os.path.getsize(f.src) if os.path.exists(f.src) else 0
    if 0 < current <= target:
        return "already smaller than that"
    w, h = info.require_video().display_size
    try:
        plan = ds.plan(
            ds.Goal(target),
            info.duration,
            (w // 2 * 2, h // 2 * 2),
            info.require_video().fps,
            has_audio=info.has_audio,
            audio_src_kbps=int((info.require_audio().bit_rate or 0) / 1000)
            if info.has_audio
            else 0,
        )
    except ValueError as exc:
        return str(exc)

    def make(ctx: TaskContext, part: str) -> None:
        def runner(cmd: list[str], duration: float, _lo: float, _hi: float) -> None:
            ctx.run(cmd, duration=duration)

        ds.encode_to_size(f.src, part, info, plan, Steps(runner, ctx.log, ctx.tempdir()))

    return f.name("_small", ".mp4"), [SelfRun(make)]


_ANY_FILE: dict[str, Callable[[_File], Plan]] = {
    "audio_mp3": _mp3,
    "audio_aac": _aac,
    "loudness": _loudness,
    "strip_meta": _strip_meta,
    "preset": _preset,
}
_VIDEO: dict[str, Callable[[_File], Plan]] = {
    "to_mp4": _to_mp4,
    "resize": _resize,
    "downsize": _downsize,
}


def plan(
    op: str,
    info: ff.MediaInfo,
    src: str,
    out_dir: str,
    opts: Mapping[str, Any],
    taken: set[str],
) -> Plan:
    """(output path, [argv | callable(ctx) -> argv]) for *op* on *src*, or the reason to skip it."""
    f = _File(info, src, out_dir, taken, opts)
    try:
        if op in _ANY_FILE:
            return _ANY_FILE[op](f)
        if not info.has_video:
            return "no video"
        return _VIDEO.get(op, _reencode)(f)
    except AlreadyDone as done:
        return f"already done ({os.path.basename(str(done))})"


def subfolders(folder: str, exts: tuple[str, ...]) -> list[tuple[str, str]]:
    """(file, its folder relative to *folder*) for every file with one of *exts*
    in *folder* and the folders inside it, in name order; hidden folders and
    half-written ".part" files are left out."""
    found: list[tuple[str, str]] = []
    for here, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        rel = os.path.relpath(here, folder)
        for name in sorted(files):
            stem, ext = os.path.splitext(name)
            if ext.lower() in exts and not stem.endswith(".part"):
                found.append((os.path.join(here, name), "" if rel == os.curdir else rel))
    return found


@dataclass(frozen=True)
class Batch:
    """The queued job: every file planned and made in turn.  A file that can't
    be done is skipped or noted; the others carry on."""

    op: str
    files: list[str]
    out_dir: str
    opts: Mapping[str, Any]
    taken: set[str]  # outputs already used (normcased), so names never clash
    #: a file's folder inside the output folder (files added with their subfolders)
    subdirs: Mapping[str, str] = field(default_factory=dict[str, str])

    def _make(self, ctx: TaskContext, src: str) -> str | None:
        """Make *src*'s output -> None, or why it was skipped.  Written to a
        .part file first, so a failed step never leaves a half file."""
        info = ff.probe(src)
        out_dir = os.path.join(self.out_dir, self.subdirs.get(src, ""))
        planned = plan(self.op, info, src, out_dir, self.opts, self.taken)
        if isinstance(planned, str):
            return planned
        out, steps = planned
        os.makedirs(out_dir, exist_ok=True)
        self.taken.add(os.path.normcase(out))
        part = f"{os.path.splitext(out)[0]}.part{os.path.splitext(out)[1]}"
        try:
            for step in steps:
                if isinstance(step, SelfRun):
                    step.fn(ctx, part)
                    continue
                argv = step(ctx) if callable(step) else step
                ctx.run(
                    [a if a != "{OUT}" else part for a in argv],
                    duration=info.duration or None,
                    tail=200000,
                )
            os.replace(part, out)
        finally:
            if os.path.exists(part):
                os.remove(part)
        ctx.log(f"  ✓ {os.path.basename(out)}")
        return None

    def run(self, _p: object, _c: object, ctx: TaskContext) -> int:
        files = self.files
        done, skipped, failed = 0, 0, list[tuple[str, str]]()
        for i, src in enumerate(files):
            ctx.span(i / len(files), (i + 1) / len(files))
            ctx.log(f"[{i + 1}/{len(files)}] {os.path.basename(src)}")
            try:
                reason = self._make(ctx, src)
            except ff.CancelledError:
                raise
            except Exception as exc:  # one bad file must not stop the batch: its reason is listed
                logger.debug("work: best-effort step failed", exc_info=True)
                reason = (str(exc).strip().splitlines() or [type(exc).__name__])[-1]
                failed.append((src, reason))
                ctx.log(f"  ✖ {reason}")
                continue
            if reason is None:
                done += 1
            else:
                skipped += 1
                ctx.log(f"  skipped: {reason}")
        ctx.log(f"Done: {done} · skipped {skipped} · failed {len(failed)}")
        if failed:
            raise RuntimeError(
                f"{len(failed)} of {len(files)} file(s) failed:\n"
                + "\n".join(f"• {os.path.basename(s_)}: {r}" for s_, r in failed[:12])
            )
        return 0

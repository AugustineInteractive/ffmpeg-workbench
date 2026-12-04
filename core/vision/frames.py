"""
core/vision/frames.py - a video through Python one frame at a time: FFmpeg
decodes it to raw pictures, *process* changes each one (NumPy, OpenCV, the
AI models), and a second FFmpeg encodes the result - with the original
sound copied across - so any FFmpeg encoder settings can be used.

    run(src, out, process, encode=[...], size=(w, h), log=..., progress=..., cancelled=...)

Pictures are BGR (or BGRA when *alpha*) uint8 arrays, as OpenCV uses.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import numpy.typing as npt

from core import ffmpeg as ff
from core import proc as _proc
from core.encoders import VideoEncode

Image = npt.NDArray[np.uint8]
Process = Callable[[Image, int, float], Image]  # (picture, number, seconds) -> picture

#: encoder settings for a see-through result, by container
ALPHA_ENCODE = {
    ".webm": [
        "-c:v",
        "libvpx-vp9",
        "-pix_fmt",
        "yuva420p",
        "-b:v",
        "0",
        "-crf",
        "28",
        "-row-mt",
        "1",
    ],
    ".mov": ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le"],
    ".mkv": ["-c:v", "ffv1", "-pix_fmt", "yuva420p"],
}


class FramesError(RuntimeError):
    """FFmpeg couldn't read or write the frames."""


@dataclass(frozen=True)
class Clip:
    """What will be read: *src* from *start* for *length* seconds (0 = to the end)."""

    src: str
    width: int
    height: int
    fps: float
    duration: float
    has_audio: bool
    start: float = 0.0
    length: float = 0.0

    @property
    def seconds(self) -> float:
        rest = max(0.0, self.duration - self.start)
        return min(rest, self.length) if self.length > 0 else rest

    @property
    def frames(self) -> int:
        return max(1, round(self.seconds * self.fps))


def open_clip(src: str, *, start: float = 0.0, length: float = 0.0, max_side: int = 0) -> Clip:
    """*src* as frames: its size (made even, and no longer than *max_side*
    on its long side when that is set), frame rate and length."""
    info = ff.probe(src)
    if not info.has_video:
        raise FramesError(f"{src} has no picture")
    w, h = info.width, info.height
    if max_side and max(w, h) > max_side:
        scale = max_side / max(w, h)
        w, h = round(w * scale), round(h * scale)
    w, h = w - w % 2, h - h % 2
    fps = info.fps if info.fps and info.fps > 0 else 30.0
    return Clip(src, w, h, fps, info.duration or 0.0, info.has_audio, start, length)


def _window(clip: Clip) -> list[str]:
    out = ["-ss", f"{clip.start:.3f}"] if clip.start > 0 else []
    return out + (["-t", f"{clip.length:.3f}"] if clip.length > 0 else [])


def reader_cmd(clip: Clip, pix_fmt: str = "bgr24") -> list[str]:
    """FFmpeg writing *clip*'s frames to stdout as raw pictures."""
    return [
        ff.ffmpeg_path(), "-hide_banner", "-nostdin", "-v", "error", *_window(clip), "-i", clip.src,
        "-map", "0:v:0", "-vf", f"scale={clip.width}:{clip.height}:flags=bicubic,fps={clip.fps:.6f}",
        "-pix_fmt", pix_fmt, "-f", "rawvideo", "-",
    ]  # fmt: skip


def writer_cmd(
    clip: Clip,
    out: str,
    encode: Sequence[str],
    *,
    alpha: bool = False,
    sound: bool = True,
    pre: Sequence[str] = (),
) -> list[str]:
    """FFmpeg reading raw pictures on stdin (and the sound from the source)
    and encoding them into *out*."""
    cmd = [
        ff.ffmpeg_path(), "-hide_banner", "-nostdin", "-y", "-v", "error", *pre, "-f", "rawvideo",
        "-pix_fmt", "bgra" if alpha else "bgr24", "-s", f"{clip.width}x{clip.height}",
        "-r", f"{clip.fps:.6f}", "-i", "-",
    ]  # fmt: skip
    if sound and clip.has_audio:
        cmd += [*_window(clip), "-i", clip.src, "-map", "0:v", "-map", "1:a:0?", "-shortest"]
        if not any(a in ("-c:a", "-acodec") for a in encode):
            webm = out.lower().endswith(".webm")  # WebM takes Opus (or Vorbis), never AAC
            cmd += ["-c:a", "libopus", "-b:a", "160k"] if webm else ["-c:a", "aac", "-b:a", "192k"]
    else:
        cmd += ["-map", "0:v"]
    return [*cmd, *encode, out]


def frames(
    clip: Clip, *, pix_fmt: str = "bgr24", cancelled: Callable[[], bool] = lambda: False
) -> Iterator[Image]:
    """*clip*'s pictures, one after another."""
    depth = 4 if pix_fmt in ("bgra", "rgba") else 3
    size = clip.width * clip.height * depth
    reader = _proc.spawn(reader_cmd(clip, pix_fmt), stdout=_proc.PIPE, stderr=_proc.PIPE)
    try:
        assert reader.stdout is not None
        while not cancelled():
            buf: bytes = reader.stdout.read(size)
            if len(buf) < size:
                break
            image: Image = np.ndarray((clip.height, clip.width, depth), dtype=np.uint8, buffer=buf)
            yield image
    finally:
        _proc.kill_tree(reader, grace=0.5)


@dataclass(frozen=True)
class Output:
    """How the result is encoded: *encode* (output options), *pre* (options
    before the inputs, e.g. a VAAPI device), *alpha* (frames carry
    transparency), *sound* (copy the source's sound)."""

    encode: Sequence[str]
    pre: Sequence[str] = ()
    alpha: bool = False
    sound: bool = True

    @classmethod
    def using(cls, venc: VideoEncode) -> Output:
        """The encoder chosen in a page's encoder section."""
        return cls([*venc.vf_args(), *venc.args], list(venc.pre_input))


def run(
    clip: Clip,
    out: str,
    process: Process,
    how: Output,
    *,
    progress: Callable[[float], object] = lambda _f: None,
    cancelled: Callable[[], bool] = lambda: False,
    workers: int = 1,
) -> bool:
    """Every frame of *clip* through *process* into *out*; False when cancelled.
    *workers* > 1: that many frames are processed side by side (for a
    *process* that keeps no state between frames and lets go of Python's
    lock while it works - OpenCV does); they're written in order."""
    writer = _proc.spawn(
        writer_cmd(clip, out, how.encode, alpha=how.alpha, sound=how.sound, pre=how.pre),
        stdin=_proc.PIPE,
        stdout=_proc.DEVNULL,
        stderr=_proc.PIPE,
    )
    assert writer.stdin is not None
    total = clip.frames
    n = 0
    try:
        batch: list[tuple[Image, int]] = []
        for n, image in enumerate(frames(clip, cancelled=cancelled), start=1):
            batch.append((image, n - 1))
            if len(batch) < max(1, workers):
                continue
            _write(writer.stdin, _processed(batch, process, clip.fps))
            batch = []
            if workers > 1 or n % 5 == 0:
                progress(min(1.0, n / total))
        if batch and not cancelled():
            _write(writer.stdin, _processed(batch, process, clip.fps))
    except BrokenPipeError:
        pass
    finally:
        with contextlib.suppress(OSError):
            writer.stdin.close()
    if cancelled():
        _proc.kill_tree(writer, grace=0.5)
        return False
    err = writer.stderr.read().decode("utf-8", "replace") if writer.stderr is not None else ""
    if writer.wait() != 0 or n == 0:
        raise FramesError(err.strip()[-600:] or f"FFmpeg could not write {out}")
    progress(1.0)
    return True


def _processed(batch: list[tuple[Image, int]], process: Process, fps: float) -> list[Image]:
    """The pictures of *batch* (picture, number) processed - side by side when there are several."""
    from core import tasks

    if len(batch) == 1:
        image, k = batch[0]
        return [process(image, k, k / fps)]
    jobs = [lambda i=image, k=k: process(i, k, k / fps) for image, k in batch]
    return tasks.run_all(jobs, name="Frames")


def _write(stdin: Any, images: list[Image]) -> None:
    for result in images:
        stdin.write(np.ascontiguousarray(result).tobytes())

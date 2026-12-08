"""
core/webcam/record.py - Webcam Studio's recordings and photos.

Two ways to record:

* **editable** (the default): each camera's own frames (before any effect)
  and the microphone are saved as they come - always smooth, however heavy
  the effects - and what the videos played when is noted.  Afterwards the
  take can be changed (layout, effects, stickers, voice...) and is rendered
  by the same compositor, at full quality and frame rate;
* **instant**: the finished picture, as seen, straight into the file.

Either way the sound is the microphone (through the voice changer) plus, when
asked, the played videos' own sound, put back in time.
"""

from __future__ import annotations

import contextlib
import os
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import numpy.typing as npt

from core import ffmpeg as ff
from core import proc as _proc
from core import recorder as rec
from core import tasks
from core.filters import exact_length
from core.vision import cv2, frames
from core.webcam import compose, devices, sources

Image = npt.NDArray[np.uint8]


@dataclass(frozen=True)
class Segment:
    """A stretch of a file inside a take: *path* from *file_at* seconds,
    starting *offset* seconds into the take, for *length* seconds."""

    path: str
    file_at: float
    offset: float
    length: float


@dataclass
class Take:
    """A finished editable recording: its folder, length, the microphone
    file, and what each layer showed (segments; a picture's path), in the
    layers' order then; *keys*: each of those layers' key (compose.Layer.key),
    so the layers may change order before the take is saved."""

    folder: str
    length: float
    mic: str = ""
    feeds: list[list[Segment]] = field(default_factory=list[list[Segment]])
    pictures: dict[int, str] = field(default_factory=dict[int, str])
    keys: tuple[int, ...] = ()

    def feed_of(self, i: int, layer: compose.Layer) -> int:
        """Which of the take's feeds is for *layer*, number *i* of the scene now
        (-1: none - a layer added since)."""
        if layer.key > 0 and layer.key in self.keys:
            return self.keys.index(layer.key)
        if layer.key > 0 and self.keys:
            return -1
        return i if i < len(self.feeds) else -1


@dataclass(frozen=True)
class Sound:
    """What goes in the sound track: the microphone (*mic* device id, "" = none)
    through *voice* (an -af chain, "" = as it is), at *mic_volume*; the played
    videos' sound at *video_volume* (0 = leave it out)."""

    mic: str = "default"
    voice: str = ""
    mic_volume: float = 1.0
    video_volume: float = 0.6


# ── pieces ────────────────────────────────────────────────────────────────────


def mic_cmd(device: str, out: str) -> list[str]:
    """FFmpeg recording the microphone to a WAV file until it is told to stop (q)."""
    return [
        ff.ffmpeg_path(),
        "-hide_banner",
        "-y",
        "-v",
        "error",
        *rec.audio_input(device),
        "-c:a",
        "pcm_s16le",
        "-ar",
        "48000",
        out,
    ]


def take_preset(width: int, height: int) -> str:
    """How hard x264 works on an editable take's camera: above Full HD (4K)
    the quickest, so it keeps up live on an ordinary computer (bigger files)."""
    return "ultrafast" if width * height > 1920 * 1080 else "veryfast"


def raw_cmd(width: int, height: int, fps: float, out: str) -> list[str]:
    """FFmpeg saving raw frames from stdin almost losslessly (an editable take's camera)."""
    return [
        ff.ffmpeg_path(), "-hide_banner", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
        "-s", f"{width}x{height}", "-r", f"{fps:.3f}", "-i", "-", "-c:v", "libx264",
        "-preset", take_preset(width, height), "-crf", "14", "-pix_fmt", "yuv420p", out,
    ]  # fmt: skip


def played_segments(src: sources.Source, start: float, end: float) -> list[Segment]:
    """What video *src* played between wall times *start* and *end*, as take segments."""
    out: list[Segment] = []
    plays = src.played
    for k, p in enumerate(plays):
        stop = plays[k + 1].wall if k + 1 < len(plays) else end
        a, b = max(start, p.wall), min(end, stop)
        if b - a > 0.02:
            out.append(Segment(p.path, p.at + (a - p.wall), a - start, b - a))
    return out


def sound_mix(
    sound: Sound, mic_wav: str, videos: Sequence[Segment], length: float, first_input: int
) -> tuple[list[str], str]:
    """FFmpeg inputs and a filter making ``[aout]`` from the microphone file and
    the videos' sound (input numbering starts at *first_input*)."""
    inputs: list[str] = []
    parts: list[str] = []
    labels: list[str] = []
    n = first_input
    if mic_wav and os.path.isfile(mic_wav):
        inputs += ["-i", mic_wav]
        chain = ",".join(c for c in (sound.voice, f"volume={sound.mic_volume:.2f}") if c)
        parts.append(f"[{n}:a]{chain}[m]")
        labels.append("[m]")
        n += 1
    if sound.video_volume > 0:
        for k, seg in enumerate(videos):
            info = ff.try_probe(seg.path)
            if info is None or not info.has_audio:
                continue
            inputs += ["-ss", f"{seg.file_at:.3f}", "-t", f"{seg.length:.3f}", "-i", seg.path]
            delay = round(seg.offset * 1000)
            parts.append(
                f"[{n}:a]aresample=48000,volume={sound.video_volume:.2f},adelay={delay}:all=1[v{k}]"
            )
            labels.append(f"[v{k}]")
            n += 1
    if not labels:
        return [], ""
    tail = f"{exact_length(length)}[aout]"
    if len(labels) > 1:
        parts.append(
            f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0:dropout_transition=0,{tail}"
        )
    else:
        parts.append(f"{labels[0]}{tail}")
    return inputs, ";".join(parts)


# ── live recorders ────────────────────────────────────────────────────────────


@dataclass
class _Writer:
    proc: Any
    fps: float
    start: float
    count: int = 0

    def feed(self, image: Image, now: float) -> None:
        """*image* as many times as the clock says (frames are never early or late)."""
        due = int((now - self.start) * self.fps) + 1
        data = np.ascontiguousarray(image).tobytes()
        while self.count < due:
            try:
                self.proc.stdin.write(data)
            except (OSError, ValueError):
                return
            self.count += 1

    def close(self) -> None:
        with contextlib.suppress(OSError, ValueError):
            self.proc.stdin.close()
        try:
            self.proc.wait(timeout=60)
        except (_proc.TimeoutExpired, OSError):
            _proc.kill_tree(self.proc, grace=1)


def _stop_mic(proc: Any) -> None:
    """Ask FFmpeg to finish the WAV cleanly (q), then make sure it ends."""
    if proc is None:
        return
    with contextlib.suppress(OSError, ValueError):
        proc.stdin.write(b"q")
        proc.stdin.flush()
    try:
        proc.wait(timeout=8)
    except (_proc.TimeoutExpired, OSError):
        _proc.kill_tree(proc, grace=1)


class TakeRecorder:
    """An editable take: each camera layer's frames and the microphone."""

    def __init__(
        self,
        folder: str,
        layers: Sequence[sources.Source | None],
        mic: str,
        keys: Sequence[int] = (),
    ) -> None:
        self.folder = folder
        self.layers = list(layers)
        self.mic = mic
        self.keys = tuple(keys)  # each layer's key (compose.Layer.key)
        self._writers: dict[int, _Writer] = {}
        self._mic_proc: Any = None
        self._stop = threading.Event()
        self.start = 0.0

    def begin(self) -> None:
        self.start = time.monotonic()
        if self.mic:
            self._mic_proc = _proc.spawn(
                mic_cmd(self.mic, os.path.join(self.folder, "mic.wav")),
                stdin=_proc.PIPE,
                stdout=_proc.DEVNULL,
                stderr=_proc.DEVNULL,
            )
        for i, src in enumerate(self.layers):
            if src is not None and src.spec.kind == "camera":
                tasks.start_service(
                    lambda i=i, src=src: self._camera_loop(i, src), name="TakeCamera"
                )

    def _camera_loop(self, i: int, src: sources.Source) -> None:
        last = -1
        while not self._stop.is_set():
            image, seq = src.latest()
            if image is None or seq == last:
                time.sleep(0.004)
                continue
            last = seq
            writer = self._writers.get(i)
            if writer is None:
                h, w = image.shape[:2]
                fps = float(devices.capture_fps(w, h, src.spec.fps))  # what the camera sends
                proc = _proc.spawn(
                    raw_cmd(w, h, fps, os.path.join(self.folder, f"camera{i}.mkv")),
                    stdin=_proc.PIPE,
                    stdout=_proc.DEVNULL,
                    stderr=_proc.DEVNULL,
                )
                writer = self._writers[i] = _Writer(proc, fps, self.start)
            writer.feed(image, time.monotonic())

    def finish(self) -> Take:
        end = time.monotonic()
        self._stop.set()
        time.sleep(0.05)
        _stop_mic(self._mic_proc)
        for writer in self._writers.values():
            writer.close()
        take = Take(
            self.folder,
            end - self.start,
            os.path.join(self.folder, "mic.wav") if self.mic else "",
            keys=self.keys,
        )
        for i, src in enumerate(self.layers):
            if src is None:
                take.feeds.append([])
            elif i in self._writers:
                take.feeds.append(
                    [Segment(os.path.join(self.folder, f"camera{i}.mkv"), 0.0, 0.0, take.length)]
                )
            elif src.spec.kind == "video":
                take.feeds.append(played_segments(src, self.start, end))
            else:
                take.feeds.append([])
                if src.spec.paths:
                    take.pictures[i] = src.spec.paths[0]
        return take


class InstantRecorder:
    """The finished picture, as seen, into a file (with the microphone beside it)."""

    def __init__(self, folder: str, scene: compose.Scene, mic: str, encode: frames.Output) -> None:
        self.folder = folder
        self.scene = scene
        self.mic = mic
        self.encode = encode
        self.video = os.path.join(folder, "picture.mkv")
        self._writer: _Writer | None = None
        self._mic_proc: Any = None
        self.start = 0.0

    def begin(self) -> None:
        s = self.scene
        self.start = time.monotonic()
        cmd = [
            ff.ffmpeg_path(), "-hide_banner", "-y", "-v", "error", *self.encode.pre, "-f", "rawvideo",
            "-pix_fmt", "bgr24", "-s", f"{s.width}x{s.height}", "-r", str(s.fps), "-i", "-",
            *self.encode.encode, self.video,
        ]  # fmt: skip
        self._writer = _Writer(
            _proc.spawn(cmd, stdin=_proc.PIPE, stdout=_proc.DEVNULL, stderr=_proc.DEVNULL),
            float(s.fps),
            self.start,
        )
        if self.mic:
            self._mic_proc = _proc.spawn(
                mic_cmd(self.mic, os.path.join(self.folder, "mic.wav")),
                stdin=_proc.PIPE,
                stdout=_proc.DEVNULL,
                stderr=_proc.DEVNULL,
            )

    def frame(self, image: Image) -> None:
        if self._writer is not None:
            self._writer.feed(image, time.monotonic())

    def finish(self) -> tuple[str, str, float]:
        """(the picture file, the microphone file or "", the length)."""
        end = time.monotonic()
        _stop_mic(self._mic_proc)
        if self._writer is not None:
            self._writer.close()
        mic = os.path.join(self.folder, "mic.wav") if self.mic else ""
        return self.video, mic, end - self.start


def finish_instant(
    video: str, mic: str, sound: Sound, videos: Sequence[Segment], length: float, out: str
) -> list[str]:
    """The command putting the sound under an instant recording's picture (no re-encode)."""
    extra, graph = sound_mix(sound, mic, videos, length, 1)
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-y", "-v", "error", "-i", video, *extra]
    if graph:
        cmd += [
            "-filter_complex",
            graph,
            "-map",
            "0:v",
            "-map",
            "[aout]",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
        ]
    else:
        cmd += ["-map", "0:v"]
    return [*cmd, "-c:v", "copy", "-shortest", out]


# ── rendering an editable take ────────────────────────────────────────────────


class _Feed:
    """One layer's pictures through a take, asked for by time."""

    def __init__(self, segments: Sequence[Segment], picture: str = "") -> None:
        self.segments = list(segments)
        self.picture: Image | None = cv2().imread(picture, cv2().IMREAD_COLOR) if picture else None
        self._seg = -1
        self._frames: Iterator[Image] | None = None
        self._clip: frames.Clip | None = None
        self._shown: Image | None = None
        self._next_t = 0.0

    def at(self, t: float) -> Image | None:
        if self.picture is not None:
            return self.picture
        k = next(
            (i for i, s in enumerate(self.segments) if s.offset <= t < s.offset + s.length), -1
        )
        if k < 0:
            return self._shown
        if k != self._seg:
            seg = self.segments[k]
            self._seg = k
            self._clip = frames.open_clip(
                seg.path, start=seg.file_at + (t - seg.offset), length=seg.length
            )
            self._frames = frames.frames(self._clip)
            self._next_t = t
        assert self._clip is not None and self._frames is not None
        while self._next_t <= t + 1e-6:
            got = next(self._frames, None)
            if got is None:
                break
            self._shown = got
            self._next_t += 1 / self._clip.fps
        return self._shown


def _feed(take: Take, j: int) -> _Feed:
    """The take's feed number *j* (-1: an empty one)."""
    return _Feed(take.feeds[j] if j >= 0 else [], take.pictures.get(j, ""))


def render_take(
    take: Take,
    scene: compose.Scene,
    sound: Sound,
    out: str,
    how: frames.Output,
    *,
    progress: Callable[[float], object] = lambda _f: None,
    cancelled: Callable[[], bool] = lambda: False,
) -> bool:
    """The take made into *out* with *scene*'s look and *sound*; False when cancelled."""
    feeds = [_feed(take, take.feed_of(i, layer)) for i, layer in enumerate(scene.layers)]
    videos = [seg for segs in take.feeds for seg in segs if not seg.path.startswith(take.folder)]
    extra, graph = sound_mix(sound, take.mic, videos, take.length, 1)
    s = scene
    cmd = [
        ff.ffmpeg_path(), "-hide_banner", "-y", "-v", "error", *how.pre, "-f", "rawvideo", "-pix_fmt", "bgr24",
        "-s", f"{s.width}x{s.height}", "-r", str(s.fps), "-i", "-", *extra,
    ]  # fmt: skip
    if graph:
        cmd += [
            "-filter_complex",
            graph,
            "-map",
            "0:v",
            "-map",
            "[aout]",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
        ]
    cmd += [*how.encode, out]
    writer = _proc.spawn(cmd, stdin=_proc.PIPE, stdout=_proc.DEVNULL, stderr=_proc.PIPE)
    comp = compose.Compositor(live=False)
    assert writer.stdin is not None
    total = max(1, round(take.length * s.fps))
    try:
        for n in range(total):
            if cancelled():
                break
            t = n / s.fps
            image = comp.compose(s, [f.at(t) for f in feeds], t)
            try:
                writer.stdin.write(np.ascontiguousarray(image).tobytes())
            except BrokenPipeError:
                break  # FFmpeg stopped: its message is read below
            if n % 10 == 0:
                progress(n / total)
    finally:
        with contextlib.suppress(OSError):
            writer.stdin.close()
    if cancelled():
        _proc.kill_tree(writer, grace=0.5)
        return False
    err = writer.stderr.read().decode("utf-8", "replace") if writer.stderr else ""
    if writer.wait() != 0:
        raise frames.FramesError(err.strip()[-600:] or "FFmpeg could not write the video")
    progress(1.0)
    return True


# ── photos ────────────────────────────────────────────────────────────────────

PHOTO_FORMATS = {"png": ".png", "jpg": ".jpg", "webp": ".webp"}


def save_photo(image: Image, path: str, quality: int = 95) -> bool:
    cv = cv2()
    ext = os.path.splitext(path)[1].lower()
    params: list[int] = []
    if ext in (".jpg", ".jpeg"):
        params = [cv.IMWRITE_JPEG_QUALITY, quality]
    elif ext == ".webp":
        params = [cv.IMWRITE_WEBP_QUALITY, quality]
    ok: bool = cv.imwrite(path, image, params)
    return ok


def photo_strip(shots: Sequence[Image], gap: int = 24, border: str = "#FFFFFF") -> Image:
    """A photo-booth strip: the shots one above the other on a card."""
    cv = cv2()
    w = max(s.shape[1] for s in shots)
    tiles = [cv.resize(s, (w, round(s.shape[0] * w / s.shape[1]))) for s in shots]
    h = sum(t.shape[0] for t in tiles) + gap * (len(tiles) + 1)
    card = np.empty((h + gap * 2, w + gap * 2, 3), dtype=np.uint8)
    card[:] = compose.bgr(border)
    y = gap
    for tile in tiles:
        card[y : y + tile.shape[0], gap : gap + w] = tile
        y += tile.shape[0] + gap
    return card


def voice_test(
    device: str, wav: str, voice: str, seconds: float = 5.0
) -> tuple[list[str], list[str]]:
    """Commands to record *seconds* of the microphone, then play them back
    through the voice changer (*voice*: an -af chain)."""
    from core.hardware import get_binary_path

    grab = [
        ff.ffmpeg_path(),
        "-hide_banner",
        "-y",
        "-v",
        "error",
        *rec.audio_input(device),
        "-t",
        f"{seconds:.1f}",
        wav,
    ]
    play = [get_binary_path("ffplay"), "-hide_banner", "-loglevel", "error", "-nodisp", "-autoexit"]
    return grab, [*play, *(["-af", voice] if voice else []), wav]

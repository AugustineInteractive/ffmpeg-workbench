"""
core/hwdecode.py - Video is decoded on the graphics card when it can be.

Every FFmpeg command the app runs passes through :func:`adapt` (from
``ffmpeg.prepare_ffmpeg_cmd``), so one setting (Settings › Behaviour, "Decode
video with", :data:`core.settings.HW_DECODE`) reaches every tool:

* **Automatic** (the default): the best way of decoding on the graphics card that
  works on this computer (:func:`choose`); the processor when there is none;
* **CPU only**: commands are left as they are;
* one API (CUDA, VA-API, Quick Sync, D3D11VA, VideoToolbox...): that one, when it
  works here.

Which APIs work is learned once, off the UI thread, by decoding a short clip
with each (:func:`learn`, kept by ``core.capabilities`` as ``"hw_decode"``).

Only decoding moves: ``-hwaccel`` is added *without* ``-hwaccel_output_format``,
so FFmpeg hands each picture back in ordinary memory and every filter and
encoder works as before.  It is added only where it is safe and worth it
(:func:`plan`): files (not pictures, generated or captured inputs, pipes,
lists or links), whose every video stream the API decodes, in commands that
decode video at all (not stream copies, sound only, or a frame or two), and
never where the command already chooses (``-hwaccel`` or a decoder of its own).
Formats the card can't do inside a codec it knows (a profile, 4:2:2...) are
decoded by the processor by FFmpeg itself.

When a command still fails because of the graphics card, :func:`cpu_retry`
says so, and ``ffmpeg.run`` runs it once more on the processor by itself.
"""

from __future__ import annotations

import contextlib
import logging
import os
import re
import shutil
import sys
from collections.abc import Callable, Collection, Iterator, Sequence
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Final, cast

from core import paths, proc, settings
from core.settings import VideoDecode

if TYPE_CHECKING:
    from core.ffmpeg import MediaInfo

logger = logging.getLogger("crossfader.hwdecode")

Probe = Callable[[str], "MediaInfo | None"]

# ── Which APIs, in which order, for which codecs ───────────────────────────────

#: The ways of decoding on the graphics card each system has, best first
#: (Automatic takes the first that works).
PREFERENCE: Final[dict[str, tuple[VideoDecode, ...]]] = {
    "linux": (
        VideoDecode.CUDA,
        VideoDecode.VAAPI,
        VideoDecode.QSV,
        VideoDecode.AMF,
        VideoDecode.VULKAN,
    ),
    "win32": (
        VideoDecode.CUDA,
        VideoDecode.D3D11VA,
        VideoDecode.QSV,
        VideoDecode.AMF,
        VideoDecode.D3D12VA,
        VideoDecode.DXVA2,
        VideoDecode.VULKAN,
    ),
    "darwin": (VideoDecode.VIDEOTOOLBOX,),
}

_COMMON: Final = frozenset({"h264", "hevc", "av1", "vp9"})
_WINDOWS: Final = _COMMON | {"mpeg2video", "vc1", "wmv3"}
#: The codecs (as ffprobe names them) each API decodes.
CODECS: Final[dict[VideoDecode, frozenset[str]]] = {
    VideoDecode.CUDA: _COMMON | {"vp8", "mpeg1video", "mpeg2video", "mpeg4", "vc1", "wmv3"},
    VideoDecode.VAAPI: _COMMON | {"vp8", "mpeg2video", "vc1", "wmv3"},
    VideoDecode.QSV: _COMMON | {"vp8", "mpeg2video", "vc1"},
    VideoDecode.AMF: _COMMON,
    VideoDecode.D3D11VA: _WINDOWS,
    VideoDecode.D3D12VA: _WINDOWS,
    VideoDecode.DXVA2: _WINDOWS,
    VideoDecode.VIDEOTOOLBOX: _COMMON | {"mpeg1video", "mpeg2video", "mpeg4", "prores"},
    VideoDecode.VULKAN: frozenset({"h264", "hevc", "av1"}),
}
#: APIs that are decoders of their own (h264_qsv...): they don't hand a format they
#: can't do back to FFmpeg's own decoder, so they only get plain 4:2:0 video.
_OWN_DECODERS: Final = frozenset({VideoDecode.QSV, VideoDecode.AMF})
_PLAIN_420: Final = frozenset({"yuv420p", "yuvj420p", "nv12", "yuv420p10le", "p010le"})

#: At most this many inputs of one command are decoded on the card (a montage of
#: thirty clips would otherwise hold thirty decoders in its memory).
MAX_INPUTS: Final = 4
#: Commands that make this many frames or fewer: starting the card costs more.
FEW_FRAMES: Final = 10

#: Files that are not video: pictures, lists, subtitles, sound.
_NOT_VIDEO: Final = frozenset(
    f".{ext}"
    for kind in (
        "png jpg jpeg bmp gif webp tif tiff tga exr dpx heic heif avif jxl ico svg",
        "txt ffconcat srt ass ssa vtt sub lrc cube",
        "wav mp3 flac m4a aac ogg oga opus wma aif aiff ac3 eac3 mka mid midi",
    )
    for ext in kind.split()
)
#: Input options that mean the command chose how this input is read or decoded.
_OWN_CHOICE: Final = frozenset(
    {"-f", "-c", "-c:v", "-codec", "-codec:v", "-vcodec", "-hwaccel", "-hwaccel_device"}
)
_ALPHA: Final = re.compile(r"^(?:yuva|gbrap|ya\d|rgba|bgra|argb|abgr|rgb32|bgr32)")


def platform_apis(platform: str | None = None) -> tuple[VideoDecode, ...]:
    """The APIs this kind of system (default: this one) may have, best first."""
    platform = platform or sys.platform
    key = "win32" if platform.startswith("win") else platform
    return PREFERENCE.get("linux" if key.startswith("linux") else key, ())


def choose(
    mode: VideoDecode, working: Collection[VideoDecode], platform: str | None = None
) -> VideoDecode | None:
    """The API to decode with (None: the processor).  Automatic takes the best that
    works; a chosen one is used only when it works."""
    if mode is VideoDecode.CPU:
        return None
    if mode is VideoDecode.AUTO:
        return next((a for a in platform_apis(platform) if a in working), None)
    return mode if mode in working else None


# ── Which inputs of a command ──────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class Input:
    """One ``-i`` of a command: where it is and the options given just before it."""

    at: int  # index of "-i"
    path: str
    options: tuple[str, ...]


def inputs(args: Sequence[str]) -> list[Input]:
    """Every ``-i`` of *args* (a command without the program), in order."""
    found: list[Input] = []
    start = 0
    for i, arg in enumerate(args[:-1]):
        if arg == "-i":
            found.append(Input(i, args[i + 1], tuple(args[start:i])))
            start = i + 2
    return found


def _output_options(args: Sequence[str]) -> list[str]:
    found = inputs(args)
    return list(args[found[-1].at + 2 :]) if found else list(args)


def _values(opts: Sequence[str], match: Callable[[str], bool]) -> Iterator[str]:
    for i, opt in enumerate(opts[:-1]):
        if match(opt):
            yield opts[i + 1]


def _is_video_codec_flag(opt: str) -> bool:
    return opt in ("-vcodec", "-codec:v") or opt.startswith("-c:v")


def decodes_video(args: Sequence[str]) -> bool:
    """Does the command decode video at all (and more than a frame or two)?"""
    out = _output_options(args)
    graph = any(o in out for o in ("-filter_complex", "-lavfi", "-filter_complex_script"))
    if "-vn" in out and not graph:
        return False
    video = list(_values(out, _is_video_codec_flag)) or list(
        _values(out, lambda o: o in ("-c", "-codec"))
    )
    if video and all(v == "copy" for v in video):
        return False
    for count in _values(out, lambda o: o in ("-frames:v", "-vframes", "-frames")):
        with contextlib.suppress(ValueError):
            if int(count) <= FEW_FRAMES:
                return False
    return True


def candidates(args: Sequence[str]) -> list[Input]:
    """The inputs that may be decoded on the card, by the command alone (no file is
    read): none when the command chose for itself or decodes no video."""
    if "-hwaccel" in args or not decodes_video(args):
        return []
    return [i for i in inputs(args) if _plain_file(i)]


def _plain_file(item: Input) -> bool:
    path = item.path
    if _OWN_CHOICE.intersection(item.options):
        return False
    if path in ("-", "") or path.startswith(("pipe:", "fd:")):
        return False
    if "://" in path and not path.startswith("file:"):
        return False
    return os.path.splitext(path)[1].lower() not in _NOT_VIDEO


def decodable(info: MediaInfo | None, api: VideoDecode) -> bool:
    """Is every video stream of the probed file one *api* decodes?"""
    if info is None or info.is_image or not info.video_streams:
        return False
    codecs = CODECS.get(api, frozenset())
    for stream in info.video_streams:
        pix = stream.pix_fmt or ""
        if stream.codec not in codecs or _ALPHA.match(pix):
            return False
        if api in _OWN_DECODERS and pix not in _PLAIN_420:
            return False
    return True


def plan(args: Sequence[str], api: VideoDecode | None, probe: Probe) -> list[str]:
    """*args* (a command without the program) with ``-hwaccel api`` before each
    input that should be decoded on the card (see the module notes)."""
    out = list(args)
    if api is None:
        return out
    chosen = [i for i in candidates(args) if decodable(probe(i.path), api)][:MAX_INPUTS]
    for item in reversed(chosen):
        out[item.at : item.at] = ["-hwaccel", api.value]
    return out


# ── What the app uses ─────────────────────────────────────────────────────────


def working() -> tuple[VideoDecode, ...]:
    """The APIs that decode on this computer (learned once; may wait for that)."""
    from core import capabilities

    return _as_apis(capabilities.get("hw_decode"))


def peek_working() -> tuple[VideoDecode, ...] | None:
    """:func:`working` if it is known already, else None.  Never runs a program."""
    from core import capabilities

    found = capabilities.peek("hw_decode")
    return None if found is None else _as_apis(found)


def when_known(callback: Callable[[tuple[VideoDecode, ...]], object]) -> None:
    """*callback(working APIs)* on the UI thread, once they are known."""
    from core import capabilities

    capabilities.on_ready("hw_decode", lambda found: callback(_as_apis(found)))


def _as_apis(values: object) -> tuple[VideoDecode, ...]:
    """The learned list (names, best first) as APIs; anything else is ignored."""
    if not isinstance(values, (list, tuple)):
        return ()
    known = {a.value: a for a in VideoDecode}
    names = [str(v) for v in cast("Sequence[object]", values)]
    return tuple(known[n] for n in names if n in known)


def adapt(args: list[str], probe: Probe) -> list[str]:
    """*args* decoded as the setting says (``ffmpeg.prepare_ffmpeg_cmd``)."""
    mode = settings.HW_DECODE.get()
    if mode is VideoDecode.CPU or not candidates(args):
        return args
    return plan(args, choose(mode, working()), partial(_probe_file, probe))


def _probe_file(probe: Probe, path: str) -> MediaInfo | None:
    return probe(path) if os.path.isfile(path) else None


# ── When the card fails: once more on the processor ─────────────────────────────

_FAILED: Final = re.compile(
    r"error|fail|unable|cannot|can't|could not|not supported|unsupported|invalid|no device",
    re.I,
)
_CARD_WORDS: Final = re.compile(
    r"cuda|cuvid|nvdec|vaapi|va-api|vdpau|qsv|mfx|libvpl|\bamf\b|_amf|d3d11|d3d12|dxva|"
    r"videotoolbox|hwaccel|hwframe|hw_frames|hw device|hardware|surface",
    re.I,
)
_DECODER: Final = re.compile(r"\[dec:|decod", re.I)
_PREFIX: Final = re.compile(r"^\[([^\]]*)\]")
#: Exit codes of a program that crashed (a signal on Linux / macOS, Windows' codes).
_CRASHES: Final = frozenset({-4, -6, -7, -8, -11, 3221225477, 3221225501, 3221226505})


def _about_decoding(line: str, encoders: Collection[str]) -> bool:
    """Is this log line a decoder (not an encoder or a filter) failing on the card?"""
    prefix = _PREFIX.match(line)
    head = prefix.group(1) if prefix else ""
    if "dec:" not in head and (
        "vost#" in head or "Parsed_" in head or any(e and e in head for e in encoders)
    ):
        return False
    if not _FAILED.search(line):
        return False
    return bool(_CARD_WORDS.search(line)) or (
        "vulkan" in line.lower() and bool(_DECODER.search(line))
    )


def gpu_failed(log: Sequence[str], returncode: int, encoders: Collection[str] = ()) -> bool:
    """Did a command that decoded on the card fail because of it?  (*encoders*: the
    command's own video encoders, whose complaints are about encoding.)"""
    if returncode in _CRASHES:
        return True
    return any(_about_decoding(line, encoders) for line in log)


def _video_encoders(argv: Sequence[str]) -> set[str]:
    return set(_values(argv, lambda o: _is_video_codec_flag(o) or o in ("-c", "-codec")))


def without_hwaccel(argv: Sequence[str]) -> list[str]:
    """*argv* with every ``-hwaccel X`` taken out."""
    out: list[str] = []
    skip = False
    for arg in argv:
        if skip:
            skip = False
        elif arg == "-hwaccel":
            skip = True
        else:
            out.append(arg)
    return out


def cpu_retry(
    original: Sequence[str], argv: Sequence[str], returncode: int, log: Sequence[str]
) -> list[str] | None:
    """The command to run once more on the processor, when *argv* (*original*
    prepared) failed because the card decoding we added failed; else None."""
    if returncode == 0 or "-hwaccel" not in argv or "-hwaccel" in original:
        return None
    if not gpu_failed(log, returncode, _video_encoders(argv)):
        return None
    retry = without_hwaccel(argv)
    started = not any("Error opening output file" in line for line in log)
    if started and "-y" not in retry and "-n" not in retry:
        retry.insert(1, "-y")  # the failed try wrote part of the output: write it again
    return retry


# ── Learning which APIs work ──────────────────────────────────────────────────


def compiled(ffmpeg: str) -> set[str]:
    """The hardware decoding methods *ffmpeg* was built with."""
    out = proc.run([ffmpeg, "-hide_banner", "-hwaccels"], timeout=20).stdout
    return {line.strip() for line in out.splitlines()[1:] if line.strip()}


def learn(ffmpeg: str) -> list[str]:
    """The APIs that decode a short H.264 clip on this computer, best first."""
    apis = [a for a in platform_apis() if a.value in compiled(ffmpeg)]
    if not apis:
        return []
    folder = paths.temp_dir("hwdecode_")
    try:
        clip = os.path.join(folder, "probe.mp4")
        if not _make_clip(ffmpeg, clip):
            return []
        return [a.value for a in apis if _decodes(ffmpeg, a, clip)]
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _make_clip(ffmpeg: str, clip: str) -> bool:
    for encoder in ("libx264", "libopenh264"):
        r = proc.run(
            [
                ffmpeg,
                *("-hide_banner", "-nostdin", "-loglevel", "error", "-y"),
                *("-f", "lavfi", "-i", "testsrc2=s=320x240:r=25:d=0.4"),
                *("-c:v", encoder, "-pix_fmt", "yuv420p", clip),
            ],
            timeout=30,
        )
        if r.ok:
            return True
    return False


_NOT_ON_CARD: Final = re.compile(
    r"failed setup for format|hwaccel initiali[sz]ation|no device available|device creation failed",
    re.I,
)


def _decodes(ffmpeg: str, api: VideoDecode, clip: str) -> bool:
    """*api* decodes the clip, on the card (FFmpeg says when it quietly didn't)."""
    try:
        r = proc.run(
            [
                ffmpeg,
                *("-hide_banner", "-nostdin", "-loglevel", "warning"),
                *("-hwaccel", api.value, "-i", clip, "-f", "null", "-"),
            ],
            timeout=30,
        )
    except proc.ProcessError:
        logger.info("decoding with %s: FFmpeg did not finish", api.value, exc_info=True)
        return False
    works = r.ok and not _NOT_ON_CARD.search(r.stderr or "")
    logger.info("decoding with %s: %s", api.value, "works" if works else "not here")
    return works

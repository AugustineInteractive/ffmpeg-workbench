"""
core/webcam/devices.py - the cameras on this computer and how FFmpeg reads
them: Video4Linux on Linux, DirectShow on Windows, AVFoundation on macOS.
Microphones come from core/recorder.py.

On Linux it also reads how fast each camera's USB connection is: a 4K
camera in a USB 2 port can only send its smaller sizes.
"""

from __future__ import annotations

import glob
import os
import re
import sys
from dataclasses import dataclass, field

from core import ffmpeg as ff
from core import proc as _proc

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"

#: picture sizes offered for every camera (it uses the nearest it can do)
COMMON_SIZES = ((640, 480), (1280, 720), (1920, 1080), (2560, 1440), (3840, 2160))
FOUR_K = (3840, 2160)
#: the slowest USB 3 connection, in Mb/s (USB 2 is 480)
USB3_MBPS = 5000.0
#: sizes above Full HD are read at no more frames a second than this (what 4K cameras do)
BIG_SIZE_FPS = 30


@dataclass(frozen=True)
class Camera:
    id: str  # /dev/video0, the DirectShow name, or the AVFoundation index
    label: str
    sizes: tuple[tuple[int, int], ...] = field(default=COMMON_SIZES)
    mjpeg: bool = False  # can send compressed frames (needed for big sizes over USB 2)
    usb_mbps: float | None = None  # its USB connection's speed (None: not known, or not USB)


_SIZE = re.compile(r"(\d{3,4})x(\d{3,4})")


def _v4l2_formats(device: str) -> tuple[tuple[tuple[int, int], ...], bool]:
    """The sizes *device* can capture (empty: not a capture device) and whether it does MJPEG."""
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-f", "v4l2", "-list_formats", "all", "-i", device]
    try:
        text = _proc.run(cmd, timeout=10).stderr or ""
    except (OSError, _proc.ProcessError):
        return (), False
    sizes: set[tuple[int, int]] = set()
    mjpeg = False
    for line in text.splitlines():
        if "Raw" in line or "Compressed" in line:
            sizes.update((int(w), int(h)) for w, h in _SIZE.findall(line))
            mjpeg = mjpeg or "mjpeg" in line.lower()
    return tuple(sorted(sizes, key=lambda s: s[0] * s[1])), mjpeg


def usb_speed(device: str, sys_root: str = "/sys") -> float | None:
    """How fast (Mb/s) the USB connection of *device* (/dev/videoN) is, read
    from Linux's device tree: 480 for USB 2, 5000 or more for USB 3.  None when
    it isn't a USB camera or the speed can't be read."""
    root = os.path.realpath(sys_root)
    node = os.path.basename(device)
    here = os.path.realpath(os.path.join(root, "class", "video4linux", node, "device"))
    # the link leads to the camera's USB interface; the USB device holding it
    # (a folder or two up) is the one with "speed" and "idVendor"
    while here.startswith(root + os.sep):
        if os.path.isfile(os.path.join(here, "idVendor")):
            try:
                with open(os.path.join(here, "speed"), encoding="ascii") as f:
                    return float(f.read().strip())
            except (OSError, ValueError):
                return None
        here = os.path.dirname(here)
    return None


def _linux() -> list[Camera]:
    out: list[Camera] = []
    for dev in sorted(glob.glob("/dev/video*"), key=lambda p: int(re.sub(r"\D", "", p) or 0)):
        sizes, mjpeg = _v4l2_formats(dev)
        if not sizes:
            continue  # a metadata node, not a picture
        name = os.path.basename(dev)
        try:
            with open(f"/sys/class/video4linux/{name}/name", encoding="utf-8") as f:
                label = f.read().strip()
        except OSError:
            label = name
        out.append(Camera(dev, f"{label} ({name})", sizes, mjpeg, usb_speed(dev)))
    return out


def _windows() -> list[Camera]:
    cmd = [ff.ffmpeg_path(), "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"]
    try:
        text = _proc.run(cmd, timeout=15).stderr or ""
    except (OSError, _proc.ProcessError):
        return []
    names = re.findall(r'"([^"]+)"\s*\(video\)', text)
    return [Camera(n, n) for n in dict.fromkeys(names)]


def _mac() -> list[Camera]:
    cmd = [
        ff.ffmpeg_path(),
        "-hide_banner",
        "-f",
        "avfoundation",
        "-list_devices",
        "true",
        "-i",
        "",
    ]
    try:
        text = _proc.run(cmd, timeout=15).stderr or ""
    except (OSError, _proc.ProcessError):
        return []
    out: list[Camera] = []
    for line in text.splitlines():
        if "audio devices" in line.lower():
            break
        m = re.search(r"\[(\d+)\]\s+(.+)$", line)
        if m and "capture screen" not in m.group(2).lower():
            out.append(Camera(m.group(1), m.group(2).strip()))
    return out


def cameras() -> list[Camera]:
    """Every camera found (it takes a moment: call it off the UI thread)."""
    if IS_WIN:
        return _windows()
    if IS_MAC:
        return _mac()
    return _linux()


def camera_input(cam: Camera, width: int, height: int, fps: int) -> list[str]:
    """FFmpeg's input options for *cam* at about width x height and *fps*."""
    if IS_WIN:
        return [
            "-f", "dshow", "-rtbufsize", "256M", "-video_size", f"{width}x{height}",
            "-framerate", str(fps), "-i", f"video={cam.id}",
        ]  # fmt: skip
    if IS_MAC:
        return [
            "-f",
            "avfoundation",
            "-framerate",
            str(fps),
            "-video_size",
            f"{width}x{height}",
            "-i",
            f"{cam.id}:none",
        ]
    fmt = ["-input_format", "mjpeg"] if cam.mjpeg and width * height > 640 * 480 else []
    return [
        "-f", "v4l2", *fmt, "-framerate", str(fps), "-video_size", f"{width}x{height}",
        "-i", cam.id,
    ]  # fmt: skip


def nearest_size(cam: Camera, width: int, height: int) -> tuple[int, int]:
    """The size *cam* can do that is closest to width x height."""
    if not cam.sizes:
        return width, height
    return min(cam.sizes, key=lambda s: abs(s[0] * s[1] - width * height))


def capture_fps(width: int, height: int, fps: int) -> int:
    """The frames a second a camera is asked for at width x height: as chosen,
    but no more than 30 above Full HD (4K cameras send 30; asking for 60
    would only repeat frames in a recording)."""
    return min(fps, BIG_SIZE_FPS) if width * height > 1920 * 1080 else fps


def held_back_by_usb2(cam: Camera, width: int, height: int) -> tuple[int, int] | None:
    """The biggest size *cam* can send when a USB 2 connection is why it can't
    send width x height (a size under 4K, bigger than it offers); None when that
    isn't so - a fast or unknown connection, or a camera that already offers 4K."""
    if cam.usb_mbps is None or cam.usb_mbps >= USB3_MBPS or not cam.sizes:
        return None
    biggest = max(cam.sizes, key=lambda s: s[0] * s[1])
    area = biggest[0] * biggest[1]
    if area >= FOUR_K[0] * FOUR_K[1] or width * height <= area:
        return None
    return biggest

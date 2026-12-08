"""4K webcams: how fast a camera's USB connection is (read from a fake Linux
device tree), when a USB 2 port is why a size can't be had, and big sizes
through the camera's real reading and recording code (a 4K test clip stands
in for the camera)."""

from __future__ import annotations

import os
import subprocess
import sys
import time

import pytest

pytest.importorskip("numpy")  # (not installed for Python 3.11 on CI)

from core import ffmpeg as ff
from core import packs
from core.webcam import devices, record, sources

FULL_HD = ((640, 480), (1280, 720), (1920, 1080))
UHD = (*FULL_HD, (3840, 2160))


def _usb_camera(sys_root, node: str, port: str, speed: str | None) -> None:
    """A camera's entries as Linux shows them: the USB device (idVendor, speed),
    its video interface, and /sys/class/video4linux/<node> pointing there."""
    device = sys_root / "devices" / "pci0000:00" / "0000:00:14.0" / "usb1" / port
    interface = device / f"{port}:1.0"
    video = interface / "video4linux" / node
    video.mkdir(parents=True)
    (device / "idVendor").write_text("046d\n")
    if speed is not None:
        (device / "speed").write_text(f"{speed}\n")
    (video / "name").write_text("MX Brio\n")
    (video / "device").symlink_to(os.path.relpath(interface, video))
    (device.parent / "idVendor").write_text("1d6b\n")  # the root hub: never reached
    (device.parent / "speed").write_text("10000\n")
    links = sys_root / "class" / "video4linux"
    links.mkdir(parents=True, exist_ok=True)
    (links / node).symlink_to(os.path.relpath(video, links))


_LINUX_ONLY = pytest.mark.skipif(
    sys.platform == "win32", reason="a camera's USB speed is read from Linux's /sys"
)


@pytest.mark.parametrize(
    ("speed", "expected"),
    [("480", 480.0), ("5000", 5000.0), ("10000", 10000.0), ("12", 12.0), ("fast", None)],
)
@_LINUX_ONLY
def test_the_usb_speed_is_read_from_the_camera_s_usb_device(tmp_path, speed, expected):
    _usb_camera(tmp_path, "video0", "1-4", speed)
    assert devices.usb_speed("/dev/video0", str(tmp_path)) == expected


@_LINUX_ONLY
def test_no_usb_speed_for_a_camera_that_is_not_usb_or_not_there(tmp_path):
    virtual = tmp_path / "devices" / "virtual" / "video4linux" / "video7"
    virtual.mkdir(parents=True)  # a loopback camera: no device link
    links = tmp_path / "class" / "video4linux"
    links.mkdir(parents=True)
    (links / "video7").symlink_to(os.path.relpath(virtual, links))
    _usb_camera(tmp_path, "video2", "1-5", None)  # a USB device without a speed
    assert devices.usb_speed("/dev/video7", str(tmp_path)) is None
    assert devices.usb_speed("/dev/video2", str(tmp_path)) is None
    assert devices.usb_speed("/dev/video9", str(tmp_path)) is None


def test_cameras_found_on_linux_carry_their_usb_speed(monkeypatch):
    monkeypatch.setattr(devices.glob, "glob", lambda _p: ["/dev/video1", "/dev/video0"])
    monkeypatch.setattr(
        devices, "_v4l2_formats", lambda d: (FULL_HD, True) if d.endswith("0") else ((), False)
    )
    monkeypatch.setattr(devices, "usb_speed", lambda d: 480.0 if d == "/dev/video0" else None)
    found = devices._linux()
    assert [(c.id, c.sizes, c.mjpeg, c.usb_mbps) for c in found] == [
        ("/dev/video0", FULL_HD, True, 480.0)
    ]


@pytest.mark.parametrize(
    ("speed", "sizes", "asked", "expected"),
    [
        (480.0, FULL_HD, (3840, 2160), (1920, 1080)),  # a 4K camera in a USB 2 port
        (480.0, FULL_HD, (1920, 1080), None),  # it can send what was asked
        (480.0, FULL_HD, (1280, 720), None),
        (480.0, UHD, (3840, 2160), None),  # offers 4K even on USB 2
        (5000.0, FULL_HD, (3840, 2160), None),  # USB 3: the camera's own limit
        (None, FULL_HD, (3840, 2160), None),  # not known (Windows, macOS, not USB)
        (480.0, ((640, 480), (1280, 720)), (1920, 1080), (1280, 720)),
        (480.0, (), (3840, 2160), None),
    ],
)
def test_held_back_by_usb2(speed, sizes, asked, expected):
    cam = devices.Camera("/dev/video0", "Camera", sizes, True, speed)
    assert devices.held_back_by_usb2(cam, asked[0], asked[1]) == expected


@pytest.mark.parametrize(
    ("size", "fps", "expected"),
    [((3840, 2160), 60, 30), ((3840, 2160), 24, 24), ((1920, 1080), 60, 60), ((640, 480), 15, 15)],
)
def test_big_sizes_ask_the_camera_for_at_most_30_frames_a_second(size, fps, expected):
    assert devices.capture_fps(size[0], size[1], fps) == expected


def test_4k_is_read_as_mjpeg_and_recorded_with_the_quickest_preset(monkeypatch):
    monkeypatch.setattr(devices, "IS_WIN", False)
    monkeypatch.setattr(devices, "IS_MAC", False)
    cam = devices.Camera("/dev/video0", "Camera", UHD, True, 5000.0)
    args = devices.camera_input(cam, 3840, 2160, 30)
    assert args[args.index("-input_format") + 1] == "mjpeg"
    assert args[args.index("-video_size") + 1] == "3840x2160"
    assert record.take_preset(3840, 2160) == "ultrafast"
    assert record.take_preset(1920, 1080) == "veryfast"
    cmd = record.raw_cmd(3840, 2160, 30, "out.mkv")
    assert cmd[cmd.index("-preset") + 1] == "ultrafast"


# ── 4K through the real code (a test clip stands in for the camera) ──────────


@pytest.fixture(scope="module")
def clip_4k(tmp_path_factory) -> str:
    """2 s of 4K MJPEG at 30 frames a second, as a 4K webcam sends it."""
    out = str(tmp_path_factory.mktemp("cam4k") / "cam4k.mkv")
    subprocess.run(
        [ff.ffmpeg_path(), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=3840x2160:rate=30",
         "-t", "2", "-c:v", "mjpeg", "-q:v", "5", "-pix_fmt", "yuvj422p", out],
        check=True, timeout=120,
    )  # fmt: skip
    return out


@pytest.fixture
def camera_4k(monkeypatch, clip_4k):
    """A 4K camera whose input is the clip, played in real time and looped;
    what the camera was asked for is noted."""
    asked: list[tuple[int, int, int]] = []

    def fake_input(cam, width, height, fps):
        asked.append((width, height, fps))
        return ["-readrate", "1", "-stream_loop", "-1", "-i", clip_4k]

    monkeypatch.setattr(devices, "camera_input", fake_input)
    return devices.Camera("/dev/video0", "4K camera", UHD, True, 5000.0), asked


def _wait(test, seconds: float) -> None:
    end = time.monotonic() + seconds
    while not test():
        assert time.monotonic() < end, "timed out"
        time.sleep(0.05)


@pytest.mark.ffmpeg
def test_a_4k_camera_is_read_and_recorded_at_full_size(camera_4k, tmp_path):
    cam, asked = camera_4k
    spec = sources.Spec(kind="camera", camera=cam, width=3840, height=2160, fps=60)
    src = sources.Source(spec).start()
    try:
        _wait(lambda: src.latest()[1] >= 3, 30)
        image = src.latest()[0]
        assert image is not None and image.shape == (2160, 3840, 3)
        assert asked == [(3840, 2160, 30)]  # 60 asked: 30 is what 4K cameras send
        take = record.TakeRecorder(str(tmp_path), [src], "")
        take.begin()
        time.sleep(1.5)
        done = take.finish()
    finally:
        src.stop()
    info = ff.probe(done.feeds[0][0].path, use_cache=False)
    assert (info.width, info.height) == (3840, 2160)
    assert info.fps == pytest.approx(30, abs=0.1)
    assert 0.2 < info.duration < 2.0  # about 1.5 s (a busy test machine drops frames: 4K is heavy)


@pytest.mark.ffmpeg
@pytest.mark.skipif(not packs.available(), reason="the Vision pack is not installed")
def test_the_studio_previews_4k_small_and_renders_a_4k_canvas(camera_4k, tmp_path):
    from core.vision import frames
    from core.webcam import compose, studio

    cam, _asked = camera_4k
    spec = sources.Spec(kind="camera", camera=cam, width=3840, height=2160, fps=30)
    live = studio.Studio((640, 360))
    live.set_scene(compose.Scene(3840, 2160, 30, (compose.Layer(source=spec),)))
    live.start()
    try:
        _wait(lambda: live.preview()[1] >= 5 and live.source(0) is not None, 30)
        ppm, _n = live.preview()
        assert ppm.startswith(b"P6 640 360 ")  # the preview is made small
        shown = live.preview_image()
        assert shown is not None and shown.shape[1] <= 640  # and composed small, too
        take = live.record_take(str(tmp_path / "take"), "")
        time.sleep(1.0)
        done = take.finish()
    finally:
        live.stop()
    out = str(tmp_path / "4k.mp4")
    how = frames.Output(["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"])
    sound = record.Sound("", "", 1.0, 0.0)
    assert record.render_take(done, live.scene, sound, out, how)
    info = ff.probe(out, use_cache=False)
    assert (info.width, info.height) == (3840, 2160)
    assert info.duration == pytest.approx(done.length, abs=0.2)


@pytest.mark.skipif(not packs.available(), reason="the Vision pack is not installed")
def test_the_backdrop_is_filled_with_its_colour_everywhere():
    from core.webcam import compose

    canvas = compose.backdrop(64, 36, "#102030")
    assert canvas.shape == (36, 64, 3)
    assert (canvas.reshape(-1, 3) == (0x30, 0x20, 0x10)).all()
    assert (compose.backdrop(2, 1, "#FFFFFF") == 255).all()

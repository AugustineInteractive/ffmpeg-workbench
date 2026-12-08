"""Webcam Studio on the Qt window.

Without a camera or the Vision pack: its settings, the USB 2 hint, the
recording timer (a stand-in studio).  With the Vision pack, a clip stands in
for the camera (never the computer's own): the layer stack (rows, order, the
eye, clicks on the preview, the tabs editing the chosen layer, presets,
dropped files, adding and removing), the live preview's pictures, an editable
take recorded and saved, and reaction mode."""

from __future__ import annotations

import subprocess
import threading
import time

import pytest

from core import ffmpeg as ff
from core import packs
from core.webcam import devices
from core.webcam import stack as st

pytestmark = [pytest.mark.qt]

needs_vision = pytest.mark.skipif(not packs.available(), reason="the Vision pack is not installed")
FULL_HD = ((640, 480), (1280, 720), (1920, 1080))
SIZES = ((640, 480), (1280, 720))


@pytest.fixture(autouse=True)
def no_real_devices(monkeypatch):
    """The computer's own cameras and microphones are never opened by a test,
    and nothing a test started is still running after it."""
    from gui.pages.social.webcam import page as webcam_page

    monkeypatch.setattr(webcam_page, "_find_devices", lambda: ([], []))
    yield
    deadline = time.monotonic() + 15
    while _readers() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not _readers()


def _fresh(qt):
    from gui.pages.social.webcam import WebcamStudioPage

    return WebcamStudioPage(qt.shell)


def test_the_page_shows_its_settings(qt):
    page = qt.open("webcam")
    texts = qt.texts("webcam")
    assert "Webcam Studio" in texts and "Layers" in texts
    assert "Record" in texts and "React full screen" in texts  # emoji gone
    assert "Size & frame rate" in texts and "Title & logo" in texts
    from gui.pages.social.webcam.panels import CANVASES

    assert CANVASES["3840x2160"] in page.choices["canvases"]  # the video can be 4K
    page.on_hide()


def test_the_usb2_hint_shows_beside_the_camera_size(qt):
    from gui.pages.social.webcam.panels import KINDS

    page = _fresh(qt)
    row = page.source_panel  # the camera layer's (chosen at the start)
    on_usb2 = devices.Camera("/dev/video0", "MX Brio (video0)", FULL_HD, True, 480.0)
    on_usb3 = devices.Camera("/dev/video2", "Other (video2)", FULL_HD, True, 5000.0)
    row.set_cameras([on_usb2, on_usb3])
    row.size.set("1280x720")
    assert row._g_usb() == ""  # it sends what was asked for: nothing to say
    row.size.set("3840x2160")
    assert "1920 x 1080" in row._g_usb() and "USB 3" in row._g_usb()
    row.camera.set(on_usb3.label)  # USB 3 already: 1080p is the camera's own limit
    assert row._g_usb() == ""
    row.camera.set(on_usb2.label)
    assert row._g_usb()
    row.kind.set(KINDS["video"])  # not a camera any more
    assert row._g_usb() == ""
    row.kind.set(KINDS["camera"])
    assert row._g_usb()


# ── the recording timer (a stand-in studio) ──────────────────────────────────


class _Recorder:
    def finish(self) -> str:
        return "take"


class _Studio:
    instant = None
    running = False

    def __init__(self) -> None:
        self.started: list[float] = []

    def record_take(self, _folder: str, _mic: object) -> _Recorder:
        self.started.append(time.monotonic())
        return _Recorder()


@pytest.fixture
def timed(qt, monkeypatch):
    page = _fresh(qt)
    studio = _Studio()
    monkeypatch.setattr(page, "studio", studio)
    ready: list[float] = []
    monkeypatch.setattr(page.takes, "_take_ready", lambda _take: ready.append(time.monotonic()))
    return page, studio, ready


def test_a_countdown_then_a_recording_that_stops_by_itself(qt, timed):
    page, studio, ready = timed
    page.record_timer.countdown_var.set("3")
    page.record_timer.limit_var.set("1")
    asked = time.monotonic()
    page.takes.toggle_record()
    assert "3" in page.takes.recordText and not studio.started
    qt.wait_for(lambda: bool(studio.started), 8)
    assert studio.started[0] - asked >= 2.8  # after the countdown (Qt timers may be 5% early)
    qt.pump(0.3)
    assert "left" in page.takes.recordText
    qt.wait_for(lambda: bool(ready), 6)
    assert ready[0] - studio.started[0] == pytest.approx(1.0, abs=0.4)
    assert page.takes.recording is None and page.takes.recordText == "Record"


def test_pressing_record_again_during_the_countdown_calls_it_off(qt, timed):
    page, studio, _ready = timed
    page.record_timer.countdown_var.set("3")
    page.takes.toggle_record()
    qt.pump(0.5)
    page.takes.toggle_record()
    assert page.takes.recordText == "Record"
    qt.pump(3.2)
    assert not studio.started


def test_a_length_that_cant_be_read_is_said_and_nothing_starts(qt, timed):
    page, studio, _ready = timed
    page.record_timer.limit_var.set("a while")
    page.takes.toggle_record()
    assert qt.messages("warning") and not studio.started
    page.record_timer.limit_var.set("")
    page.record_timer.countdown_var.set("soon")
    page.takes.toggle_record()
    assert "0 to 60" in qt.messages("warning")[-1] and not studio.started


# ── the studio running (the Vision pack; a clip stands in for the camera) ──


@pytest.fixture(scope="module")
def clip(tmp_path_factory) -> str:
    out = str(tmp_path_factory.mktemp("webcam_qt") / "clip.mp4")
    subprocess.run(
        [ff.ffmpeg_path(), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25",
         "-f", "lavfi", "-i", "sine=f=300", "-t", "3", "-pix_fmt", "yuv420p", "-shortest", out],
        check=True, timeout=60,
    )  # fmt: skip
    return out


@pytest.fixture
def camera(monkeypatch, clip):
    """A camera whose pictures are the clip, looped; each opening is noted."""
    opened: list[tuple[int, int]] = []

    def fake_input(cam, width, height, fps):
        opened.append((width, height))
        return ["-readrate", "1", "-stream_loop", "-1", "-i", clip]

    monkeypatch.setattr(devices, "camera_input", fake_input)
    cam = devices.Camera("/dev/video9", "Test camera (video9)", SIZES, True, 5000.0)
    from gui.pages.social.webcam import page as webcam_page

    monkeypatch.setattr(webcam_page, "_find_devices", lambda: ([cam], []))
    return cam, opened


def _kinds(scene) -> list[str]:
    return [layer.source.kind if layer.visible else "-" for layer in scene.layers]


def _readers() -> list[str]:
    return [t.name for t in threading.enumerate() if t.name.startswith("Webcam") and t.is_alive()]


@pytest.fixture
def studio_page(qt, camera, clip):
    """A page with the camera at the back (640x480, 15 a second) and the clip
    in front, both running."""
    cam, _opened = camera
    page = _fresh(qt)
    page._start()
    qt.wait_for(lambda: page.cameras == [cam], 20)
    back, front = page.stack.layers
    back.source = st.SourceChoice("camera", camera=cam.label, size="640x480", fps=15)
    front.source = st.SourceChoice("video", paths=(clip,), loop=False)
    page.sources_changed()
    studio = page.studio
    qt.wait_for(lambda: all(_frames(studio, i) > 2 for i in (0, 1)), 30)
    try:
        yield page
    finally:
        page.on_app_closing()
    qt.wait_for(lambda: not _readers(), 10)


def _frames(studio, i: int) -> int:
    source = studio.source(i)
    return source.latest()[1] if source is not None else 0


def _row(page, key: int) -> dict:
    return next(row for row in page.layer_list.rows if row["key"] == key)


def _scenes_during(page, act) -> list:
    studio = page.studio
    scenes: list = []
    real = studio.set_scene

    def noted(scene):
        scenes.append(scene)
        real(scene)

    studio.set_scene = noted
    try:
        act()
    finally:
        studio.set_scene = real
    return scenes


@needs_vision
def test_the_live_preview_shows_the_studios_pictures(qt, studio_page):
    page = studio_page
    qt.wait_for(lambda: page.live.shown > 5, 20)
    image = page.live.current_image()
    assert image is not None and not image.isNull() and image.width() > 100
    qt.wait_for(lambda: "fps" in page.live.status, 5)
    page.select(page.stack.layers[1].key)
    qt.wait_for(lambda: len(page.live.outline) == 4, 5)  # the chosen layer's outline


@needs_vision
def test_each_row_says_what_its_layer_shows_front_first(qt, studio_page):
    page = studio_page
    assert [r["text"] for r in page.layer_list.rows] == [
        "🎞 Video: clip.mp4",
        "📷 Camera: Test camera (video9)",
    ]
    assert page.layer_list.rows[0]["label"] == "Video: clip.mp4"  # drawn with an icon instead
    back, front = page.stack.layers
    back.source = st.SourceChoice("picture", paths=("/pics/logo.png",))
    front.source = st.SourceChoice("video", paths=("a.mp4", "b.mp4"))
    page.sources_changed()
    assert [r["text"] for r in page.layer_list.rows] == ["🎞 2 videos", "🖼 Picture: logo.png"]
    front.source = st.SourceChoice("off")
    page.sources_changed()
    assert page.layer_list.rows[0]["text"] == "Nothing (empty)"
    page.select(front.key)
    assert page.editingText == "Editing: Nothing (empty) (in front)"


@needs_vision
def test_moving_a_layer_makes_one_scene_and_restarts_nothing(qt, studio_page, camera):
    page = studio_page
    _cam, opened = camera
    back, front = page.stack.layers
    running = [page.studio.source(0), page.studio.source(1)]
    opens = len(opened)
    page.select(back.key)
    scenes = _scenes_during(page, lambda: page.layer_list.move(back.key, 1))
    assert [_kinds(s) for s in scenes] == [["video", "camera"]]  # once, never both the same
    camera_layer = scenes[0].layers[1]
    assert (camera_layer.source.width, camera_layer.source.fps) == (640, 15)
    assert [page.studio.source(0), page.studio.source(1)] == running[::-1]
    assert len(opened) == opens  # the camera wasn't opened again
    assert [r["key"] for r in page.layer_list.rows] == [back.key, front.key]
    assert page.editingText == "Editing: 📷 Camera (in front)"
    assert _row(page, back.key)["up"] is False
    page.layer_list.move(back.key, -1)
    assert _kinds(page.studio.scene) == ["camera", "video"]


@needs_vision
def test_the_eye_hides_and_shows_a_layer(qt, studio_page):
    page = studio_page
    _back, front = page.stack.layers
    page.select(front.key)
    page.layer_list.toggle(front.key)
    assert _kinds(page.studio.scene) == ["camera", "-"]
    assert page.studio.source(1) is None and page.studio.source(0) is not None
    assert "hidden" in _row(page, front.key)["text"] and not _row(page, front.key)["visible"]
    assert page.editor.flags["visible"].get() is False  # the Position tab's box agrees
    assert page.editingText == "Editing: 🎞 Video (in front, hidden)"
    page.layer_list.toggle(front.key)
    assert _kinds(page.studio.scene) == ["camera", "video"]


@needs_vision
def test_clicking_the_preview_chooses_the_layer_in_front_there(qt, studio_page):
    page = studio_page
    back, front = page.stack.layers
    qt.wait_for(lambda: front.key in page.studio.boxes() and page.live.current_image(), 20)
    left, top, right, bottom = page.studio.boxes()[front.key]  # the corner layout
    view = (800, 450)
    x0, y0, w, h = page.live.shown_area(view, (1280, 720))

    def click(fx: float, fy: float) -> None:
        page.previewClicked(x0 + fx * w, y0 + fy * h, *view)

    click(0.1, 0.1)
    assert page.stack.chosen == back.key
    click((left + right) / 2, (top + bottom) / 2)
    assert page.stack.chosen == front.key and page.layer_list.rows[0]["chosen"]
    page.pick_face()  # choosing the face to replace: the click is for that
    assert "Click the face" in page.live.status
    click(left + (right - left) * 0.25, top + (bottom - top) * 0.75)
    assert page.stack.chosen == front.key
    assert front.look["replace_face"] is True
    assert front.look["face_target"] == pytest.approx((0.25, 0.75), abs=0.05)


@needs_vision
def test_the_source_tab_and_the_others_edit_the_chosen_layer(qt, studio_page, clip):
    from gui.pages.social.webcam.panels import KINDS

    page = studio_page
    back, front = page.stack.layers
    page.select(back.key)
    assert page.source_panel.code == "camera"
    page.source_panel.kind.set(KINDS["picture"])
    page.source_panel.set_paths([clip])
    page.editor.texts["effect"].set("sepia")
    assert back.source.kind == "picture" and back.source.paths == (clip,)
    assert back.look["effect"] == "sepia"
    assert front.source.kind == "video" and front.look["effect"] == "none"
    page.select(front.key)
    assert page.source_panel.code == "video" and page.source_panel.loop.get() is False
    assert page.editor.texts["effect"].get() == "none"
    page.source_panel.loop.set(True)
    assert front.source.loop is True and back.source.loop is True  # (the picture's own)
    assert _kinds(page.studio.scene) == ["picture", "video"]
    page.tab = 8  # Sound: for the whole video
    assert page.editingText == "These settings are for the whole video, not one layer"


@needs_vision
def test_a_preset_keeps_every_layer(qt, studio_page, clip):
    from gui.kit import capture

    page = studio_page
    _back, front = page.stack.layers
    front.look["effect"] = "noir"
    page.select(front.key)
    saved = capture.snapshot(page)
    page.stack.move(front.key, -1)
    front.look["effect"] = "none"
    page.sources_changed()
    capture.restore(page, saved)
    kinds = [layer.source.kind for layer in page.stack.layers]
    assert kinds == ["camera", "video"] and page.stack.selected.source.paths == (clip,)
    assert page.stack.selected.look["effect"] == "noir"
    assert page.editor.texts["effect"].get() == "noir"
    assert _kinds(page.studio.scene) == ["camera", "video"]


@needs_vision
def test_a_dropped_file_goes_to_a_free_layer_or_the_one_it_was_dropped_on(qt, camera, clip):
    from PySide6.QtCore import QUrl

    page = _fresh(qt)
    page._start()
    cam, _opened = camera
    try:
        qt.wait_for(lambda: page.cameras == [cam], 20)
        back, front = page.stack.layers
        page.load_file(clip)  # the camera works: the empty layer in front takes it
        assert front.source.kind == "video" and page.stack.chosen == front.key
        assert back.source.kind == "camera"
        page.load_file("/pics/still.png")  # both busy: the one in front
        assert front.source.kind == "picture" and front.source.paths == ("/pics/still.png",)
        assert page.dropOnLayer(back.key, [QUrl.fromLocalFile(clip)])  # on the back row
        assert back.source.kind == "video" and page.stack.chosen == back.key
    finally:
        page.on_app_closing()


@needs_vision
def test_a_layer_can_be_added_in_front_and_taken_away(qt, studio_page):
    page = studio_page
    assert not _row(page, page.stack.layers[0].key)["removable"]
    page.layer_list.add()
    assert len(page.stack.layers) == 3 and len(page.layer_list.rows) == 3
    new = page.stack.layers[-1]
    assert page.stack.chosen == new.key and page.layer_list.rows[0]["key"] == new.key
    assert page.layer_list.rows[0]["text"] == "Nothing (empty)"
    assert _kinds(page.studio.scene) == ["camera", "video", "-"]
    assert page.layer_list.rows[0]["removable"]  # ✕ once there are three
    page.layer_list.remove(page.layer_list.rows[0]["key"])
    assert len(page.stack.layers) == 2 and _kinds(page.studio.scene) == ["camera", "video"]


@needs_vision
@pytest.mark.ffmpeg
def test_an_editable_take_is_recorded_then_saved_with_the_look_chosen(qt, studio_page, tmp_path):
    page = studio_page
    page.editor.sticker_vars["party_hat"].set(True)
    page.takes.toggle_record()
    assert page.takes.isRecording
    time.sleep(1.5)
    page.takes.toggle_record()
    qt.wait_for(lambda: page.takes.take is not None, 60)
    assert page.takes.hasTake and "recorded" in page.takes.takeText
    page.live.stop()
    page.studio.stop()  # the live preview isn't needed to save (and keeps the app busy)
    page.editor.texts["effect"].set("vintage")
    out = str(tmp_path / "webcam.mp4")
    page.out_row.set(out)
    page.render()  # Ctrl+S, or "Save the video"
    qt.wait_idle(300)
    assert not qt.messages("error"), qt.messages()
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(1.5, abs=0.5) and (info.width, info.height) == (1280, 720)
    page.takes.discard_take(quiet=True)
    assert not page.takes.hasTake


@needs_vision
def test_reacting_full_screen_records_while_the_video_plays(qt, studio_page):
    page = studio_page
    feeds = page.takes.reactions
    page.takes.react()
    qt.wait_for(lambda: feeds.isOpen, 5)
    assert page.takes.recording is not None
    qt.wait_for(lambda: feeds.video_feed.shown > 3 and feeds.me_feed.shown > 1, 20)
    qt.pump(1.2)
    feeds.close()  # Esc
    assert not feeds.isOpen and page.takes.reaction is None
    qt.wait_for(lambda: page.takes.take is not None, 60)
    assert page.takes.take.length > 0.5
    page.takes.discard_take(quiet=True)

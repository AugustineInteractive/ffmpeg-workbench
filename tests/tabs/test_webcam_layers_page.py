"""Webcam Studio's layer stack on the page: each row says what its layer
shows; ▲ ▼ change the order (one new scene, nothing restarted, the camera
never reopened); 👁 hides and shows; clicking the preview chooses the layer
in front there; the Source tab and every other layer tab edit the chosen
layer; presets keep every layer."""

from __future__ import annotations

import subprocess

import pytest

from core import ffmpeg as ff
from core import packs
from core.webcam import devices

pytestmark = pytest.mark.skipif(not packs.available(), reason="the Vision pack is not installed")

SIZES = ((640, 480), (1280, 720))


@pytest.fixture(scope="module")
def clip(tmp_path_factory) -> str:
    out = str(tmp_path_factory.mktemp("webcam_layers") / "clip.mp4")
    subprocess.run(
        [ff.ffmpeg_path(), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25",
         "-t", "3", "-pix_fmt", "yuv420p", out],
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
    from tabs.social.webcam import tab as page

    monkeypatch.setattr(page, "_find_devices", lambda: ([cam], []))
    return cam, opened


def _kinds(scene) -> list[str]:
    return [layer.source.kind if layer.visible else "-" for layer in scene.layers]


def _readers() -> list[str]:
    import threading

    return [t.name for t in threading.enumerate() if t.name.startswith("Webcam") and t.is_alive()]


@pytest.fixture
def studio_page(ui, camera, clip, tmp_path):
    """The page with the camera at the back (640x480, 15 a second) and the
    clip in front, both running."""
    from core.webcam import stack as st

    cam, _opened = camera
    tab = ui.fresh("Webcam Studio")
    tab._start()
    ui.wait_for(lambda: tab.cameras == [cam], 20)
    back, front = tab.stack.layers
    back.source = st.SourceChoice("camera", camera=cam.label, size="640x480", fps=15)
    front.source = st.SourceChoice("video", paths=(clip,), loop=False)
    tab.sources_changed()
    studio = tab.studio
    ui.wait_for(
        lambda: all(studio.source(i) and studio.source(i).latest()[1] > 2 for i in (0, 1)), 30
    )
    try:
        yield tab
    finally:
        studio.stop()
    assert not _readers()  # (the app may be busy with other programs of its own)


def _row(tab, key: int):
    return next(row for row in tab.layer_list.rows if row.key == key)


def _scenes_during(tab, act) -> list:
    studio = tab.studio
    scenes: list = []
    real = studio.set_scene
    studio.set_scene = lambda scene: (scenes.append(scene), real(scene))[1]
    try:
        act()
    finally:
        studio.set_scene = real
    return scenes


@pytest.mark.gui
def test_each_row_says_what_its_layer_shows_front_first(ui, studio_page, clip):
    from core.webcam import stack as st

    tab = studio_page
    texts = [row.name.cget("text") for row in tab.layer_list.rows]
    assert texts == ["🎞 Video: clip.mp4", "📷 Camera: Test camera (video9)"]
    back, front = tab.stack.layers
    back.source = st.SourceChoice("picture", paths=("/pics/logo.png",))
    front.source = st.SourceChoice("video", paths=("a.mp4", "b.mp4"))
    tab.sources_changed()
    texts = [row.name.cget("text") for row in tab.layer_list.rows]
    assert texts == ["🎞 2 videos", "🖼 Picture: logo.png"]
    front.source = st.SourceChoice("off")
    tab.sources_changed()
    assert tab.layer_list.rows[0].name.cget("text") == "Nothing (empty)"
    tab.select(front.key)
    assert tab.editing.cget("text") == "Editing: Nothing (empty) (in front)"


@pytest.mark.gui
def test_moving_a_layer_makes_one_scene_in_the_new_order_and_restarts_nothing(
    ui, studio_page, camera
):
    tab = studio_page
    _cam, opened = camera
    back, front = tab.stack.layers
    running = [tab.studio.source(0), tab.studio.source(1)]
    opens = len(opened)
    tab.select(back.key)
    scenes = _scenes_during(tab, _row(tab, back.key).up.invoke)
    assert [_kinds(s) for s in scenes] == [["video", "camera"]]  # once, never both the same
    camera_layer = scenes[0].layers[1]
    assert (camera_layer.source.width, camera_layer.source.fps) == (640, 15)
    assert [tab.studio.source(0), tab.studio.source(1)] == running[::-1]
    assert len(opened) == opens  # the camera wasn't opened again
    assert [row.key for row in tab.layer_list.rows] == [back.key, front.key]
    assert tab.editing.cget("text") == "Editing: 📷 Camera (in front)"
    assert str(_row(tab, back.key).up.cget("state")) == "disabled"
    _row(tab, back.key).down.invoke()
    assert _kinds(tab.studio.scene) == ["camera", "video"]


@pytest.mark.gui
def test_the_eye_hides_and_shows_a_layer(ui, studio_page):
    tab = studio_page
    _back, front = tab.stack.layers
    tab.select(front.key)
    _row(tab, front.key).eye.invoke()
    assert _kinds(tab.studio.scene) == ["camera", "-"]
    assert tab.studio.source(1) is None and tab.studio.source(0) is not None
    assert "hidden" in _row(tab, front.key).name.cget("text")
    assert tab.editor.flags["visible"].get() is False  # the Position tab's box agrees
    assert tab.editing.cget("text") == "Editing: 🎞 Video (in front, hidden)"
    _row(tab, front.key).eye.invoke()
    assert _kinds(tab.studio.scene) == ["camera", "video"]


@pytest.mark.gui
def test_clicking_the_preview_chooses_the_layer_in_front_there(ui, studio_page):
    tab = studio_page
    back, front = tab.stack.layers
    ui.wait_for(lambda: front.key in tab.studio.boxes() and tab.live.photo is not None, 20)
    left, top, right, bottom = tab.studio.boxes()[front.key]  # the corner layout
    x0, y0, w, h = tab.live.shown_area((1280, 720))

    def click(fx: float, fy: float) -> None:
        tab.screen.event_generate("<Button-1>", x=round(x0 + fx * w), y=round(y0 + fy * h))
        ui.pump(0.05)

    click(0.1, 0.1)
    assert tab.stack.chosen == back.key
    click((left + right) / 2, (top + bottom) / 2)
    assert tab.stack.chosen == front.key
    assert tab.layer_list.rows[0].name.cget("font").endswith("bold")
    tab.clicks.pick_face()  # choosing the face to replace: the click is for that
    click(left + (right - left) * 0.25, top + (bottom - top) * 0.75)
    assert tab.stack.chosen == front.key
    assert front.look["replace_face"] is True
    assert front.look["face_target"] == pytest.approx((0.25, 0.75), abs=0.05)


@pytest.mark.gui
def test_the_source_tab_and_the_others_edit_the_chosen_layer(ui, studio_page, clip):
    from tabs.kit.webcam_panels import KINDS

    tab = studio_page
    back, front = tab.stack.layers
    tab.select(back.key)
    assert tab.source_panel.code == "camera"
    tab.source_panel.kind.set(KINDS["picture"])
    tab.source_panel.set_paths([clip])
    tab.editor.texts["effect"].set("sepia")
    assert back.source.kind == "picture" and back.source.paths == (clip,)
    assert back.look["effect"] == "sepia"
    assert front.source.kind == "video" and front.look["effect"] == "none"
    tab.select(front.key)
    assert tab.source_panel.code == "video" and tab.source_panel.loop.get() is False
    assert tab.editor.texts["effect"].get() == "none"
    tab.source_panel.loop.set(True)
    assert front.source.loop is True and back.source.loop is True  # (the picture's own)
    assert _kinds(tab.studio.scene) == ["picture", "video"]
    tab.notebook.select(tab.sound)
    ui.pump(0.05)
    assert tab.editing.cget("text") == "These settings are for the whole video, not one layer"


@pytest.mark.gui
def test_a_preset_keeps_every_layer(ui, studio_page, clip):
    from tabs.kit import settings_capture as sc

    tab = studio_page
    _back, front = tab.stack.layers
    front.look["effect"] = "noir"
    tab.select(front.key)
    saved = sc.snapshot(tab)
    tab.stack.move(front.key, -1)
    front.look["effect"] = "none"
    tab.sources_changed()
    sc.restore(tab, saved)
    kinds = [layer.source.kind for layer in tab.stack.layers]
    assert kinds == ["camera", "video"] and tab.stack.selected.source.paths == (clip,)
    assert tab.stack.selected.look["effect"] == "noir"
    assert tab.editor.texts["effect"].get() == "noir"
    assert _kinds(tab.studio.scene) == ["camera", "video"]
    from tabs.kit import reorder

    spots = {str(spot.combo.cget("textvariable")) for spot in reorder.SPOTS.values()}
    for var in (tab.source_panel.kind, tab.layout_var, tab.canvas_var):
        assert str(var) in spots  # their drop-downs have the ⇅


@pytest.mark.gui
def test_a_dropped_file_goes_to_a_free_layer_or_the_one_it_was_dropped_on(ui, camera, clip):
    tab = ui.fresh("Webcam Studio")
    tab._start()
    cam, _opened = camera
    ui.wait_for(lambda: tab.cameras == [cam], 20)
    back, front = tab.stack.layers
    tab.load_file(clip)  # the camera works: the empty layer in front takes it
    assert front.source.kind == "video" and tab.stack.chosen == front.key
    assert back.source.kind == "camera"
    tab.load_file("/pics/still.png")  # both busy: the one in front
    assert front.source.kind == "picture" and front.source.paths == ("/pics/still.png",)
    tab.studio.stop()


@pytest.mark.gui
def test_a_layer_can_be_added_in_front_and_taken_away(ui, studio_page):
    tab = studio_page
    tab.layer_list.add_button.invoke()
    assert len(tab.stack.layers) == 3 and len(tab.layer_list.rows) == 3
    new = tab.stack.layers[-1]
    assert tab.stack.chosen == new.key and tab.layer_list.rows[0].key == new.key
    assert tab.layer_list.rows[0].name.cget("text") == "Nothing (empty)"
    assert _kinds(tab.studio.scene) == ["camera", "video", "-"]
    assert tab.layer_list.rows[0].remove.winfo_manager() == "pack"  # ✕ once there are three
    tab.layer_list.rows[0].remove.invoke()
    assert len(tab.stack.layers) == 2 and _kinds(tab.studio.scene) == ["camera", "video"]
    assert tab.layer_list.rows[0].remove.winfo_manager() == ""

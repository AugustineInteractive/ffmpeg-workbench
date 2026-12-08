"""Webcam Studio's layer stack (core/webcam/stack.py): what each layer is
called, moving, hiding, adding and removing layers, where a dropped file
goes, keeping it all in a preset, and finding the layer under a click."""

from __future__ import annotations

import pytest

from core.webcam import names
from core.webcam import stack as st


def _stack(*sources: st.SourceChoice) -> st.Stack:
    return st.Stack([st.Layer(i, s) for i, s in enumerate(sources, start=1)])


CAM = st.SourceChoice("camera", camera="HD Webcam (video0)")
VIDEO = st.SourceChoice("video", paths=("/clips/holiday.mp4",))
PICTURE = st.SourceChoice("picture", paths=("/pics/logo.png",))
NOTHING = st.SourceChoice("off")


@pytest.mark.parametrize(
    "source, said",
    [
        (CAM, ("camera", "HD Webcam (video0)")),
        (VIDEO, ("video", "holiday.mp4")),
        (st.SourceChoice("video", paths=("a.mp4", "b.mp4", "c.mp4")), ("videos", "3")),
        (PICTURE, ("picture", "logo.png")),
        (st.SourceChoice("video"), ("video", "")),
        (NOTHING, ("off", "")),
        (st.SourceChoice("off", paths=("/clips/old.mp4",)), ("off", "")),
    ],
)
def test_each_layer_says_what_it_shows(source, said):
    assert st.describe(source) == said


def test_long_names_are_shortened_keeping_their_end():
    name = "a very long recording name from last summer.mp4"
    cut = st.short(name, 24)
    assert len(cut) == 24 and cut.endswith(".mp4") and "…" in cut
    assert st.short("short.mp4", 24) == "short.mp4"


def test_the_new_stack_is_a_camera_with_an_empty_layer_in_front():
    stack = st.Stack()
    back, front = stack.layers
    assert (back.source.kind, front.source.kind) == ("camera", "off")
    assert stack.chosen == back.key and not front.shown
    assert [layer.key for layer in stack.front_first()] == [front.key, back.key]
    assert stack.where(front.key) == "front" and stack.where(back.key) == "back"


def test_moving_a_layer_takes_everything_about_it_along():
    stack = _stack(CAM, VIDEO, PICTURE)
    stack.get(1).look["effect"] = "sepia"
    assert not stack.can_move(3, 1) and not stack.move(3, 1)  # already in front
    assert stack.move(1, 1)
    assert [la.source.kind for la in stack.layers] == ["video", "camera", "picture"]
    assert stack.get(1).look["effect"] == "sepia" and stack.where(1) == "middle"
    assert stack.move(1, 1) and stack.where(1) == "front"
    assert stack.move(1, -2) and stack.where(1) == "back"


def test_hiding_and_showing():
    stack = _stack(CAM, VIDEO)
    assert stack.get(2).shown
    assert stack.toggle(2) is False and not stack.get(2).shown
    assert stack.toggle(2) is True and stack.get(2).shown
    assert not _stack(NOTHING).get(1).shown  # nothing to show, whatever its eye says


def test_layers_can_be_added_and_removed_but_not_past_the_limits():
    stack = _stack(CAM)
    added = [stack.add() for _ in range(st.MOST_LAYERS + 1)]
    assert len(stack.layers) == st.MOST_LAYERS and added[-1] is None
    newest = stack.layers[-1]
    assert stack.chosen == newest.key and newest.look["size"] < 1  # small, so it shows
    assert len({la.key for la in stack.layers}) == st.MOST_LAYERS
    stack.remove(newest.key)
    assert stack.chosen == stack.layers[-1].key  # the one under it
    for layer in list(stack.layers[1:]):
        assert stack.remove(layer.key)
    assert not stack.remove(stack.layers[0].key)  # never the last one


def test_a_layout_places_the_back_layers_and_leaves_the_others():
    stack = _stack(CAM, VIDEO, PICTURE)
    stack.get(3).look.update(x=0.1, size=0.2)
    stack.lay_out(names.LAYOUTS["side"])
    assert (stack.get(1).look["x"], stack.get(2).look["x"]) == (0.25, 0.75)
    assert (stack.get(3).look["x"], stack.get(3).look["size"]) == (0.1, 0.2)


@pytest.mark.parametrize(
    "sources, camera_works, goes_to",
    [
        ((CAM, NOTHING), True, 2),  # the camera stays; the empty layer in front takes it
        ((CAM, NOTHING), False, 1),  # no camera found: the camera layer takes it
        ((VIDEO, NOTHING), True, 2),
        ((NOTHING, NOTHING), True, 1),
        ((VIDEO, PICTURE), True, 2),  # every layer busy: the one in front
    ],
)
def test_where_a_dropped_file_goes(sources, camera_works, goes_to):
    assert _stack(*sources).for_file("x.mp4", camera_works).key == goes_to


def test_the_stack_is_kept_whole_and_read_back():
    stack = _stack(CAM, VIDEO)
    stack.get(2).look.update(effect="noir", stickers=("crown",), custom=(("s.png", "eyes", 2.0),))
    stack.get(1).look["visible"] = False
    stack.select(2)
    import json

    back = st.Stack.from_state(json.loads(json.dumps(stack.state())))
    assert [la.source for la in back.layers] == [CAM, VIDEO]
    assert back.selected.source == VIDEO
    assert back.get(2).look["stickers"] == ("crown",)
    assert back.get(2).look["custom"] == (("s.png", "eyes", 2.0),)
    assert back.get(2).look["effect"] == "noir" and back.get(1).look["visible"] is False


@pytest.mark.parametrize(
    "state",
    [{}, {"layers": "nonsense"}, {"layers": [1, None]}, {"layers": [{"source": {"kind": "?"}}]}],
)
def test_a_damaged_preset_gives_a_usable_stack(state):
    stack = st.Stack.from_state(state)
    assert stack.layers and stack.selected in stack.layers


def test_a_click_chooses_the_frontmost_shown_layer_there():
    stack = _stack(VIDEO, PICTURE)
    boxes = {1: (0.0, 0.0, 1.0, 1.0), 2: (0.66, 0.62, 0.98, 0.94)}
    assert st.hit(stack, boxes, 0.8, 0.8) == 2
    assert st.hit(stack, boxes, 0.2, 0.2) == 1
    stack.toggle(2)
    assert st.hit(stack, boxes, 0.8, 0.8) == 1  # hidden: clicks go through it
    assert st.hit(_stack(NOTHING), {}, 0.5, 0.5) is None
    # not drawn yet: where its settings put it
    small = _stack(VIDEO, PICTURE)
    small.get(2).look.update(x=0.8, y=0.8, size=0.2, height=0.0)
    assert st.hit(small, {}, 0.85, 0.85) == 2 and st.hit(small, {}, 0.5, 0.5) == 1


def test_a_picture_is_fitted_in_the_middle_of_the_preview():
    assert st.fitted(640, 360, 1280, 720) == (0, 0, 640, 360)
    left, top, w, h = st.fitted(640, 360, 1080, 1920)  # a vertical video: bars at the sides
    assert (top, h) == (0, 360) and w == pytest.approx(202.5) and left == pytest.approx(218.75)


def test_the_scene_has_every_layer_in_order_with_its_key():
    pytest.importorskip("numpy")
    from core.webcam import devices

    cam = devices.Camera("/dev/video0", "HD Webcam (video0)", ((1280, 720),), True, 5000.0)
    stack = _stack(CAM, VIDEO, NOTHING)
    stack.get(2).restart = 3
    stack.move(1, 1)
    scene = st.scene_of(stack, [cam], st.Canvas(1920, 1080, 25))
    assert [layer.key for layer in scene.layers] == [2, 1, 3]
    video, camera, empty = scene.layers
    assert camera.source.camera == cam and camera.source.paths == ()
    assert video.source.restart == 3 and video.source.paths == VIDEO.paths
    assert not empty.visible  # "Nothing" is never drawn
    assert (scene.width, scene.height, scene.fps) == (1920, 1080, 25)
    other = st.SourceChoice("camera", camera="unplugged")
    assert st.spec_of(st.Layer(9, other), [cam]).camera == cam  # gone: the first one found

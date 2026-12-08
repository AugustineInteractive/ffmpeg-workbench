"""Privacy Blur on the Qt window: regions drawn, moved and resized on the picture
(through the editor, and with the mouse on the window itself), presets, ovals,
followed regions moved by hand, and real renders."""

from __future__ import annotations

import subprocess

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def _settle(qt) -> None:
    """The previews the last changes asked for, made (none left running at the end)."""
    qt.pump(0.5)
    qt.wait_idle()


def _luma(path: str, at: float, crop: str) -> int:
    return subprocess.run(
        [ff.ffmpeg_path(), "-v", "error", "-ss", str(at), "-i", path, "-frames:v", "1",
         "-vf", f"crop={crop},format=gray,scale=1:1", "-f", "rawvideo", "-"],
        capture_output=True, check=True,
    ).stdout[0]  # fmt: skip


def _fresh(qt, media):
    page = qt.open("region_blur")
    page.load_file(media["h264"])
    page.set_step_state({"regions": []})
    qt.wait_for(lambda: page._info is not None, 10)
    return page


def test_the_page_shows_its_settings(qt):
    qt.open("region_blur")
    texts = qt.texts("region_blur")
    assert "Add a preset region…" in texts and "Follow it (motion tracking)" in texts


def test_no_region_says_so(qt, media):
    page = _fresh(qt, media)
    page.render()
    assert qt.messages("warning")


def test_a_preset_adds_a_region_and_the_box_resets(qt, media):
    page = _fresh(qt, media)
    page.preset_var.set(page.lists["presets"][1])  # Face (centre)
    assert len(page.regions) == 1 and page.chosen == 0
    assert page.preset_var.get() == page.lists["presets"][0]  # "Add a preset region…" again
    assert page.rows[0].startswith("1. Blur")


def test_drawing_moving_and_resizing(qt, media):
    page = _fresh(qt, media)
    ed = page.editor
    ed.press(128, 72, 8)  # 1280x720: draw from 10%, 10% ...
    ed.drag_to(512, 360)  # ... to 40%, 50%
    assert ed.boxes[-1]["tone"] == "white"  # the box being drawn
    ed.release()
    assert len(page.regions) == 1
    r = page.regions[0]
    assert (r.x, r.y, r.w, r.h) == pytest.approx((0.1, 0.1, 0.3, 0.4))
    x, y, w, h = ed.on_canvas(r)
    ed.press(x + w, y + h / 2, 8)  # the right edge
    ed.drag_to(x + w + 64, y + h / 2 + 30)
    ed.release()
    assert r.w == pytest.approx(0.35) and (r.y, r.h) == pytest.approx((0.1, 0.4))
    x, y, w, h = ed.on_canvas(r)
    ed.press(x + w / 2, y + h / 2, 8)  # inside: move
    ed.drag_to(x + w / 2 - 64, y + h / 2 - 36)
    ed.release()
    assert (r.x, r.y) == pytest.approx((0.05, 0.05)) and r.w == pytest.approx(0.35)
    assert len(page.regions) == 1  # moving didn't draw a new region
    ed.press(10, 700, 8)  # a tiny drag on empty picture adds nothing
    ed.drag_to(12, 702)
    ed.release()
    assert len(page.regions) == 1


def test_another_region_is_chosen_by_a_click_inside(qt, media):
    from core.ops.region_blur import Region

    page = _fresh(qt, media)
    page._add(Region(0.1, 0.1, 0.2, 0.2))
    page._add(Region(0.6, 0.6, 0.2, 0.2))
    assert page.chosen == 1
    ed = page.editor
    x, y, w, h = ed.on_canvas(page.regions[0])
    ed.press(x + w / 2, y + h / 2, 8)
    ed.release()
    assert page.chosen == 0
    assert ed.boxes[-1]["selected"] and ed.boxes[-1]["label"] == "1"  # drawn on top
    page.remove()
    assert len(page.regions) == 1 and page.chosen == 0


def test_the_mouse_on_the_picture_draws_a_region(qt, media):
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtTest import QTest

    page = _fresh(qt, media)
    qt.wait_for(lambda: page.preview.current_image() is not None, 20)
    overlay = next(it for it in qt.items(qt.item("region_blur")) if it.objectName() == "boxOverlay")
    qt.pump(0.2)
    scale = overlay.property("scaleBy")
    ox, oy = overlay.property("offX"), overlay.property("offY")

    def at(fx: float, fy: float) -> QPoint:
        p = overlay.mapToScene(QPointF(ox + fx * 1280 * scale, oy + fy * 720 * scale))
        return QPoint(round(p.x()), round(p.y()))

    window = qt.root
    QTest.mousePress(
        window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at(0.2, 0.2)
    )
    for step in range(1, 11):
        QTest.mouseMove(window, at(0.2 + step * 0.03, 0.2 + step * 0.04))
        qt.pump(0.01)
    QTest.mouseRelease(
        window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at(0.5, 0.6)
    )
    qt.pump(0.1)
    assert len(page.regions) == 1
    r = page.regions[0]
    assert (r.x, r.y, r.w, r.h) == pytest.approx((0.2, 0.2, 0.3, 0.4), abs=0.01)


def test_a_followed_region_moved_by_hand_moves_its_path(qt, media):
    from core.ops.region_blur import Region

    page = _fresh(qt, media)
    page._add(Region(0.4, 0.4, 0.2, 0.2))
    r = page.regions[0]
    r.track = [[0.0, 0.5, 0.5, 0.2, 0.2], [2.0, 0.6, 0.5, 0.2, 0.2]]
    page._relist(0)
    assert page.tracked and page.editor.boxes[-1]["label"].startswith("1 ")
    ed = page.editor
    x, y, w, h = ed.on_canvas(r)
    ed.press(x + w / 2, y + h / 2, 8)
    ed.drag_to(x + w / 2 + 128, y + h / 2)  # 10% to the right
    ed.release()
    assert [p[1] for p in r.track] == pytest.approx([0.6, 0.7])
    page.unfollow()
    assert not r.track and not page.tracked


def test_shape_and_kind_belong_to_each_region(qt, media):
    from core.ops.region_blur import Region, Shape
    from gui.pages.visuals.region_blur.page import KIND_LABELS

    page = _fresh(qt, media)
    page.kind_var.set(KIND_LABELS["box"])
    page.shape_box.value = Shape.OVAL
    page._add(Region(0.6, 0.6, 0.3, 0.3))  # as a drag on the picture does
    assert page.regions[0].shape == "oval" and page.regions[0].kind == "box"
    page._add(Region(0.1, 0.1, 0.2, 0.2))
    page.shape_box.value = Shape.RECT  # the chosen region (the second) changes at once
    page.kind_var.set(KIND_LABELS["pixelate"])
    assert page.regions[1].shape == "rect" and page.regions[1].kind == "pixelate"
    page.choose(0)  # choosing the first shows its own
    assert page.shape_box.value is Shape.OVAL and page.kind_var.get() == KIND_LABELS["box"]
    assert page.step_state()["regions"][0]["shape"] == "oval"


def test_from_here_and_to_here(qt, media):
    from core.ops.region_blur import Region

    page = _fresh(qt, media)
    page._add(Region(0.1, 0.1, 0.2, 0.2))
    page.pos_var.set(1.5)
    page.mark_in()
    page.pos_var.set(3.0)
    page.mark_out()
    r = page.regions[0]
    assert (r.start, r.end) == pytest.approx((1.5, 3.0))
    assert page.scrub.position == pytest.approx(3.0)
    page.window.end.var.set("1")  # before the start: refused, with a sentence
    page.apply_edit()
    assert qt.messages("warning") and r.end == pytest.approx(3.0)


@pytest.mark.ffmpeg
def test_regions_rendered(qt, media, tmp_path):
    from core.ops.region_blur import Region

    page = _fresh(qt, media)
    page.set_step_state(
        {
            "regions": [
                vars(Region(0.05, 0.05, 0.3, 0.3, "blur")),
                vars(Region(0.6, 0.6, 0.3, 0.3, "box")),
                vars(Region(0.6, 0.05, 0.3, 0.3, "pixelate", start=1.0)),
            ]
        }
    )
    out = str(tmp_path / "blur.mp4")
    page.out_row.set(out)
    page.result_var.set(True)
    assert page.preview._vf  # the preview shows the result
    page.result_var.set(False)
    page.render()
    qt.wait_idle()
    _settle(qt)
    assert not qt.messages("error")
    assert _luma(out, 1.0, "4:4:1000:600") < 20  # inside the black box (1280x720 source)


@pytest.mark.ffmpeg
def test_an_oval_box(qt, media, tmp_path):
    from core.ops.region_blur import Region, Shape
    from gui.pages.visuals.region_blur.page import KIND_LABELS

    page = _fresh(qt, media)
    page.kind_var.set(KIND_LABELS["box"])
    page.shape_box.value = Shape.OVAL
    page._add(Region(0.6, 0.6, 0.3, 0.3))
    out = str(tmp_path / "blur_oval.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    page.set_step_state({"regions": []})
    page.shape_box.value = Shape.RECT
    page.kind_var.set(KIND_LABELS["blur"])
    _settle(qt)
    assert not qt.messages("error")
    assert _luma(out, 1.0, "4:4:1146:434") > 100 and _luma(out, 1.0, "4:4:958:538") < 20


@pytest.mark.skipif(
    not __import__("core.packs", fromlist=["available"]).available(),
    reason="the Vision pack is not installed",
)
def test_a_region_is_followed(qt, media):
    from core.ops.region_blur import Region

    page = _fresh(qt, media)
    page._add(Region(0.3, 0.15, 0.4, 0.4))
    page.follow()
    qt.wait_idle()
    assert len(page.regions[0].track) >= 2

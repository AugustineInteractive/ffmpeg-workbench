"""The Text Blurrer on the Qt window: finds the text on a dropped video by itself,
a click on a box chooses it (and a second click leaves it), the preview shows the
result, a box can be drawn by hand or resized, the quick fill and the extra time
work, and the render hides what was chosen."""

from __future__ import annotations

import os
import subprocess

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def _settle(qt) -> None:
    """The previews the last changes asked for, made (none left running at the end)."""
    qt.pump(0.5)
    qt.wait_idle()


@pytest.fixture(scope="module")
def words(tmp_path_factory):
    """A moving picture with a 'handle' (bars for letters) along the bottom."""
    src = str(tmp_path_factory.mktemp("tb") / "words.mp4")
    letters = ",".join(
        f"drawbox=x={40 + i * 22}:y=300:w=12:h=34:color=white:t=fill" for i in range(12)
    )
    subprocess.run(
        [
            ff.ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
            "-i", "mandelbrot=s=640x360:r=25:start_scale=1.5:end_scale=0.05", "-t", "6",
            "-vf", f"{letters},format=yuv420p", "-c:v", "libx264", "-preset", "ultrafast", src,
        ],
        check=True,
    )  # fmt: skip
    return src


def _frame(path: str, at: float, vf: str) -> bytes:
    return subprocess.run(
        [ff.ffmpeg_path(), "-v", "error", "-ss", str(at), "-i", path, "-frames:v", "1",
         "-vf", vf, "-f", "rawvideo", "-"],
        capture_output=True, check=True,
    ).stdout  # fmt: skip


def _click(page, x: float, y: float) -> None:
    page.picker.press(x, y, 8)
    page.picker.release()


def _handle(qt, page, words):
    """The bars along the bottom, found (none chosen yet)."""
    from core import tasks

    page.load_file(words)
    qt.wait_for(
        lambda: (
            page.src_row.path == words
            and tasks.busy() == 0
            and any(it.sure and it.textlike and it.y > 0.7 for it in page.items)
        ),
        timeout=60,
    )
    for it in page.items:
        it.chosen = False
    page.found.relist()
    return next(it for it in page.items if it.sure and it.textlike and it.y > 0.7)


def test_the_page_shows_its_settings(qt):
    qt.open("text_blur")
    texts = qt.texts("text_blur")
    assert "Blur (quick)" in texts and "Choose all" in texts


@pytest.mark.ffmpeg
def test_finds_clicks_and_blurs(qt, words, tmp_path):
    page = qt.open("text_blur")
    handle = _handle(qt, page, words)
    assert "1" in page.status and page.statusTone == "ok"
    assert any(r["index"] == page.items.index(handle) for r in page.found.rows)
    x, y, w, h = page.picker.on_canvas(handle)
    page.picker.hover(x + w / 2, y + h / 2)
    assert page.picker.hovered == page.items.index(handle)
    hovered = next(b for b in page.picker.boxes if b.get("tip"))
    assert hovered["tip"] == "Click to blur"
    _click(page, x + w / 2, y + h / 2)
    assert handle.chosen and len(page._regions()) == 1
    assert page.preview._vf  # the preview shows it hidden
    _click(page, x + w / 2, y + h / 2)  # again: un-blur
    assert not handle.chosen and page._regions() == []
    _click(page, x + w / 2, y + h / 2)
    out = str(tmp_path / "blurred.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    _settle(qt)
    assert not qt.messages("error")
    assert ff.probe(out, use_cache=False).duration == pytest.approx(6.0, abs=0.2)


@pytest.mark.ffmpeg
def test_a_box_drawn_by_hand_is_chosen_and_resized(qt, words):
    page = qt.open("text_blur")
    page.load_file(words)
    qt.wait_for(lambda: page._info is not None, 10)
    before = len(page.items)
    page.picker.press(64, 36, 8)
    page.picker.drag_to(192, 90)
    page.picker.release()
    mine = [it for it in page.items if it.by_hand]
    assert len(page.items) == before + 1 and len(mine) == 1 and mine[0].chosen
    it = mine[0]
    assert (it.x, it.y, it.w, it.h) == pytest.approx((0.1, 0.1, 0.2, 0.15))
    x, y, w, h = page.picker.on_canvas(it)
    page.picker.press(x + w, y + h, 8)  # its bottom-right corner
    page.picker.drag_to(x + w + 64, y + h + 36)
    page.picker.release()
    assert (it.w, it.h) == pytest.approx((0.3, 0.25)) and (it.x, it.y) == pytest.approx((0.1, 0.1))
    page.set_step_state({"items": []})


def test_not_a_video_says_so(qt, media):
    page = qt.open("text_blur")
    assert not page.load_file(media["mp3"])  # a drop of audio isn't taken
    page.src_var.set(media["mp3"])
    page.src_row.flush()
    assert "picture" in page.status and page.statusTone == "bad"


def test_nothing_chosen_says_so(qt, media):
    page = qt.open("text_blur")
    page.load_file(media["h264"])
    page.set_step_state({"items": []})
    page.render()
    assert qt.messages("warning")


def test_choose_all_and_less_certain(qt, media):
    page = qt.open("text_blur")
    page.load_file(media["h264"])
    page.set_step_state(
        {
            "items": [
                {"x": 0.1, "y": 0.1, "w": 0.2, "h": 0.1, "start": 0, "end": None,
                 "textlike": True, "sure": True, "by_hand": False, "chosen": False},
                {"x": 0.5, "y": 0.5, "w": 0.2, "h": 0.1, "start": 0, "end": None,
                 "textlike": False, "sure": False, "by_hand": False, "chosen": False},
            ]
        }
    )  # fmt: skip
    assert len(page.found.rows) == 1 and "(1)" in page.found.maybeText
    page.found.maybe_var.set(True)
    assert len(page.found.rows) == 2
    page.found.choose_all(True)
    assert all(it.chosen for it in page.items)
    page.found.tick(0, False)
    assert [it.chosen for it in page.items] == [False, True]
    page.found.maybe_var.set(False)
    page.set_step_state({"items": []})


def test_the_cover_needs_a_picture_or_words(qt, media):
    page = qt.open("text_blur")
    page.load_file(media["h264"])
    item = {"x": 0.1, "y": 0.1, "w": 0.2, "h": 0.1, "start": 0.0, "end": None,
            "textlike": True, "sure": True, "by_hand": True, "chosen": True}  # fmt: skip
    page.set_step_state({"items": [item]})
    page.cover.cover_var.set(True)
    page.render()
    assert qt.messages("warning")
    page.cover.cover_var.set(False)
    page.set_step_state({"items": []})


@pytest.mark.ffmpeg
def test_extra_time(qt, media, tmp_path):
    from gui.pages.visuals.text_blur.items import Hide

    page = qt.open("text_blur")
    page.load_file(media["h264"])
    qt.wait_for(lambda: page._info is not None, 10)
    item = {"x": 0.1, "y": 0.1, "w": 0.2, "h": 0.1, "start": 2.0, "end": 3.0,
            "textlike": True, "sure": True, "by_hand": True, "chosen": True}  # fmt: skip
    page.set_step_state({"items": [item]})
    page.kind.value = Hide.BOX
    assert not page.strengthOn
    assert [(r.start, r.end) for r in page._regions()] == [(2.0, 3.0)]
    page.timing.var.set(0.5)
    assert [(r.start, r.end) for r in page._regions()] == [(1.5, 3.5)]
    out = str(tmp_path / "tb_time.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    page.timing.var.set(0.0)
    page.kind.value = Hide.BLUR
    page.set_step_state({"items": []})
    _settle(qt)
    assert not qt.messages("error")

    def luma(at):
        return _frame(out, at, "crop=4:4:254:106,format=gray,scale=1:1")[0]

    assert luma(1.2) > 100 and luma(1.7) < 20 and luma(3.3) < 20 and luma(3.8) > 100


def _letters_gone(src: str, out: str) -> tuple[float, float]:
    """How much the bars' strip differs from the picture just above it, before
    and after (the letters are white bars on a darker moving picture)."""

    def contrast(path: str) -> float:
        bars = _frame(path, 3, "crop=264:30:40:302,format=gray")
        above = _frame(path, 3, "crop=264:30:40:262,format=gray")
        return abs(sum(bars) / len(bars) - sum(above) / len(above))

    return contrast(src), contrast(out)


@pytest.mark.ffmpeg
def test_quick_fill_removes_the_letters(qt, words, tmp_path):
    from gui.pages.visuals.text_blur.items import Hide

    page = qt.open("text_blur")
    _handle(qt, page, words).chosen = True
    page.kind.value = Hide.FILL
    assert page.kindNote
    qt.wait_for(lambda: not page.letters.missing(), 60)
    regions = page._regions()
    assert regions and all(r.mask and os.path.isfile(r.mask) for r in regions)
    out = str(tmp_path / "filled.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle()
    page.kind.value = Hide.BLUR
    before, after = _letters_gone(words, out)
    assert after < before / 3, (before, after)


@pytest.mark.skipif(
    __import__("core.packs", fromlist=["available"]).available(),
    reason="only without the Vision pack",
)
def test_best_removal_without_the_pack_falls_back(qt, media):
    from gui.pages.visuals.text_blur.items import Hide

    page = qt.open("text_blur")
    page.kind.value = Hide.REMOVE
    assert qt.messages("error")  # why it can't
    assert page.kind.value == Hide.FILL
    page.kind.value = Hide.BLUR


@pytest.mark.skipif(
    not __import__("core.packs", fromlist=["available"]).available(),
    reason="the Vision pack is not installed",
)
def test_best_removal_rebuilds_the_picture(qt, words, tmp_path):
    from gui.pages.visuals.text_blur.items import Hide

    page = qt.open("text_blur")
    _handle(qt, page, words).chosen = True
    page.kind.value = Hide.REMOVE
    qt.wait_for(lambda: not page.letters.missing() and bool(page.letters.patches), 60)
    assert page.preview.make_frame is not None
    png = page.preview.make_frame(words, 3.0, 320, 180)
    assert png and png.startswith(b"\x89PNG")
    assert not page.cover.cover_var.get() and not page.cover.allowed
    out = str(tmp_path / "removed.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle(timeout=300)
    page.kind.value = Hide.BLUR
    assert ff.probe(out, use_cache=False).duration == pytest.approx(6.0, abs=0.3)
    before, after = _letters_gone(words, out)
    assert after < before / 3, (before, after)

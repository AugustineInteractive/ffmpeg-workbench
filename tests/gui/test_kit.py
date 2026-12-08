"""The Qt window's shared parts: Vars, time fields, choices, the countdown."""

from __future__ import annotations

import enum

import pytest

pytestmark = [pytest.mark.qt]


def test_a_var_set_on_a_worker_lands_on_the_window_thread(qt):
    import threading

    from gui.kit.var import StringVar

    v = StringVar("a")
    seen: list[str] = []
    v.trace_add("write", lambda *_: seen.append(threading.current_thread().name))
    t = threading.Thread(target=lambda: v.set("b"))
    t.start()
    t.join()
    qt.wait_for(lambda: v.get() == "b", 5)
    assert seen == [threading.main_thread().name]


def test_moments_and_spans():
    from gui.kit.time_fields import Moment, Span

    m = Moment("1:02.5")
    assert m.seconds() == pytest.approx(62.5)
    m.var.set("nonsense")
    with pytest.raises(ValueError, match="isn't a time"):
        m.seconds(name="Start")
    s = Span(start="10", end="")
    assert s.span() == (10.0, None)
    s.end.var.set("5")
    with pytest.raises(ValueError, match="after the start"):
        s.span()


def test_a_choice_box_keeps_its_value_whatever_the_label():
    from gui.kit.widgets import ChoiceBox

    class Fruit(enum.Enum):
        APPLE = "apple"
        PEAR = "pear"

    box = ChoiceBox({Fruit.APPLE: "Apple", Fruit.PEAR: "Pear"}, Fruit.PEAR)
    assert box.value is Fruit.PEAR
    box.relabel(Fruit.PEAR, "Pear (ripe)")
    assert box.value is Fruit.PEAR and "Pear (ripe)" in box.property("labels")


def test_a_countdown_acts_or_is_called_off(qt):
    from gui.kit.popups import Countdown, popups

    done: list[str] = []
    c = Countdown(
        title="T",
        message=lambda s: f"{s}",
        now_label="Now",
        seconds=1,
        on_done=lambda: done.append("done"),
        on_cancel=lambda: done.append("off"),
    )
    assert c in popups.shown
    qt.wait_for(lambda: done == ["done"], 5)
    assert c not in popups.shown
    c2 = Countdown(
        title="T",
        message=lambda s: f"{s}",
        now_label="Now",
        seconds=30,
        on_done=lambda: done.append("done"),
        on_cancel=lambda: done.append("off"),
    )
    c2.cancel()
    assert done == ["done", "off"]


def test_keyframes_start_where_the_overlay_is_and_follow_edits(qt):
    from core import keyframes as kf
    from gui.kit.keyframes import KeyframePanel

    edits: list[int] = []
    panel = KeyframePanel(
        here=lambda: 2.0, start=lambda: kf.Key(0, 10, 20), on_change=lambda: edits.append(1)
    )
    panel.on_var.set(True)
    assert panel.active and panel.key_list[0].x == 10
    panel.add_here()
    assert [k.t for k in panel.key_list] == [0, 2.0]
    panel.vars["x"].set("55")
    panel.apply()
    assert panel.key_list[panel.property("chosen")].x == 55
    panel.remove()
    assert len(panel.key_list) == 1 and edits


def test_a_box_drags_from_an_edge_and_moves_from_inside():
    from gui.kit.boxes import BoxDrag

    d = BoxDrag()
    assert d.begin((100, 100, 200, 100), 300, 150, grab=8, bounds=(640, 360)) == "r"
    assert d.to(340, 170) == (100, 100, 240, 100)  # only the right edge moved
    assert d.begin((100, 100, 200, 100), 200, 150, grab=8, bounds=(640, 360)) == "move"
    assert d.to(600, 150) == (440, 100, 200, 100)  # kept inside the picture


def test_a_drop_down_in_the_persons_order_starts_on_their_top_choice(qt):
    from core import dropdown_order as order
    from gui.pages.audio.replacer import modes

    page = qt.open("replacer")
    orders = qt.shell.property("orders")
    var = page.mode_var
    assert var.order_key == order.key("replacer", "mode_var")
    shown = list(modes().values())
    wanted = [shown[2], shown[0], shown[1], shown[3]]
    orders.save(var, wanted, shown)
    try:
        assert orders.arranged(var, shown) == wanted
        assert orders.top(var, shown) == shown[2]
    finally:
        orders.forget(var)
    assert orders.arranged(var, shown) == shown


def test_an_error_gets_a_window_with_its_details(qt):
    from gui.kit.crash import Crash, show_crash
    from gui.kit.popups import popups

    show_crash("Unexpected error", "Something went wrong", "Traceback: boom")
    crash = next((p for p in popups.shown if isinstance(p, Crash)), None)
    assert crash is not None and crash.property("details") == "Traceback: boom"
    crash.close()
    assert crash not in popups.shown


def test_closing_asks_when_jobs_are_still_running(qt):
    import threading

    from core.queue_manager import RenderQueueManager

    release = threading.Event()

    def long(progress_cb, cancel_fn) -> int:
        release.wait(20)
        return 0

    RenderQueueManager.get_instance().enqueue("long", work=long)
    qt.wait_for(lambda: bool(RenderQueueManager.get_instance().active_tasks()), 10)
    qt.answer(1)  # no, keep it open
    assert qt.shell.mayClose() is False
    assert any("still running" in m.lower() for m in qt.messages("question"))
    release.set()

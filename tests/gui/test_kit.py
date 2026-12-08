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

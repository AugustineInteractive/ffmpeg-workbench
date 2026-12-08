"""gui/kit/widgets.py: drop-downs of enum members, colours."""

from __future__ import annotations

import enum

import pytest

from gui.kit.widgets import ChoiceBox, ColourBox, normal_colour


class Speed(enum.Enum):
    SLOW = "slow"
    FAST = "fast"


def test_a_choice_box_stores_members_not_labels():
    box = ChoiceBox({Speed.SLOW: "Slow", Speed.FAST: "Fast"}, Speed.SLOW)
    assert box.value is Speed.SLOW
    box._text.set("Fast")  # the person picked it in the drop-down
    assert box.value is Speed.FAST
    box.value = Speed.SLOW
    assert box._text.get() == "Slow"


def test_a_choice_box_refuses_ambiguous_labels():
    with pytest.raises(ValueError, match="share a label"):
        ChoiceBox({Speed.SLOW: "Same", Speed.FAST: "Same"}, Speed.SLOW)


def test_colours_are_normalised():
    assert normal_colour("#abc") == "#AABBCC"
    assert normal_colour("ff8800") == "#FF8800"
    with pytest.raises(ValueError):
        normal_colour("not a colour")


def test_a_colour_box_reports_a_pick():
    heard: list[str] = []
    box = ColourBox("#000000", on_change=heard.append)
    box.pick("#ff0000")
    assert box.colour == "#FF0000" and box.rgb == "FF0000" and heard == ["#FF0000"]
    box.set("#00ff00")  # set by the page: no report
    assert heard == ["#FF0000"]

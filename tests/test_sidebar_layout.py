"""The person's own sidebar as data (core/sidebar_layout.py): names, order,
sections of their own, moved and hidden tools, favourites - kept by id, laid
over the app's list so new tools still appear and removed ones are ignored."""

from __future__ import annotations

import json

import pytest
from hypothesis import given
from hypothesis import strategies as st

from core import settings
from core import sidebar_layout as sl
from core.sidebar_layout import FAVOURITES, Item, Layout

SECTIONS = ("CUTTING", "AUDIO", "CUSTOM", "SETTINGS")
ITEMS = (
    Item("crossfader", "CUTTING"),
    Item("trimmer", "CUTTING"),
    Item("splitter", "CUTTING"),
    Item("muter", "AUDIO"),
    Item("mixer", "AUDIO"),
    Item("custom:abc", "CUSTOM"),
    Item("settings", "SETTINGS"),
)
PINNED = ("timeline", "all_in_one")


def arranged(layout: Layout, items=ITEMS, favourites=()):
    return sl.arrange(layout, items, sections=SECTIONS, pinned=PINNED, favourites=favourites)


def section(now: sl.Arranged, section_id: str) -> sl.Section:
    found = now.section(section_id)
    assert found is not None, section_id
    return found


def keys(layout: Layout, section_id: str, **kw) -> tuple[str, ...]:
    return section(arranged(layout, **kw), section_id).keys


def test_nothing_changed_is_the_apps_own_sidebar():
    now = arranged(Layout())
    assert now.order == SECTIONS
    assert keys(Layout(), "CUTTING") == ("crossfader", "trimmer", "splitter")
    assert now.pinned == PINNED and now.favourites == () and now.hidden == ()
    assert not Layout().changed


def test_renames_are_kept_tidy_and_an_empty_name_goes_back():
    layout = sl.rename_tool(Layout(), "trimmer", "  Trim\n it  ")
    assert layout.names == {"trimmer": "Trim it"}
    assert sl.rename_tool(layout, "trimmer", "  ").names == {}
    assert len(sl.rename_tool(Layout(), "muter", "x" * 500).names["muter"]) == sl.MAX_NAME


def test_sections_are_renamed_and_their_own_names_come_back():
    layout = sl.rename_section(Layout(), "CUTTING", "Cuts")
    assert layout.section_names == {"CUTTING": "Cuts"}
    assert sl.rename_section(layout, "CUTTING", "").section_names == {}


def test_a_section_of_ones_own_holds_tools_moved_into_it_and_can_be_deleted():
    layout, mine = sl.new_section(Layout(), "Daily")
    assert mine.startswith(sl.OWN_PREFIX) and layout.section_names[mine] == "Daily"
    assert arranged(layout).order[-1] == mine and keys(layout, mine) == ()
    assert sl.rename_section(layout, mine, "") == layout  # it always keeps a name
    layout = sl.move_tool(layout, "muter", mine, "AUDIO")
    layout = sl.move_tool(layout, "crossfader", mine, "CUTTING")
    assert keys(layout, mine) == ("muter", "crossfader")  # in the order moved in
    assert "muter" not in keys(layout, "AUDIO")
    assert section(arranged(layout), mine).own
    gone = sl.delete_section(layout, mine)
    assert mine not in arranged(gone).order and gone.placed == {}
    assert keys(gone, "AUDIO") == ("muter", "mixer")  # back where they came from
    assert sl.delete_section(gone, "CUTTING") == gone  # the app's own stay


def test_moving_a_tool_puts_it_last_and_moving_it_home_puts_it_back():
    layout = sl.move_tool(Layout(), "crossfader", "AUDIO", "CUTTING")
    assert keys(layout, "AUDIO") == ("muter", "mixer", "crossfader")
    assert keys(layout, "CUTTING") == ("trimmer", "splitter")
    home = sl.move_tool(layout, "crossfader", "CUTTING", "CUTTING")
    assert home.placed == {} and keys(home, "CUTTING") == ("crossfader", "trimmer", "splitter")


def test_moving_into_a_section_put_in_order_goes_last():
    layout = sl.shift_tool(Layout(), section(arranged(Layout()), "AUDIO"), "mixer", -1)
    assert keys(layout, "AUDIO") == ("mixer", "muter")
    layout = sl.move_tool(layout, "trimmer", "AUDIO", "CUTTING")
    assert keys(layout, "AUDIO") == ("mixer", "muter", "trimmer")


def test_tools_and_sections_move_up_and_down_within_the_list():
    cutting = section(arranged(Layout()), "CUTTING")
    layout = sl.shift_tool(Layout(), cutting, "splitter", -1)
    assert keys(layout, "CUTTING") == ("crossfader", "splitter", "trimmer")
    assert sl.shift_tool(Layout(), cutting, "crossfader", -1) == Layout()  # already first
    layout = sl.shift_section(Layout(), SECTIONS, "SETTINGS", -1)
    assert arranged(layout).order == ("CUTTING", "AUDIO", "SETTINGS", "CUSTOM")
    assert sl.shifted(["a", "b", "c"], "a", 5) == ("b", "c", "a")
    assert sl.shifted(["a", "b"], "z", 1) == ("a", "b")


def test_hidden_tools_leave_every_section_and_come_back():
    layout = sl.hide(sl.hide(Layout(), "trimmer"), "timeline")
    now = arranged(layout, favourites=["trimmer", "muter"])
    assert "trimmer" not in keys(layout, "CUTTING")
    assert now.hidden == ("timeline", "trimmer")  # in the app's order
    assert now.pinned == ("all_in_one",) and now.favourites == ("muter",)
    assert sl.hide(layout, "trimmer") == layout
    assert keys(sl.show(layout, "trimmer"), "CUTTING") == ("crossfader", "trimmer", "splitter")
    assert arranged(sl.show_all(layout)).hidden == ()


def test_favourites_are_in_their_order_without_unknown_or_repeated_tools():
    now = arranged(Layout(), favourites=["muter", "gone_tool", "timeline", "muter"])
    assert now.favourites == ("muter", "timeline")
    assert section(now, FAVOURITES).keys == now.favourites
    assert now.section_of("muter") == "AUDIO" and now.section_of("timeline") == sl.PINNED


def test_new_tools_appear_in_their_own_section_and_removed_ones_are_ignored():
    """A later version adds "denoise" to AUDIO and a section; one removes "splitter"."""
    cutting = section(arranged(Layout()), "CUTTING")
    layout = sl.shift_tool(Layout(), cutting, "splitter", -2)  # the person's order
    layout = sl.move_tool(layout, "muter", "CUTTING", "AUDIO")
    layout = sl.hide(sl.rename_tool(layout, "splitter", "Split"), "splitter")
    later = (*(i for i in ITEMS if i.key != "splitter"), Item("denoise", "AUDIO"))
    now = sl.arrange(layout, later, sections=(*SECTIONS, "NEWER"), pinned=PINNED)
    assert section(now, "CUTTING").keys == ("crossfader", "trimmer", "muter")
    assert section(now, "AUDIO").keys == ("mixer", "denoise")
    assert now.order[-1] == "NEWER" and now.hidden == ()


def test_a_tool_moved_into_a_section_that_is_gone_stays_home():
    layout = Layout(placed={"muter": "section:gone"})
    assert keys(layout, "AUDIO") == ("muter", "mixer")


def test_an_unknown_home_section_means_my_tabs():
    items = (*ITEMS, Item("custom:odd", "PINNED"))
    assert keys(Layout(), "CUSTOM", items=items) == ("custom:abc", "custom:odd")


def test_kept_as_json_and_read_back_whatever_the_file_holds():
    layout, mine = sl.new_section(Layout(), "Mine")
    layout = sl.move_tool(
        sl.hide(sl.rename_tool(layout, "muter", "Mute"), "mixer"), "trimmer", mine, "CUTTING"
    )
    layout = sl.shift_section(layout, arranged(layout).order, mine, -9)
    assert Layout.from_json(json.loads(json.dumps(layout.to_json()))) == layout
    assert Layout.from_json("broken") == Layout()
    odd = Layout.from_json(
        {
            "names": {"muter": 3, "mixer": "  ", "trimmer": "Trim"},
            "own_sections": ["section:nameless", "CUTTING"],
            "section_order": "CUTTING",
            "orders": {"AUDIO": ["mixer", 7, "mixer"], 5: ["x"]},
            "hidden": [None, "muter"],
        }
    )
    assert odd == Layout(names={"trimmer": "Trim"}, orders={"AUDIO": ("mixer",)}, hidden=("muter",))


@given(
    st.lists(
        st.tuples(
            st.sampled_from(["move", "shift", "hide", "show", "new", "delete", "section"]),
            st.sampled_from([i.key for i in ITEMS]),
            st.integers(-3, 3),
        ),
        max_size=25,
    )
)
def test_every_tool_is_listed_once_whatever_was_done(steps):
    layout = Layout()
    for what, key, n in steps:
        now = arranged(layout)
        order = now.order
        target = order[n % len(order)]
        home = next(i.home for i in ITEMS if i.key == key)
        if what == "move":
            layout = sl.move_tool(layout, key, target, home)
        elif what == "shift" and (where := now.section_of(key)) in now.order:
            layout = sl.shift_tool(layout, section(now, where), key, n)
        elif what == "hide":
            layout = sl.hide(layout, key)
        elif what == "show":
            layout = sl.show(layout, key)
        elif what == "new":
            layout = sl.new_section(layout, key)[0]
        elif what == "delete":
            layout = sl.delete_section(layout, target)
        elif what == "section":
            layout = sl.shift_section(layout, order, target, n)
        assert Layout.from_json(json.loads(json.dumps(layout.to_json()))) == layout
    now = arranged(layout)
    listed = [k for s in now.sections for k in s.keys] + [k for k in now.hidden if k not in PINNED]
    assert sorted(listed) == sorted(i.key for i in ITEMS)


@pytest.fixture
def scratch_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "SETTINGS_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(settings._state, "cache", None)
    monkeypatch.setattr(settings._state, "cache_sig", None)


def test_saved_in_settings_and_listeners_told(scratch_settings):
    heard = []
    listener = lambda: heard.append(1)  # noqa: E731
    sl.on_change(listener)
    try:
        after = sl.change(lambda lay: sl.rename_tool(lay, "muter", "Quiet"))
        assert sl.load() == after and heard == [1]
        sl.change(lambda lay: lay)  # nothing changed: nobody told
        assert heard == [1]
        assert settings.SIDEBAR_LAYOUT.get()["names"] == {"muter": "Quiet"}
    finally:
        sl.off_change(listener)


def test_favourites_are_homes_list_by_id(scratch_settings):
    settings.FAVOURITE_TABS.set(["Quick Trimmer", "custom:abc"])  # a name from an older version
    assert sl.favourites() == ["trimmer", "custom:abc"]
    sl.set_favourite("muter", True)
    sl.shift_favourite("muter", -5)
    assert settings.FAVOURITE_TABS.get() == ["muter", "trimmer", "custom:abc"]
    sl.set_favourite("trimmer", False)
    assert sl.favourites() == ["muter", "custom:abc"] and not sl.is_favourite("trimmer")


def test_a_settings_object_is_copied_and_checked():
    raw = {"names": {"a": "b"}}
    got = settings.SIDEBAR_LAYOUT.coerce(raw)
    got["names"]["a"] = "changed"
    assert raw == {"names": {"a": "b"}}
    with pytest.raises(ValueError):
        settings.SIDEBAR_LAYOUT.coerce(["not", "an", "object"])
    assert settings.SIDEBAR_LAYOUT.read("broken") == {}

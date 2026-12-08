"""The order a person puts a drop-down's choices in (core/dropdown_order.py): how a
kept order meets the tool's own choices (new ones, gone ones), what each choice is
kept as (codes, not translated labels), and keeping it on disk."""

from __future__ import annotations

import json

import pytest
from hypothesis import given
from hypothesis import strategies as st

from core import dropdown_order as order
from core import i18n

# ── arrange ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("default", "saved", "want"),
    [
        (["a", "b", "c"], ["c", "a", "b"], ["c", "a", "b"]),  # the person's order
        (["a", "b", "c"], [], ["a", "b", "c"]),  # none kept: the tool's own
        (["a", "b", "c"], ["x", "y"], ["a", "b", "c"]),  # nothing kept is here any more
        (["a", "b", "c"], ["c", "gone", "a", "b"], ["c", "a", "b"]),  # a gone choice
        (["a", "b", "new", "c"], ["c", "b", "a"], ["c", "b", "new", "a"]),  # after its neighbour
        (["new", "a", "b"], ["b", "a"], ["b", "new", "a"]),  # first: second, top stays
        (["a", "b", "n1", "n2"], ["b", "a"], ["b", "n1", "n2", "a"]),  # new ones in a row
        (["a", "b", "c"], ["b", "b", "a", "c"], ["b", "a", "c"]),  # repeats count once
    ],
)
def test_arrange(default, saved, want):
    assert order.arrange(default, saved) == want


_ids = st.lists(st.text("abcdefgh", min_size=1, max_size=3), unique=True, max_size=8)


@given(_ids, _ids)
def test_arrange_keeps_every_choice_once_and_the_kept_order(default, saved):
    got = order.arrange(default, saved)
    assert sorted(got) == sorted(default)
    kept = [s for s in saved if s in default]
    assert [g for g in got if g in kept] == kept
    if kept:
        assert got[0] == kept[0]  # the person's top choice stays at the top


@given(st.permutations(["a", "b", "c", "d", "e"]))
def test_a_full_order_is_used_as_it_is(saved):
    assert order.arrange(["a", "b", "c", "d", "e"], saved) == saved


# ── what a choice is kept as ─────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def tables():
    """Two tables of choices, as pages make them (gone again after each test)."""
    global _SIZES, _SPOTS
    _SIZES = i18n.Labels("test_reorder.sizes", {"small": "Small file", "big": "Big file"})
    _SPOTS = i18n.Choices("test_reorder.spots", {"Top left": 1, "Bottom right": 2})
    yield
    i18n.ALL_LABELS.remove(_SIZES)
    i18n.ALL_LABELS.remove(_SPOTS)


_SIZES: i18n.Labels[str]
_SPOTS: i18n.Choices[int]


@pytest.fixture
def german(monkeypatch):
    """A language where the test tables (and one plain string) read differently."""
    if not i18n._state.fallback:
        i18n.load_language("en_US")
    strings = dict(i18n._state.fallback)
    strings.update(
        {
            "test_reorder.sizes.small": "Kleine Datei",
            "test_reorder.sizes.big": "Große Datei",
            "test_reorder.spots.top_left": "Oben links",
            "test_reorder.spots.bottom_right": "Unten rechts",
            "test_reorder.plain": "Etwas anderes",
        }
    )
    monkeypatch.setitem(i18n._state.fallback, "test_reorder.plain", "Something else")
    monkeypatch.setattr(i18n._state, "strings", strings)
    monkeypatch.setattr(i18n._state, "current", "de_DE")
    return strings


def test_a_labels_drop_down_is_kept_by_its_codes():
    assert order.identities(list(_SIZES.values())) == ["small", "big"]
    assert order.identities(list(_SPOTS)) == ["top_left", "bottom_right"]


def test_codes_are_the_same_in_another_language(german):
    assert list(_SIZES.values()) == ["Kleine Datei", "Große Datei"]
    assert order.identities(list(_SIZES.values())) == ["small", "big"]
    assert order.identities(list(_SPOTS)) == ["top_left", "bottom_right"]


def test_other_text_is_kept_in_english(german):
    assert order.identities(["Etwas anderes", "libx264", "1920x1080"]) == [
        "Something else",
        "libx264",
        "1920x1080",
    ]


def test_own_presets_are_kept_as_they_are():
    shown = [*_SIZES.values(), "★ Mine"]
    assert order.identities(shown, own="★ ") == ["small", "big", "★ Mine"]


def test_repeated_choices_each_get_their_own_identity():
    assert order.identities(["same", "same", "other"]) == ["same", "same#2", "other"]


def test_an_order_kept_in_english_holds_in_another_language(german):
    english = ["Small file", "Big file"]
    i18n_strings = i18n._state.strings
    i18n._state.strings = i18n._state.fallback  # the order was put in while in English
    try:
        kept = order.identities(list(reversed(english)))
    finally:
        i18n._state.strings = i18n_strings
    assert order.ordered(list(_SIZES.values()), kept) == ["Große Datei", "Kleine Datei"]


def test_an_order_kept_by_english_text_still_finds_a_coded_choice():
    """Kept while the choices weren't recognised as a table (say, with a ★ entry the
    table lacks): their English still finds them."""
    shown = list(_SIZES.values())
    assert order.ordered(shown, ["Big file", "Small file"]) == ["Big file", "Small file"]


def test_ordered_puts_new_choices_where_the_tool_has_them():
    assert order.ordered(["a", "b", "c", "d"], ["c", "a"]) == ["c", "d", "a", "b"]


# ── keeping it ───────────────────────────────────────────────────────────────


def test_save_read_forget(tmp_path):
    path = str(tmp_path / "order.json")
    name = order.key("downsizer", "target_var")
    assert name == "downsizer/target_var"
    assert order.saved(name, path) == []
    order.save(name, ["b", "a"], ["a", "b"], path)
    assert order.saved(name, path) == ["b", "a"]
    assert json.loads((tmp_path / "order.json").read_text())["orders"][name] == ["b", "a"]
    order.forget(name, path)
    assert order.saved(name, path) == []


def test_the_tools_own_order_is_not_kept(tmp_path):
    path = str(tmp_path / "order.json")
    order.save("t/x", ["b", "a"], ["a", "b"], path)
    order.save("t/x", ["a", "b"], ["a", "b"], path)  # put back as it was: forgotten
    assert order.saved("t/x", path) == []


@pytest.mark.parametrize(
    "content", ["not json", "[]", '{"orders": 3}', '{"orders": {"t/x": [1, null]}}']
)
def test_a_broken_file_means_no_orders(tmp_path, content):
    path = tmp_path / "order.json"
    path.write_text(content)
    assert order.saved("t/x", str(path)) == []

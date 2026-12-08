"""Reorder any drop-down (tabs/kit/reorder.py): the ⇅ beside it, the "Reorder
drop-down menu?" dialog, and the entry at the top being chosen when the tool opens -
one of the person's own ★ presets too."""

from __future__ import annotations

import tkinter as tk

import pytest

from core import dropdown_order as order
from core import user_presets as up
from core.tools import ToolId

pytestmark = pytest.mark.gui


@pytest.fixture
def store(tmp_path, monkeypatch):
    """Orders and presets kept in this test's own files."""
    monkeypatch.setattr(order, "store_path", lambda: str(tmp_path / "dropdown_order.json"))
    monkeypatch.setattr(up, "store_path", lambda: str(tmp_path / "my_presets.json"))
    return tmp_path


def _spots(page):
    from tabs.kit import reorder

    return {s.name: s for s in reorder.SPOTS.values() if str(s.page) == str(page)}


def _values(combo):
    return [str(v) for v in combo.cget("values")]


def test_every_tool_page_offers_its_drop_downs(ui, store):
    from tabs.kit import reorder
    from tabs.kit.my_presets import NOT_TOOLS

    without: list[str] = []
    for tool in ToolId:
        page = ui.open(tool)
        ui.pump(0.05)
        spots = _spots(page)
        if tool.value in NOT_TOOLS:
            assert not spots, tool
            continue
        for spot in spots.values():
            assert spot.name.startswith(f"{tool.value}/"), spot.name
            assert reorder.TAG in spot.combo.bindtags()
            assert str(spot.combo.cget("state")) != "normal"
        if not spots:
            without.append(tool.value)
    # pages with no fixed drop-down of their own (or only data: tracks, devices)
    assert len(without) < 30, without


def test_a_files_tracks_are_never_reordered(ui, store):
    page = ui.fresh(ToolId.LOUDNESS_NORMALIZER)
    assert "loudness/track_var" not in _spots(page)
    assert "loudness/preset_var" in _spots(page)


def test_the_icon_beside_a_preset_drop_down_is_always_there(ui, store):
    page = ui.fresh(ToolId.LOUDNESS_NORMALIZER)
    ui.pump(0.3)
    spot = _spots(page)["loudness/preset_var"]
    assert spot.always and spot.icon is not None
    assert spot.icon.winfo_ismapped()
    assert spot.icon.cget("text") == "⇅"
    assert str(spot.icon.cget("takefocus")) == "0"  # never in the Tab order


def test_the_icon_beside_another_drop_down_shows_on_hover_or_focus(ui, store):
    page = ui.fresh(ToolId.UNIVERSAL_DOWNSIZER)
    ui.pump(0.2)
    spot = _spots(page)["downsizer/codec_var"]
    assert not spot.always
    assert spot.icon is None or not spot.icon.winfo_ismapped()
    spot.combo.event_generate("<Enter>")
    ui.pump(0.1)
    assert spot.icon is not None and spot.icon.winfo_ismapped()
    # it sits right of the drop-down or inside it left of the arrow: never on the arrow
    icon_right = spot.icon.winfo_rootx() + spot.icon.winfo_width()
    arrow_left = spot.combo.winfo_rootx() + spot.combo.winfo_width() - 10
    assert icon_right <= arrow_left or spot.icon.winfo_rootx() >= arrow_left + 10
    spot.combo.event_generate("<Leave>")
    ui.app.event_generate("<Motion>", warp=True, x=1, y=1)
    ui.pump(1.2)
    assert not spot.icon.winfo_ismapped()


def test_keyboard_focus_skips_the_icons(ui, store):
    page = ui.fresh(ToolId.UNIVERSAL_DOWNSIZER)
    ui.pump(0.2)
    spots = _spots(page)
    for spot in spots.values():
        spot.show()
    ui.pump(0.1)
    icons = {str(s.icon) for s in spots.values() if s.icon is not None}
    assert icons
    w: tk.Misc | None = next(iter(spots.values())).combo
    seen = set()
    for _ in range(200):
        assert w is not None
        w = w.tk_focusNext()
        if w is None or str(w) in seen:
            break
        seen.add(str(w))
        assert str(w) not in icons


def test_the_dialog_reorders_and_keeps_it(ui, store):
    page = ui.fresh(ToolId.UNIVERSAL_DOWNSIZER)
    ui.pump(0.1)
    spot = _spots(page)["downsizer/target_var"]
    own = _values(spot.combo)
    dialog = spot.open_dialog()
    try:
        assert dialog.win.title() == "Reorder drop-down menu?"
        assert dialog.items() == own
        dialog.fill(dialog.items(), "Custom size")
        dialog.to_top()
        dialog.fill(dialog.items(), "8 MB")
        dialog.move(1)
        assert dialog.items()[:3] == ["Custom size", "10 MB - Discord", "8 MB"]
        dialog.save()
    finally:
        dialog.close()
    assert order.saved("downsizer/target_var")[:3] == ["custom_size", "10_mb_discord", "8_mb"]
    assert _values(spot.combo)[:3] == ["Custom size", "10 MB - Discord", "8 MB"]


def test_reset_puts_the_tools_own_order_back(ui, store):
    page = ui.fresh(ToolId.UNIVERSAL_DOWNSIZER)
    ui.pump(0.1)
    spot = _spots(page)["downsizer/target_var"]
    own = _values(spot.combo)
    order.save("downsizer/target_var", ["100_mb", "8_mb"], [])
    spot.refresh()
    assert _values(spot.combo)[0] == "100 MB"
    dialog = spot.open_dialog()
    dialog.reset()
    assert dialog.items() == own
    dialog.save()
    assert order.saved("downsizer/target_var") == []  # the tool's own order: nothing kept
    assert _values(spot.combo) == own


def test_dragging_moves_an_entry(ui, store):
    page = ui.fresh(ToolId.UNIVERSAL_DOWNSIZER)
    ui.pump(0.1)
    dialog = _spots(page)["downsizer/target_var"].open_dialog()
    try:
        ui.pump(0.2)
        box = dialog.list
        first = box.bbox(0)
        third = box.bbox(2)
        assert first and third
        x = first[0] + 5
        box.event_generate("<ButtonPress-1>", x=x, y=first[1] + 2)
        box.event_generate("<B1-Motion>", x=x, y=third[1] + 2)
        box.event_generate("<ButtonRelease-1>", x=x, y=third[1] + 2)
        assert dialog.items()[2] == "8 MB"
    finally:
        dialog.close()


def test_the_top_entry_is_chosen_when_the_page_opens(ui, store):
    order.save("loudness/preset_var", ["ebu", "youtube"], [])
    page = ui.fresh(ToolId.LOUDNESS_NORMALIZER)
    ui.pump(0.1)
    assert page.preset_var.get().startswith("Broadcast TV - EBU R128")
    assert page.i_var.get() == "-23"  # as if picked by hand: the tool's own handler ran


def test_a_page_whose_settings_were_put_back_keeps_them(ui, store):
    from tabs.kit import settings_capture as sc
    from tabs.registry import PAGES

    order.save("loudness/preset_var", ["ebu", "youtube"], [])
    win = tk.Toplevel(ui.app)
    win.withdraw()
    try:
        page = PAGES[ToolId.LOUDNESS_NORMALIZER](win)  # the way a job file opens one
        page.pack()
        sc.restore(page, {"vars": {"i_var": "-12"}})
        ui.pump(0.2)
        assert page.i_var.get() == "-12"
        assert _values(_spots(page)["loudness/preset_var"].combo)[0].startswith("Broadcast")
    finally:
        win.destroy()


def test_an_own_preset_at_the_top_is_put_back_when_the_page_opens(ui, store):
    from tabs.kit import my_presets as mp
    from tabs.kit import settings_capture as sc

    page = ui.fresh(ToolId.LOUDNESS_NORMALIZER)
    page.i_var.set("-9")
    up.save("loudness", "Very loud", sc.snapshot(page))
    page.i_var.set("-16")
    order.save("loudness/preset_var", [mp.MINE + "Very loud", "youtube"], [])
    page = ui.fresh(ToolId.LOUDNESS_NORMALIZER)
    ui.pump(0.1)
    spot = _spots(page)["loudness/preset_var"]
    assert _values(spot.combo)[0] == mp.MINE + "Very loud"
    assert spot.combo.get() == mp.MINE + "Very loud"
    assert page.i_var.get() == "-9"


def test_a_preset_saved_later_joins_the_order(ui, store):
    from tabs.kit import my_presets as mp
    from tabs.kit import settings_capture as sc

    order.save("loudness/preset_var", ["ebu", "streaming", "youtube", "atsc", "film"], [])
    page = ui.fresh(ToolId.LOUDNESS_NORMALIZER)
    ui.pump(0.1)
    spot = _spots(page)["loudness/preset_var"]
    up.save("loudness", "Mine", sc.snapshot(page))
    for refresh in mp._JOINED[str(page)]:
        refresh()  # what saving one from the header does
    values = _values(spot.combo)
    assert values[0].startswith("Broadcast")
    assert values[-1] == mp.MINE + "Mine"

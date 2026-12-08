"""The person's own sidebar in the window: right-click a tool or a heading to
rename, move, star or hide it; "Customise sidebar…" does all of it in one
window; hidden tools come back from "Hidden tabs (n)" or a search; favourites
are Home's stars, shown at the top; "Reset sidebar" puts everything back."""

from __future__ import annotations

import pytest

from core import settings
from core import sidebar_layout as sl
from core.sidebar_layout import FAVOURITES, Layout
from core.tools import ToolId

pytestmark = pytest.mark.gui


@pytest.fixture
def bar(ui):
    """The sidebar, as the app has it, before and after."""

    def clean() -> None:
        sl.save(Layout())
        sl.set_favourites([])
        ui.app.sidebar.clear_search()

    clean()
    yield ui.app.sidebar
    dialog = ui.app.sidebar._dialog
    if dialog is not None and dialog.winfo_exists():
        dialog.destroy()
    clean()
    ui.pump(0.1)


def _menu_item(menu, label: str) -> None:
    from shell.sidebar_menus import entry

    index = entry(menu, label)
    assert index is not None, label
    menu.invoke(index)


def _tool_menu(bar, tool, section: str):
    from shell import sidebar_menus

    return sidebar_menus.tool_menu(bar, bar.skin, tool, section, bar.customise)


def _move_menu(bar, tool, section: str):
    """The "Move to category" menu of *tool*'s right-click menu."""
    menu = _tool_menu(bar, tool, section)
    return menu.nametowidget(menu.entrycget(1, "menu"))


def _section_texts(bar) -> list[str]:
    """The headings shown, top to bottom."""
    out = []
    for sid in bar._list.order:
        section = bar._list.sections[sid]
        if section.header.winfo_manager():
            title = [w for w in section.header.winfo_children() if w.cget("anchor") == "w"]
            out.append(title[0].cget("text"))
    return out


def _shown_tools(bar, section_id: str) -> list[str]:
    section = bar._list.sections[section_id]
    return [
        row.frame.winfo_children()[1].cget("text").strip()
        for row in section.rows
        if row.frame.winfo_manager()
    ]


def test_a_tool_is_renamed_from_its_right_click_menu_and_found_by_both_names(ui, bar):
    ui.answer("askstring", "Trim it")
    _menu_item(_tool_menu(bar, ToolId.QUICK_TRIMMER, "CUTTING"), "Rename…")
    ui.pump(0.1)
    assert bar.buttons[ToolId.QUICK_TRIMMER].cget("text").strip() == "Trim it"
    assert sl.load().names == {"trimmer": "Trim it"}  # kept by id
    for words in ("trim it", "quick trimmer"):
        bar.search_var.set(words)
        bar.filter()
        assert _shown_tools(bar, "CUTTING") == ["Trim it"], words
    bar.clear_search()
    # the page keeps the tool's own name
    ui.app.show_page(ToolId.QUICK_TRIMMER)
    assert "Quick Trimmer" in ui.app.title()
    # the tool's own name, typed back: no name of its own any more
    ui.answer("askstring", "Quick Trimmer")
    _menu_item(_tool_menu(bar, ToolId.QUICK_TRIMMER, "CUTTING"), "Rename…")
    assert sl.load().names == {}


def test_a_tool_moves_to_another_section_and_up_and_down(ui, bar):
    _menu_item(_move_menu(bar, ToolId.MUTER, "AUDIO"), "     Cutting Room")
    ui.pump(0.1)
    cutting = _shown_tools(bar, "CUTTING")
    assert cutting[-1] == "The Muter" and "The Muter" not in _shown_tools(bar, "AUDIO")
    _menu_item(_tool_menu(bar, ToolId.MUTER, "CUTTING"), "▲ Move up")
    ui.pump(0.1)
    assert _shown_tools(bar, "CUTTING")[-2:] == ["The Muter", cutting[-2]]


def test_a_new_section_is_made_renamed_moved_and_deleted(ui, bar):
    from shell import sidebar_menus

    ui.answer("askstring", "Daily")
    _menu_item(_move_menu(bar, ToolId.CROSSFADER, "CUTTING"), "＋ New category…")
    ui.pump(0.1)
    (mine,) = sl.load().own_sections
    assert _section_texts(bar)[-1] == "DAILY"
    assert _shown_tools(bar, mine) == ["Crossfader"]
    section_menu = sidebar_menus.section_menu(bar, bar.skin, mine, bar.customise)
    for _ in range(9):
        _menu_item(sidebar_menus.section_menu(bar, bar.skin, mine, bar.customise), "▲ Move up")
    assert _section_texts(bar)[0] == "DAILY"
    ui.answer("askstring", "Every day")
    _menu_item(section_menu, "Rename…")
    assert _section_texts(bar)[0] == "EVERY DAY"
    _menu_item(sidebar_menus.section_menu(bar, bar.skin, mine, bar.customise), "Delete category")
    ui.pump(0.1)
    assert sl.load().own_sections == () and "Crossfader" in _shown_tools(bar, "CUTTING")


def test_hidden_tools_come_back_from_the_list_and_a_search_finds_them(ui, bar):
    from shell import sidebar_menus

    _menu_item(_tool_menu(bar, ToolId.MUTER, "AUDIO"), "Hide")
    ui.pump(0.1)
    assert ToolId.MUTER not in bar.buttons and "The Muter" not in _shown_tools(bar, "AUDIO")
    link = bar._list._end[0]
    assert link.winfo_manager() and "Hidden tabs (1)" in link.cget("text")
    # a search finds it, and offers to show it
    bar.search_var.set("mute")
    bar.filter()
    assert _shown_tools(bar, "HIDDEN_FOUND") == ["The Muter"]
    row = bar._list.sections["HIDDEN_FOUND"].rows[0].frame
    row.winfo_children()[1].invoke()  # opens it
    ui.pump(0.2)
    assert ui.app.pages.current is ToolId.MUTER and not bar.searching()
    assert not bar._list.sections["HIDDEN_FOUND"].header.winfo_manager()
    bar.search_var.set("mute")
    bar.filter()
    show = [w for w in row.winfo_children()[1:] if w.cget("text") == "Show"]
    show[0].invoke()
    ui.pump(0.1)
    assert ToolId.MUTER in bar.buttons and sl.load().hidden == ()
    # and from "Hidden tabs (n)"
    sl.change(lambda lay: sl.hide(sl.hide(lay, "muter"), "timeline"))
    assert ToolId.TIMELINE_EDITOR not in bar.buttons
    _menu_item(sidebar_menus.hidden_menu(bar, bar.skin, bar.customise), 'Show "The Muter" again')
    assert ToolId.MUTER in bar.buttons
    _menu_item(sidebar_menus.hidden_menu(bar, bar.skin, bar.customise), "Show all hidden tabs")
    assert ToolId.TIMELINE_EDITOR in bar.buttons and not bar._list._end[0].cget("text").count("(")


def test_favourites_are_at_the_top_and_the_same_as_homes(ui, bar):
    _menu_item(_tool_menu(bar, ToolId.LOUDNESS_NORMALIZER, "AUDIO"), "☆ Add to favourites")
    ui.pump(0.1)
    assert bar._list.order[0] == FAVOURITES and _section_texts(bar)[0] == "★  FAVOURITES"
    assert settings.FAVOURITE_TABS.get() == ["loudness"]
    home = ui.open("Home")
    assert ToolId.LOUDNESS_NORMALIZER in home._favourites()
    home._toggle_fav(ToolId.CROSSFADER)  # starred on Home: in the sidebar at once
    ui.pump(0.1)
    assert _shown_tools(bar, FAVOURITES) == ["Loudness Normalizer", "Crossfader"]
    ui.app.show_page(ToolId.CROSSFADER)  # lit in both places
    lit = [look.button for look in bar._buttons.looks[ToolId.CROSSFADER]]
    assert len(lit) == 2 and all(b.cget("bg") == bar.skin["sb_active"] for b in lit)
    _menu_item(_tool_menu(bar, ToolId.CROSSFADER, FAVOURITES), "▲ Move up")
    assert sl.favourites() == ["crossfader", "loudness"]
    _menu_item(_tool_menu(bar, ToolId.CROSSFADER, "CUTTING"), "★ Take out of favourites")
    _menu_item(_tool_menu(bar, ToolId.LOUDNESS_NORMALIZER, FAVOURITES), "★ Take out of favourites")
    assert FAVOURITES not in bar._list.order
    home = ui.open("Home")
    home.on_show()
    assert home._favourites() == []


def test_a_search_then_clearing_it_keeps_the_order(ui, bar):
    before = [text for text, _row in bar._rows]
    bar.search_var.set("download")
    bar.filter()
    bar.clear_search()
    shown = [r.frame for r in bar._list.rows]
    packed = [w for s in bar._list.order for w in bar._list.sections[s].items.pack_slaves()]
    assert [w for w in packed if w in shown] == shown
    assert [text for text, _row in bar._rows] == before
    order = [w for w in bar.inner.pack_slaves()]
    headers = [bar._list.sections[s].header for s in bar._list.order]
    assert [w for w in order if w in headers] == headers


def test_the_customise_window_changes_everything_and_resets(ui, bar):
    from shell.sidebar_dialog import Node

    bar.customise()
    ui.pump(0.2)
    win = bar._dialog
    assert win is not None and win.winfo_exists()
    bar.customise()  # one window
    win.select(Node("CUTTING", "splitter"))
    assert str(win.buttons["delete"].cget("state")) == "disabled"
    win.move(-1)
    assert _shown_tools(bar, "CUTTING")[:3] == [
        "Crossfader",
        "Manual Multi-Splitter",
        "Quick Trimmer",
    ]
    win.move_to("AUDIO")
    assert win.chosen() == Node("AUDIO", "splitter")  # still picked, where it is now
    ui.answer("askstring", "Splits")
    win.rename()
    assert "Splits" in _shown_tools(bar, "AUDIO")
    win.star()
    assert sl.favourites() == ["splitter"]
    win.hide_or_show()
    assert win.chosen() == Node("HIDDEN", "splitter")
    assert win.buttons["hide"].cget("text") == "Show again"
    win.hide_or_show()
    win.destroy()


def test_the_customise_window_orders_sections_and_resets(ui, bar):
    from shell.sidebar_dialog import Node

    sl.set_favourite("splitter", True)
    sl.change(lambda lay: sl.move_tool(lay, "splitter", "AUDIO", "CUTTING"))
    bar.customise()
    win = bar._dialog
    win.select(Node("SETTINGS"))
    win.move(-1)
    assert bar._list.order.index("SETTINGS") < bar._list.order.index("CUSTOM")
    ui.answer("askstring", "Mine")
    win.new_section()
    (mine,) = sl.load().own_sections
    assert win.chosen() == Node(mine)
    assert str(win.buttons["delete"].cget("state")) == "normal"
    ui.dialogs.default_yes = False
    win.reset()  # "no": nothing changes
    assert sl.load().changed
    ui.dialogs.default_yes = True
    win.reset()
    assert not sl.load().changed and sl.favourites() == ["splitter"]  # stars stay
    assert _shown_tools(bar, "CUTTING")[:3] == [
        "Crossfader",
        "Quick Trimmer",
        "Manual Multi-Splitter",
    ]
    win.destroy()


def test_a_custom_tab_is_moved_and_renamed_in_the_sidebar(ui, bar):
    from core import custom_tabs as ct
    from core import custom_manage as manage

    design = ct.starter("Shrinker")
    manage.put(design)
    try:
        ui.pump(0.1)
        assert _shown_tools(bar, "CUSTOM") == ["Shrinker"]
        _menu_item(_move_menu(bar, design.id, "CUSTOM"), "     Transcoder")
        assert "Shrinker" in _shown_tools(bar, "TRANSCODER")
        page = ui.open(design.id)
        page.menu.move("AUDIO")  # its own "Move to section" wins
        ui.pump(0.1)
        assert "Shrinker" in _shown_tools(bar, "AUDIO") and sl.load().placed == {}
        # used lately, it doesn't break Start's list of recent tools
        from tabs.system.start.recent import show_recent

        start = ui.open("Start")
        show_recent(start._recent, [design.id, ToolId.MUTER], start._go, start.load_file)
    finally:
        manage.remove(design.id)
        ui.app.show_page("home")


def test_names_and_places_survive_a_change_of_language(ui, bar):
    """Stored by id: a heading renamed and a tool moved stay as they are in
    another language."""
    from core import i18n

    sl.change(
        lambda lay: sl.rename_section(
            sl.move_tool(lay, "muter", "VISUALS", "AUDIO"), "AUDIO", "Sound"
        )
    )
    i18n.load_language("de_DE")
    try:
        bar.refresh()
        assert "SOUND" in _section_texts(bar)
        assert ToolId.MUTER in bar.buttons
        rows = bar._list.sections["VISUALS"].rows
        assert any("muter" in r.text for r in rows)
    finally:
        i18n.load_language("en_US")
        bar.refresh()

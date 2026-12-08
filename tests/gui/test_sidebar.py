"""The Qt sidebar: search, rename, move, hide and show, favourites, sections of
one's own - the same settings as 1.4."""

from __future__ import annotations

import pytest

pytestmark = [pytest.mark.qt]


@pytest.fixture
def tools(qt):
    from core import sidebar_layout as sl
    from core.sidebar_layout import Layout

    t = qt.window.tools
    yield t
    sl.save(Layout())
    sl.set_favourites([])


def _section(tools, sid):
    return next(s for s in tools.property("sidebar") if s["id"] == sid)


def test_a_tool_is_renamed_and_put_back(qt, tools):
    qt.type_answer("My Sharpener")
    tools.edits.renameTool("sharpen")
    assert tools.title("sharpen") == "My Sharpener"
    qt.type_answer("Sharpen")  # its own name again: the rename is forgotten
    tools.edits.renameTool("sharpen")
    assert tools.title("sharpen") == "Sharpen"


def test_hidden_tools_leave_the_list_and_come_back(qt, tools):
    tools.edits.hide("sharpen")
    keys = [i["key"] for i in _section(tools, "VISUALS")["items"]]
    assert "sharpen" not in keys and tools.property("hiddenCount") == 1
    assert [h["key"] for h in tools.edits.hidden()] == ["sharpen"]
    tools.edits.showAll()
    assert "sharpen" in [i["key"] for i in _section(tools, "VISUALS")["items"]]


def test_a_new_section_takes_the_tool(qt, tools):
    qt.type_answer("Weekly")
    sid = tools.edits.newSection("replacer")
    assert sid and [i["key"] for i in _section(tools, sid)["items"]] == ["replacer"]
    qt.answer(0)  # yes, delete it
    tools.edits.deleteSection(sid)
    assert "replacer" in [i["key"] for i in _section(tools, "AUDIO")["items"]]


def test_favourites_get_their_own_section_first(qt, tools):
    tools.edits.toggleFavourite("replacer")
    first = tools.property("sidebar")[0]
    assert first["id"] == "FAVOURITES" and first["items"][0]["key"] == "replacer"


def test_search_finds_a_tool_by_its_english_name_too(qt, tools):
    items = [i for s in tools.property("sidebar") for i in s["items"]]
    replacer = next(i for i in items if i["key"] == "replacer")
    assert "audio replacer" in replacer["search"]

"""Start ("What do you want to do?") and Home on the Qt window: goals lead to
tools, the search box finds them (and takes video links), a file gets
suggestions and goes with the tool opened, recent tools and files are listed,
Home lists every tool with its star, and the window opens on the page Settings
chose."""

from __future__ import annotations

import subprocess

import pytest

from core import catalog, settings
from core import ffmpeg as ff
from core import sidebar_layout as sl
from core.settings import StartPage

pytestmark = [pytest.mark.qt]


def test_start_shows_the_goals(qt):
    page = qt.open("start")
    page.clearSearch()
    page.showGoal("")
    qt.pump(0.2)
    texts = qt.texts("start")
    assert "What do you want to do?" in texts
    assert page.shown["mode"] == "goals"
    assert len(page.goals) == len(catalog.GOALS)
    assert catalog.goal_title(catalog.GOALS[0]) in texts
    assert page.vars["_search_var"].get() == page.placeholder  # as 1.4 kept it


def test_a_goal_leads_to_its_tools(qt):
    page = qt.open("start")
    page.clearSearch()
    page.showGoal("smaller")
    goal = catalog.goal("smaller")
    assert goal is not None
    assert page.shown["mode"] == "goal"
    assert [c["name"] for c in page.shown["tools"]] == list(goal.tools)
    qt.pump(0.2)
    assert catalog.goal_title(goal) in qt.texts("start")
    page.openTool(page.shown["tools"][0]["name"])
    qt.pump(0.2)
    assert qt.shell.current == "downsizer"
    page.showGoal("")


def test_the_search_box(qt):
    page = qt.open("start")
    found = page.search("too big")
    assert found[0] == "Universal Downsizer"
    assert page.shown["mode"] == "search"
    assert page.shown["tools"][0]["name"] == "Universal Downsizer"
    page.searchEnter()
    qt.pump(0.2)
    assert qt.shell.current == "downsizer"
    page = qt.open("start")
    page.search("qwzx")
    assert page.shown["mode"] == "search" and page.shown["tools"] == []
    assert "Nothing matches" in page.shown["heading"]
    page.clearSearch()
    assert page.query() == "" and page.shown["mode"] == "goals"


def test_a_video_link_opens_the_downloader(qt):
    page = qt.open("start")
    page.search("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert page.takeLinkIfAny()
    qt.pump(0.2)
    assert qt.shell.current == "youtube"
    assert page.query() == ""


@pytest.mark.ffmpeg
def test_a_file_gets_suggestions_and_goes_with_the_tool(qt, media, tmp_path):
    tagged = str(tmp_path / "holiday.mp4")
    subprocess.run(
        [
            ff.ffmpeg_path(),
            "-y",
            "-loglevel",
            "error",
            "-i",
            media["h264_b"],
            "-c",
            "copy",
            "-metadata",
            "location=+48.8584+002.2945/",
            tagged,
        ],
        check=True,
    )
    page = qt.open("start")
    assert qt.shell.dropFiles([tagged])  # what a drag-and-drop does
    qt.pump(0.2)
    assert qt.shell.current == "start" and page.file == tagged
    assert page.suggested[0]["name"] == "Metadata Cleaner"
    assert "holiday.mp4" in page.fileShown["name"]
    assert settings.RECENT_FILES.get()[0].endswith("holiday.mp4")
    assert any(f["path"].endswith("holiday.mp4") for f in page.recentFiles)
    page.openTool("Audio Replacer")
    qt.pump(0.3)
    assert qt.shell.current == "replacer"
    assert qt.shell.page("replacer").src_row.path == tagged  # the file came along
    qt.shell.page("replacer").src_row.set("")
    page.clearFile()
    assert page.file == "" and page.suggested == []


def test_a_file_that_isnt_media_is_explained(qt, tmp_path):
    junk = tmp_path / "notes.txt"
    junk.write_text("hello")
    page = qt.open("start")
    page.load_file(str(junk))
    assert page.file == "" and "notes.txt" in page.fileError
    page.clearFile()
    assert page.fileError == ""


def test_recent_tools_and_the_way_to_home(qt):
    qt.open("sharpen")
    page = qt.open("start")
    assert page.recentTools[0]["key"] == "sharpen"
    assert "Sharpen" in page.recentTools[0]["title"]
    page.goHome()
    qt.pump(0.2)
    assert qt.shell.current == "home"
    home = qt.shell.page("home")
    home.goStart()
    qt.pump(0.2)
    assert qt.shell.current == "start"


def test_the_window_opens_on_the_page_settings_chose(qt):
    shell = qt.shell
    try:
        settings.START_PAGE.set(StartPage.START)
        assert shell.firstPage() == "start"
        settings.START_PAGE.set(StartPage.HOME)
        assert shell.firstPage() == "home"
        qt.open("sharpen")
        settings.START_PAGE.set(StartPage.LAST)
        assert shell.firstPage() == "sharpen"
        qt.open("home")  # Start and Home aren't tools: the last tool stays
        assert shell.firstPage() == "sharpen"
        shell.visits.save_now()
        assert settings.RECENT_TOOLS.get()[0] == "sharpen"  # by id
    finally:
        settings.START_PAGE.set(StartPage.START)


# ── Home ─────────────────────────────────────────────────────────────────────


def test_home_lists_every_tool_by_section(qt):
    page = qt.open("home")
    shown = {s["id"]: s for s in page.shown}
    assert "QUICK" in shown and "CUTTING" in shown and "CUSTOM" in shown
    assert [c["key"] for c in shown["QUICK"]["items"]] == ["timeline", "all_in_one", "settings"]
    every = {c["key"] for s in page.shown for c in s["items"]}
    assert {s.id.value for s in catalog.TOOLS.values()} <= every
    assert shown["CUSTOM"]["items"][-1]["new"]
    texts = qt.texts("home")
    assert "Quick Tools" in texts  # the emoji 1.4 put before it is gone
    assert any("Not sure which tool?" in x for x in texts)


def test_a_star_on_home_is_a_favourite_everywhere(qt):
    page = qt.open("home")
    try:
        page.toggleFavourite("crop")
        assert "crop" in sl.favourites()
        assert page.shown[0]["id"] == sl.FAVOURITES
        assert page.shown[0]["items"][0]["key"] == "crop" and page.shown[0]["items"][0]["favourite"]
        assert any(s["id"] == sl.FAVOURITES for s in qt.window.tools.sidebar)
    finally:
        page.toggleFavourite("crop")
    assert "crop" not in sl.favourites()
    assert page.shown[0]["id"] != sl.FAVOURITES


def test_home_makes_a_custom_tab(qt):
    from core import custom_manage as manage

    page = qt.open("home")
    assert page.newTab("  ") == ""
    tab = page.newTab("My clip tidy")
    try:
        assert tab and manage.find(tab) is not None
        qt.pump(0.2)
        assert qt.shell.current == tab
        custom = next(s for s in page.shown if s["id"] == "CUSTOM")
        assert any(c["key"] == tab for c in custom["items"])
    finally:
        manage.remove(tab)

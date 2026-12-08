"""The Qt window's keys (core/hotkeys.py) and where a dropped file goes
(core/drop_route.py through gui/kit/drop_route.py)."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt

pytestmark = [pytest.mark.qt]

CTRL = Qt.KeyboardModifier.ControlModifier.value
SHIFT = Qt.KeyboardModifier.ShiftModifier.value
ALT = Qt.KeyboardModifier.AltModifier.value
KEYPAD = Qt.KeyboardModifier.KeypadModifier.value


@pytest.mark.parametrize(
    ("key", "mods", "text"),
    [
        (Qt.Key.Key_S.value, CTRL | SHIFT, "Ctrl+Shift+S"),
        (Qt.Key.Key_Comma.value, 0, ","),
        (Qt.Key.Key_Less.value, SHIFT, "<"),  # the character says Shift itself
        (Qt.Key.Key_F5.value, 0, "F5"),
        (Qt.Key.Key_Space.value, 0, "Space"),
        (Qt.Key.Key_Left.value, ALT, "Alt+Left"),
        (Qt.Key.Key_1.value, KEYPAD, "Num 1"),
        (Qt.Key.Key_Shift.value, SHIFT, ""),  # a modifier on its own
    ],
)
def test_a_key_press_is_named_as_people_read_it(key, mods, text):
    from gui.shortcuts import key_text

    assert key_text(key, mods) == text


def test_every_tool_with_own_keys_has_them_all(qt):
    from core import hotkeys

    for scope in hotkeys.tool_scopes():
        page = qt.open(scope)
        own = page.hotkey_actions()
        wanted = {a.id.split(".", 1)[1] for a in hotkeys.in_scope(scope)}
        assert wanted <= set(own), (scope, sorted(wanted - set(own)))


def test_keys_open_tools_and_go_back(qt):
    qt.open("replacer")
    assert qt.shell.keyPressed(Qt.Key.Key_F3.value, 0)  # Home
    qt.pump(0.1)
    assert qt.shell.property("current") == "home"
    assert qt.shell.keyPressed(Qt.Key.Key_Left.value, ALT)  # back
    qt.pump(0.1)
    assert qt.shell.property("current") == "replacer"


def test_ctrl_s_runs_the_pages_main_action(qt, monkeypatch):
    page = qt.open("replacer")
    ran: list[int] = []
    monkeypatch.setattr(page, "main_action", lambda: ran.append(1))
    assert qt.shell.keyPressed(Qt.Key.Key_S.value, CTRL)
    assert ran == [1]


def test_a_key_nothing_does_is_left_alone(qt):
    qt.open("replacer")
    assert not qt.shell.keyPressed(Qt.Key.Key_Q.value, 0)


def test_subtitles_dropped_on_the_hard_subber_go_in_its_subtitle_box(qt, tmp_path):
    from gui.kit.drop_route import route

    page = qt.open("hard_subber")
    srt = tmp_path / "talk.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nHi\n")
    assert route(page, str(srt))
    assert page.sub_row.path == str(srt)
    clip = tmp_path / "clip.mp4"
    clip.write_bytes(b"x")
    assert not route(page, str(clip))  # a video is the page's own file


def test_sound_dropped_on_the_audio_replacer_waits_for_a_video(qt, tmp_path):
    from gui.kit.drop_route import route

    page = qt.open("replacer")
    for box in (page.src_row, page.audio_row, page.out_row):
        box.set("")
    clip, song = tmp_path / "clip.mp4", tmp_path / "song.mp3"
    clip.write_bytes(b"x")
    song.write_bytes(b"x")
    assert not route(page, str(song))  # no video yet: it's the page's main file
    page.src_row.set(str(clip))
    assert route(page, str(song))
    assert page.audio_row.path == str(song)


def test_music_dropped_on_the_music_ducker(qt, tmp_path):
    page = qt.open("ducker")
    clip, song = tmp_path / "talk.mp4", tmp_path / "song.mp3"
    clip.write_bytes(b"x")
    song.write_bytes(b"x")
    page.src_row.set("")
    page.music_row.set("")
    assert qt.shell.open_paths([str(clip)])
    assert qt.shell.open_paths([str(song)])
    assert page.src_row.path == str(clip) and page.music_row.path == str(song)

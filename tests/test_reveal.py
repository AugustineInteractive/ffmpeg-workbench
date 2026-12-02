"""Open folder: the saved file is shown selected in the file manager."""

from __future__ import annotations

import os
import time

from core import hardware as hw
from core import outputs


def test_the_saved_file_is_found_even_with_another_extension(tmp_path):
    asked = tmp_path / "clip, it's.mp4"
    assert outputs.saved_file(str(asked)) == ""
    old = tmp_path / "clip, it's.webm"
    old.write_bytes(b"x")
    os.utime(old, (time.time() - 60, time.time() - 60))
    new = tmp_path / "clip, it's.mkv"
    new.write_bytes(b"x")
    assert outputs.saved_file(str(asked)) == str(new)  # the newest of that name
    asked.write_bytes(b"x")
    assert outputs.saved_file(str(asked)) == str(asked)


def test_linux_falls_back_to_the_file_managers_own_select(monkeypatch, tmp_path):
    f = tmp_path / "a b.mp4"
    f.write_bytes(b"x")
    ran: list[list[str]] = []
    monkeypatch.setattr(hw, "_show_items_dbus", lambda _p: False)
    monkeypatch.setattr(hw, "_selector_command", lambda: ["dolphin", "--select"])
    monkeypatch.setattr(hw, "_spawn", lambda cmd: ran.append(cmd) or True)
    hw._reveal_linux(str(f))
    assert ran == [["dolphin", "--select", str(f)]]
    ran.clear()
    monkeypatch.setattr(hw, "_selector_command", lambda: None)
    monkeypatch.setattr(hw, "open_in_explorer", lambda p: ran.append(["open", p]) or True)
    hw._reveal_linux(str(f))
    assert ran == [["open", str(tmp_path)]]  # at least the folder


def test_a_folder_or_a_missing_file_opens_the_folder(monkeypatch, tmp_path):
    opened: list[str] = []
    monkeypatch.setattr(hw, "open_in_explorer", lambda p: opened.append(p) or True)
    assert hw.reveal_file(str(tmp_path))
    assert hw.reveal_file(str(tmp_path / "gone.mp4"))
    assert opened == [str(tmp_path), str(tmp_path)]

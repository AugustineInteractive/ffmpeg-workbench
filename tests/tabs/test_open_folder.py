""" "Open folder": every tool that saves something shows where it went - the
file selected in its folder once saved, else the nearest folder there is."""

from __future__ import annotations

import pytest

from core.tools import ToolId

#: tools that save nothing (or only through the builder that holds them)
_NO_OUTPUT = {
    ToolId.START, ToolId.HOME, ToolId.SETTINGS, ToolId.MEDIA_INSPECTOR,
    ToolId.PRESET_MANAGER, ToolId.ENCODE_QUEUE, ToolId.COMPARE_AND_QUALITY,
    ToolId.CHAPTER_MARKERS, ToolId.VIDEO_SCOPES,
}  # fmt: skip


@pytest.fixture
def opened(monkeypatch):
    calls: list[tuple[str, str]] = []
    from core import hardware

    monkeypatch.setattr(hardware, "reveal_file", lambda p: calls.append(("file", p)) or True)
    monkeypatch.setattr(hardware, "open_in_explorer", lambda p: calls.append(("dir", p)) or True)
    return calls


def test_a_saved_file_is_selected_in_its_folder(tmp_path, opened):
    from tabs.widgets import show_in_folder

    out = tmp_path / "clip_blurred.mp4"
    out.write_bytes(b"x")
    assert show_in_folder(str(out))
    assert opened == [("file", str(out))]


def test_before_saving_the_folder_opens(tmp_path, opened):
    from tabs.widgets import show_in_folder

    assert show_in_folder(str(tmp_path / "not yet" / "deeper" / "clip.mp4"))
    assert opened == [("dir", str(tmp_path))]
    assert not show_in_folder("")


def test_a_file_saved_with_another_extension_is_found(tmp_path, opened):
    """A download asked for as .mp4 that came as .mkv."""
    from tabs.widgets import show_in_folder

    (tmp_path / "song.mkv").write_bytes(b"x")
    show_in_folder(str(tmp_path / "song.mp4"))
    assert opened == [("file", str(tmp_path / "song.mkv"))]


@pytest.mark.gui
def test_every_tool_that_saves_has_open_folder(ui):
    import tkinter as tk

    from core.i18n import t_or

    label = t_or("common.open_folder", "📁 Open folder")
    missing = []
    for tool in ToolId:
        page = ui.open(tool)
        has = any(isinstance(w, tk.Button) and w.cget("text") == label for w in ui.walk(page))
        if not has and tool not in _NO_OUTPUT:
            missing.append(tool.value)
    assert not missing, missing

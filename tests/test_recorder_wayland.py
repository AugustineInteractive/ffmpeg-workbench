"""Screen recording on Wayland: the gpu-screen-recorder bundled with the app,
through the desktop's screen-sharing portal (core/recorder.py)."""

from __future__ import annotations

import os
import sys

import pytest

from core import recorder

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Wayland is Linux only")


def test_the_bundled_recorder_comes_first(monkeypatch):
    from core import hardware

    monkeypatch.setattr(hardware, "find_binary", lambda name: f"/app/bin/{name}")
    assert recorder.wayland_tool() == "/app/bin/gpu-screen-recorder"


def test_the_command_falls_back_to_the_processor_and_names_the_app(monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", "/run/user/1000")
    monkeypatch.setattr(recorder.shutil, "which", lambda name: f"/usr/bin/{name}")
    cmd = recorder.wayland_command("/app/gpu-screen-recorder", "/v/out.mp4", fps="30")
    assert cmd[:4] == ["/usr/bin/systemd-run", "--user", "--scope", "--quiet"]
    assert cmd[4].startswith("--unit=app-io.github.ffmpeg_workbench.FFmpegWorkbench-")
    tool = cmd[5:]
    assert tool[0] == "/app/gpu-screen-recorder" and tool[1:3] == ["-w", "portal"]
    for flag, value in (("-fallback-cpu-encoding", "yes"), ("-k", "h264"), ("-o", "/v/out.mp4")):
        assert tool[tool.index(flag) + 1] == value
    token = tool[tool.index("-portal-session-token-filepath") + 1]
    from core.paths import config_dir

    assert os.path.dirname(token) == config_dir()  # kept with the app's settings


def test_without_systemd_the_recorder_runs_as_it_is(monkeypatch):
    monkeypatch.setattr(recorder.shutil, "which", lambda name: None)
    cmd = recorder.wayland_command("/app/gpu-screen-recorder", "/v/out.mp4")
    assert cmd[0] == "/app/gpu-screen-recorder"


def test_only_full_screen_reuses_the_last_choice(monkeypatch):
    """An area or a window is picked each time; the screen for full screen may be remembered."""
    monkeypatch.setattr(recorder.shutil, "which", lambda name: None)
    full = recorder.wayland_command("/app/gpu-screen-recorder", "/v/out.mp4")
    once = recorder.wayland_command("/app/gpu-screen-recorder", "/v/out.mp4", remember=False)
    assert full[full.index("-restore-portal-session") + 1] == "yes"
    assert "-restore-portal-session" not in once
    assert "-portal-session-token-filepath" not in once
    assert once[once.index("-o") + 1] == "/v/out.mp4"


def test_the_cursor_setting_reaches_the_recorder(monkeypatch):
    monkeypatch.setattr(recorder.shutil, "which", lambda name: None)
    on = recorder.wayland_command("/app/gpu-screen-recorder", "/v/out.mp4")
    off = recorder.wayland_command("/app/gpu-screen-recorder", "/v/out.mp4", cursor=False)
    assert on[on.index("-cursor") + 1] == "yes" and off[off.index("-cursor") + 1] == "no"

"""Screen Recorder (page.py): Simple mode for instant captures (full screen,
an area, a window) and Advanced mode's boxes (panels.py); one recording's run
is recording.py's.  What the settings mean for the recorder is decided in
core/recorder.py; the Windows-only hotkey and window picking in
core/win_desktop.py."""

from gui.pages.social.screen_recorder.page import ScreenRecorderPage

__all__ = ["ScreenRecorderPage"]

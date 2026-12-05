"""Screen Recorder.

Capture your desktop. Use Simple mode for instant captures
(Full Screen, Area, or Window), or Advanced mode for precise control.

Advanced mode features:
  • Global hotkey (Alt+F9) to start/stop recording without touching the app
  • Custom output folder + filename template ({date}, {time}, {counter} tokens)
  • Auto-stop after configurable duration (adds -t to FFmpeg)

The page (tab.py) is made of parts that own their widgets and settings: the
Advanced tab's boxes (panels.py: source, video, audio, output, auto-stop), the
hotkey (hotkey.py), and one recording's run (recording.py).  What the settings
mean for the recorder (quality, speed, the auto-stop time, Wayland's sound) is
decided in core/recorder.py.
"""

from tabs.social.screen_recorder.tab import ScreenRecorderTab

__all__ = ["ScreenRecorderTab"]

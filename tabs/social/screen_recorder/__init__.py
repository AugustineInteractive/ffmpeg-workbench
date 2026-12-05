"""Screen Recorder.

Capture your desktop. Use Simple mode for instant captures
(Full Screen, Area, or Window), or Advanced mode for precise control.

Advanced mode features:
  • Global hotkey (Alt+F9) to start/stop recording without touching the app
  • Custom output folder + filename template ({date}, {time}, {counter} tokens)
  • Auto-stop after configurable duration (adds -t to FFmpeg)

The page is built from parts, one file each, each class adding to the one
before it: state (what the parts share) -> capture -> recording -> studio -> tab (the page itself).
"""

from tabs.social.screen_recorder.tab import ScreenRecorderTab

__all__ = ["ScreenRecorderTab"]

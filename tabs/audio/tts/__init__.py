"""TTS Voice-Over.

Generate natural-sounding voice-over from text using Microsoft Edge TTS
(free, no API key, 10 high-quality neural voices) and burn it into a video
or export as standalone audio.

Dependencies are auto-installed into  <project_root>/libs/  on first run.
No manual pip install required.

The page is built from parts, one file each, each class adding to the one
before it: state (what the parts share) -> text -> speech -> render -> layout -> tab (the page itself).
"""

from tabs.audio.tts.tab import TTSVoiceOverTab

__all__ = ["TTSVoiceOverTab"]

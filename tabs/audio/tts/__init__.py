"""TTS Voice-Over.

Generate natural-sounding voice-over from text using Microsoft Edge TTS
(free, no API key, 10 high-quality neural voices) and burn it into a video
or export as standalone audio.

Dependencies are auto-installed into  <project_root>/libs/  on first run.
No manual pip install required.

The page (tab.py) is made of boxes that own their settings: the script
(script.py), the engine, voice and sliders (voice.py), where the speech goes
and the extras (output.py), and the preview player (player.py).
"""

from tabs.audio.tts.tab import TTSVoiceOverTab

__all__ = ["TTSVoiceOverTab"]

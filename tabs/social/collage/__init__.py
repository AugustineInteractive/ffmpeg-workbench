"""
Video Collage

Up to 100 clips on one screen, playing together, laid out automatically or
in a fixed grid.

Layout: tab.py is the page; layout.py the "Grid layout" box (and the names
tick); clips.py the list of clips, read in the background as they're added.
"""

from tabs.social.collage.layout import LAYOUTS
from tabs.social.collage.tab import AUDIO_MODES, ENDS, LENGTHS, VideoCollageTab

__all__ = ["AUDIO_MODES", "ENDS", "LAYOUTS", "LENGTHS", "VideoCollageTab"]

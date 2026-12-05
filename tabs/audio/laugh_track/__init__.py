"""
Laugh Track Remover

Remove or reduce canned laugh tracks using either classic FFmpeg filters,
or AI stem separation when the separator program is installed.

Layout: panels.py holds the two engines' panels (each owns its settings), tab.py the page.
"""

from tabs.audio.laugh_track.tab import LaughTrackRemoverTab

__all__ = ["LaughTrackRemoverTab"]

"""Crossfader: up to 20 clips joined with smooth video transitions and audio
crossfades in one FFmpeg pass.

page.py is the page; rows.py one clip of the list; render.py builds the command
(the render, or a quick low-resolution preview played in the page)."""

from gui.pages.cutting.crossfader.page import CrossfaderPage

__all__ = ["CrossfaderPage"]

"""Manual Multi-Splitter: several parts of one video, each saved as its own file.

page.py is the page; clips.py the list of clips and the ways to fill it in one go;
work.py the job that cuts them one after another."""

from gui.pages.cutting.splitter.page import MultiSplitterPage

__all__ = ["MultiSplitterPage"]

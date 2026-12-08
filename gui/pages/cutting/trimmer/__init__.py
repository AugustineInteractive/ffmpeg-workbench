"""Quick Trimmer: a precise clip trimmer - the timeline with its in and out
handles (typed to the frame, dragged, or set at the playhead), the selection
played in the page's own preview, and a lossless or frame-exact export.

page.py is the page; export.py builds its commands; keyframes.py finds where a
lossless cut can start."""

from gui.pages.cutting.trimmer.page import TrimmerPage, fmt_time, parse_time

__all__ = ["TrimmerPage", "fmt_time", "parse_time"]

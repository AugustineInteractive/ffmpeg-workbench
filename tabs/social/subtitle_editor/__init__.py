"""
Subtitle Editor

Open an SRT, WebVTT or ASS/SSA file beside its video and fix it: the lines in
a list (number, start, end, words), the video with the subtitles drawn on it
at the chosen line, and edits - words, times (typed, or the moment the
preview shows), add, delete, split and join lines, move some or all of them
earlier or later - with undo and redo.  Saved back in the same format (an ASS
file keeps its styles and every line not touched), or another (Save As).

Layout: tab.py is the page; cue_list.py, line_box.py, shift_box.py and
preview.py its parts.  The edits are core/ops/subedit.py, the files core/subdoc.py.
"""

from tabs.social.subtitle_editor.tab import SubtitleEditorTab

__all__ = ["SubtitleEditorTab"]

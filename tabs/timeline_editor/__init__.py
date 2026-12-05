"""The Timeline Editor: clips, pictures, titles and
music laid out on tracks, previewed at any moment (or played live) and
rendered in one go.

The project and its rendering are core/timeline.py; the tracks are drawn by
tabs/kit/timeline_canvas.py and the chosen clip's settings by
tabs/kit/timeline_inspector.py.

The page is built from parts, one file each, each class adding to the one
before it: state (what the parts share) -> playback -> history -> editing -> files -> layout -> tab (the page itself).
"""

from tabs.timeline_editor.shared import autosave_path
from tabs.timeline_editor.tab import TimelineEditorTab

__all__ = ["TimelineEditorTab", "autosave_path"]

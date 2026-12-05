"""
Thumbnail Maker

Extract the best frame from a video and export it as a high-res
image suitable for thumbnails.  Options for:
  • Frame scrubbing to pick the perfect moment, and ✨ suggested frames
  • Multiple output sizes (1280×720, 1080×1920, etc.)
  • Text overlay with customisable size, colour, position, and stroke
  • Brightness / contrast / saturation boost for punchy thumbnails
  • Batch: export a frame every N seconds for selection

Layout: panels.py holds the page's panels (each owns its settings), tab.py the page.
"""

from tabs.social.thumbnail.tab import ThumbnailMakerTab

__all__ = ["ThumbnailMakerTab"]

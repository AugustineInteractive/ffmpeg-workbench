"""WebM Maker.

Produces the highest quality WebM possible within a user-defined file-size
budget, using proper two-pass bitrate targeting.

Quality presets map to cpu-used + deadline settings for VP8/VP9.
Resolution sliders lock to original aspect ratio if desired.

The page is built from parts, one file each, each class adding to the one
before it: state (what the parts share) -> controls -> render -> advanced -> tab (the page itself).
"""

from tabs.social.webm_maker.tab import WebMTab

__all__ = ["WebMTab"]

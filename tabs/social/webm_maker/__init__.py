"""WebM Maker.

Produces the highest quality WebM possible within a user-defined file-size
budget, using proper two-pass bitrate targeting.

Quality presets map to cpu-used + deadline settings for VP8/VP9.
Resolution sliders lock to original aspect ratio if desired.

The page (tab.py) is made of boxes that own their settings: the Simple tab
(simple.py), and the Advanced tab's size or quality, codec and sound
(advanced.py), resolution (resolution.py), trim and extras (extras.py).  The
checks and the size budget are core/ops/webm.py's.
"""

from tabs.social.webm_maker.tab import WebMTab

__all__ = ["WebMTab"]

"""
Slideshow Maker: photos, animated GIFs, video clips and title cards into one
video, with transitions, captions and music.

* Slides: photos (Ken Burns motion), GIFs (they play, looping to fill their
  time), video clips (any part, with or without their own sound) and title
  or ending cards.  Each slide can have its own time, transition, motion and
  caption; the rest follow the slideshow's settings.  Sort by name or date,
  shuffle, reorder.
* Transitions: all 61 of core/ops/transitions.py, grouped (fades, wipes,
  slides, soft edges, shapes, slices, effects such as fading squares and
  swirl), a cut, or a random everyday one per slide; "Preview transition"
  plays the selected slide into the next.
* Music: any number of tracks one after another (repeated if needed),
  starting part-way into the first, faded in and out, quieter while a clip's
  own sound plays; the slideshow can be fitted to the music, and every
  change can land on a beat.

The work is core/ops/slideshow.py.  Layout: shared.py (names, a slide, the job),
panels.py (the slide editor, the settings, the music), tab.py (the page).
"""

from core.ops import slideshow as ss
from tabs.social.slideshow.shared import TRANSITIONS, Slide, make_preview, natural_key
from tabs.social.slideshow.tab import SlideshowMakerTab

__all__ = ["TRANSITIONS", "Slide", "SlideshowMakerTab", "make_preview", "natural_key", "ss"]

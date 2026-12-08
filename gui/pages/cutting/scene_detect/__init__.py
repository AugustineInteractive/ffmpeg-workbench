"""Scene Detector: the cuts in a video (or its black or frozen stretches) found,
reviewed on the timeline and in a list, then split, chaptered or saved as a list.

page.py is the page (finding and reviewing); use.py what's done with the scenes."""

from gui.pages.cutting.scene_detect.page import SceneDetectPage

__all__ = ["SceneDetectPage"]

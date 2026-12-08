"""Manual Crop: a crop box dragged over the real picture (or typed), locked to an
aspect ratio, found from the black bars, optionally gliding across the frame.

page.py is the page; pan.py the "Move the crop" part (the box's start and end)."""

from gui.pages.cutting.crop.page import ManualCropPage

__all__ = ["ManualCropPage"]

"""
Quick Trimmer: precise clip trimmer with a visual dual-handle canvas timeline,
inline ffplay preview, and lossless or re-encoded export.

The page (tab.py) is made of parts: the marks and the timeline drawn from them
(timeline.py), the clip boundaries box (marks.py) and the export options
(options.py).
"""

from tabs.cutting.trimmer.tab import TrimmerTab, parse_time
from tabs.cutting.trimmer.timeline import fmt_time

__all__ = ["TrimmerTab", "fmt_time", "parse_time"]

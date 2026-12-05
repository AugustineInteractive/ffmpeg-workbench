"""Video Downloader & Media Extractor.

Front-end UI for the third-party yt-dlp tool. Provides real-time progress,
audio extraction, SponsorBlock, chapter-aware trimming, batch/playlist
queue, subtitle download, live stream recording, cookies/auth, download
history, format filtering, and complete FFmpeg encode settings.

NOTE: yt-dlp is independent open-source software. FFmpeg Workbench
merely launches yt-dlp as a subprocess; it does not host, distribute, or
modify it. See the on-screen disclaimer (layout.py, _build_disclaimer) for the
legal terms presented to the user.

Requirements
------------
  yt-dlp must be available as one of:
    1. bin/yt-dlp.exe  (drop it next to ffmpeg.exe - recommended)
    2. yt-dlp on the system PATH  (pip install yt-dlp)

The page (tab.py) is made of parts, one file each, that own their widgets and
settings and talk through what they're given: the link row and live tools
(link.py), the video's facts (facts.py), the settings notebook (settings.py,
with its pages in quality.py and pages.py), the time range (time_range.py),
where it's saved and one download's run (download.py), yt-dlp itself and the
progress bar (runner.py), the batch queue (batch.py) and the history
(history.py).  The settings are read into one core.ops.youtube.Request.
"""

from tabs.social.youtube.tab import YouTubeDownloaderTab

__all__ = ["YouTubeDownloaderTab"]

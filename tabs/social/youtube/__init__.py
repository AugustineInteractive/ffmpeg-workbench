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

The page is built from parts, one file each, each class adding to the one
before it: state (what the parts share) -> history -> fetch -> download ->
batch -> options -> layout -> tab (the page itself).
"""

from tabs.social.youtube.tab import YouTubeDownloaderTab

__all__ = ["YouTubeDownloaderTab"]

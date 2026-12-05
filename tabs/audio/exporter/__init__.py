"""Audio Exporter.

Comprehensive audio file converter / exporter.  Open any audio (or
video-with-audio) file and re-save it with full control over:

  • Output format (MP3, AAC/M4A, WAV, FLAC, OGG Vorbis, Opus, WMA, AIFF, ALAC, AC3)
  • Codec & encoder selection
  • Bitrate / quality (CBR, VBR, lossless)
  • Sample rate, bit depth, channel layout
  • Loudness normalization (EBU R128 / peak)
  • Trim (start / end time)
  • Fade in / fade out
  • Metadata (title, artist, album, genre, year, track, comment)
  • Max file-size targeting (auto-calculates bitrate)
  • ReplayGain tagging

The page is built from parts, one file each, each class adding to the one
before it: state (what the parts share) -> export -> quality -> effects -> tab (the page itself).
"""

from tabs.audio.exporter.tab import AudioExporterTab

__all__ = ["AudioExporterTab"]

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

The page (tab.py) is made of sections that own their settings: the format,
quality and sample rate (quality.py), and the trim, effects, size limit and
metadata (effects.py).  core/ops/audio_export.py checks what's typed.
"""

from tabs.audio.exporter.tab import AudioExporterTab

__all__ = ["AudioExporterTab"]

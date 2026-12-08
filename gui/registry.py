"""gui/registry.py - which page each tool opens: its Python class and its QML.

A tool's module is imported the first time its page is opened (start-up stays
quick, and one broken tool can't stop the app: the window shows an error page
for it instead)."""

from __future__ import annotations

import importlib
import os
from dataclasses import dataclass
from typing import Any

from core.tools import ToolId

QML = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pages")


@dataclass(frozen=True)
class PageSpec:
    module: str  # gui.pages.<section>.<tool>
    cls: str  # its Page class
    qml: str  # its QML, under gui/pages

    def load(self) -> type[Any]:
        return getattr(importlib.import_module(self.module), self.cls)

    @property
    def qml_path(self) -> str:
        return os.path.join(QML, self.qml)


def _p(module: str, cls: str, qml: str) -> PageSpec:
    return PageSpec("gui.pages." + module, cls, qml)


PAGES: dict[ToolId, PageSpec] = {
    ToolId.AUDIO_REPLACER: _p("audio.replacer", "AudioReplacerPage", "audio/Replacer.qml"),
    ToolId.SHARPEN: _p("visuals.sharpen", "SharpenPage", "visuals/Sharpen.qml"),
    ToolId.UNIVERSAL_DOWNSIZER: _p(
        "transcoder.downsizer", "UniversalDownsizerPage", "transcoder/Downsizer.qml"
    ),
    ToolId.PROXY_GENERATOR: _p("transcoder.proxy", "ProxyGenPage", "transcoder/Proxy.qml"),
    ToolId.CODEC_CRUNCHER: _p("transcoder.codec", "CodecCruncherPage", "transcoder/Codec.qml"),
    ToolId.HDR_TO_SDR: _p("transcoder.hdr", "HdrToSdrPage", "transcoder/Hdr.qml"),
    ToolId.TRACKS_AND_REMUX: _p("transcoder.tracks", "TracksRemuxPage", "transcoder/Tracks.qml"),
    ToolId.COMPARE_AND_QUALITY: _p(
        "transcoder.compare", "CompareQualityPage", "transcoder/Compare.qml"
    ),
    ToolId.RESOLUTION_SCALER: _p(
        "transcoder.scaler", "ResolutionScalerPage", "transcoder/Scaler.qml"
    ),
    ToolId.FRAMERATE_INTERPOLATOR: _p(
        "transcoder.fps_interpolator", "FPSInterpolatorPage", "transcoder/FpsInterpolator.qml"
    ),
    ToolId.ENCODE_QUEUE: _p(
        "transcoder.encode_queue.page", "EncodeQueuePage", "transcoder/encode_queue/EncodeQueue.qml"
    ),
    ToolId.PRESET_MANAGER: _p("transcoder.presets", "PresetManagerPage", "transcoder/Presets.qml"),
    ToolId.MEDIA_INSPECTOR: _p(
        "transcoder.media_inspector", "MediaInspectorPage", "transcoder/MediaInspector.qml"
    ),
    ToolId.METADATA_CLEANER: _p(
        "transcoder.metadata_cleaner", "MetadataCleanerPage", "transcoder/MetadataCleaner.qml"
    ),
    ToolId.BATCH_PROCESSOR: _p("transcoder.batch", "BatchPage", "transcoder/Batch.qml"),
    ToolId.WATCH_FOLDER: _p(
        "transcoder.watch_folder", "WatchFolderPage", "transcoder/WatchFolder.qml"
    ),
    ToolId.FORMAT_CONVERTER: _p(
        "transcoder.converter", "FormatConverterPage", "transcoder/Converter.qml"
    ),
}


def spec_of(tool: ToolId) -> PageSpec | None:
    return PAGES.get(tool)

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
    ToolId.TIMELINE_EDITOR: _p("timeline.page", "TimelineEditorPage", "timeline/Timeline.qml"),
    ToolId.HOME: _p("system.home", "HomePage", "system/Home.qml"),
    ToolId.START: _p("system.start.page", "StartPage", "system/Start.qml"),
    ToolId.SETTINGS: _p("system.settings.page", "SettingsPage", "system/settings/Settings.qml"),
    ToolId.BACKGROUND_REMOVER: _p(
        "visuals.bg_remove", "BackgroundRemoverPage", "visuals/BgRemove.qml"
    ),
    ToolId.BEAUTY: _p("visuals.beauty", "BeautyPage", "visuals/Beauty.qml"),
    ToolId.DENOISE: _p("visuals.denoise", "DenoisePage", "visuals/Denoise.qml"),
    ToolId.GREEN_SCREEN_KEYER: _p("visuals.green_key", "GreenKeyerPage", "visuals/GreenKey.qml"),
    ToolId.PICTURE_IN_PICTURE: _p("visuals.pip", "PIPPage", "visuals/Pip.qml"),
    ToolId.PRIVACY_BLUR: _p(
        "visuals.region_blur.page", "RegionBlurPage", "visuals/region_blur/RegionBlur.qml"
    ),
    ToolId.TEXT_BLURRER: _p(
        "visuals.text_blur.page", "TextBlurPage", "visuals/text_blur/TextBlur.qml"
    ),
    ToolId.DEINTERLACE: _p("visuals.deinterlace", "DeinterlacePage", "visuals/Deinterlace.qml"),
    ToolId.SNAPSHOT: _p("social.snapshot", "SnapshotPage", "social/snapshot/Snapshot.qml"),
    ToolId.SCREEN_RECORDER: _p(
        "social.screen_recorder", "ScreenRecorderPage", "social/screen_recorder/ScreenRecorder.qml"
    ),
    ToolId.WEBCAM_STUDIO: _p("social.webcam", "WebcamStudioPage", "social/webcam/Webcam.qml"),
    ToolId.AUTO_HIGHLIGHTS: _p("social.highlights", "AutoHighlightsPage", "social/Highlights.qml"),
}


def spec_of(tool: ToolId) -> PageSpec | None:
    return PAGES.get(tool)

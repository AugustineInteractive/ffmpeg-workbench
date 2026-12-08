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
    ToolId.AUTO_SUBTITLES: _p("social.auto_subs.page", "AutoSubsPage", "social/AutoSubs.qml"),
    ToolId.CHAPTER_MARKERS: _p(
        "social.chapter_markers.page", "ChapterMarkersPage", "social/ChapterMarkers.qml"
    ),
    ToolId.FRAME_EXTRACTOR: _p(
        "social.frame_extractor", "FrameExtractorPage", "social/FrameExtractor.qml"
    ),
    ToolId.ANIMATED_TITLES: _p("social.titles", "TitlesPage", "social/Titles.qml"),
    ToolId.HARD_SUBBER: _p("social.hard_subber", "HardSubberPage", "social/HardSubber.qml"),
    ToolId.INTRO_OUTRO_MAKER: _p(
        "social.intro_maker.page", "IntroMakerPage", "social/IntroMaker.qml"
    ),
    ToolId.VIDEO_DOWNLOADER: _p(
        "social.youtube.page", "DownloaderPage", "social/VideoDownloader.qml"
    ),
    ToolId.SUBTITLE_EDITOR: _p(
        "social.subtitle_editor.page", "SubtitleEditorPage", "social/SubtitleEditor.qml"
    ),
    ToolId.SUBTITLE_CONVERTER: _p(
        "social.subtitle_converter", "SubtitleConverterPage", "social/SubtitleConverter.qml"
    ),
}


def spec_of(tool: ToolId) -> PageSpec | None:
    return PAGES.get(tool)

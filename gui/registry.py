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
    # the Cutting Room
    ToolId.CROSSFADER: _p("cutting.crossfader", "CrossfaderPage", "cutting/Crossfader.qml"),
    ToolId.QUICK_TRIMMER: _p("cutting.trimmer", "TrimmerPage", "cutting/Trimmer.qml"),
    ToolId.MANUAL_MULTI_SPLITTER: _p(
        "cutting.splitter", "MultiSplitterPage", "cutting/Splitter.qml"
    ),
    ToolId.SPLICER: _p("cutting.splicer", "SplicerPage", "cutting/Splicer.qml"),
    ToolId.BATCH_JOINER: _p("cutting.batch_joiner", "BatchJoinerPage", "cutting/BatchJoiner.qml"),
    ToolId.ROTATE_AND_FLIP: _p("cutting.rotate_flip", "RotateFlipPage", "cutting/RotateFlip.qml"),
    ToolId.BEAT_SYNC_CUTTER: _p("cutting.beat_sync", "BeatSyncPage", "cutting/BeatSync.qml"),
    ToolId.SMART_REFRAME: _p(
        "cutting.smart_reframe", "SmartReframePage", "cutting/SmartReframe.qml"
    ),
    ToolId.SIDE_BY_SIDE: _p("cutting.side_by_side", "SideBySidePage", "cutting/SideBySide.qml"),
    ToolId.MULTI_CLIP_SEQUENCER: _p("cutting.sequencer", "SequencerPage", "cutting/Sequencer.qml"),
    ToolId.SCENE_DETECTOR: _p(
        "cutting.scene_detect", "SceneDetectPage", "cutting/SceneDetect.qml"
    ),
    ToolId.MANUAL_CROP: _p("cutting.crop", "ManualCropPage", "cutting/Crop.qml"),
    ToolId.VIDEO_REVERSER: _p("cutting.reverser", "ReverserPage", "cutting/Reverser.qml"),
    ToolId.FREEZE_FRAME: _p("cutting.freeze_frame", "FreezeFramePage", "cutting/FreezeFrame.qml"),
    ToolId.CLIP_LOOPER: _p("cutting.clip_looper", "ClipLooperPage", "cutting/ClipLooper.qml"),
}


def spec_of(tool: ToolId) -> PageSpec | None:
    return PAGES.get(tool)
